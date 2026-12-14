"""本机 MLX Qwen3-ASR 语音转写微服务（监听 127.0.0.1:18081）。

安全与资源边界：
1. 仅绑定本机回环 127.0.0.1，校验可选共享 Bearer Key。
2. 限制单段音频 <= 2MB / <= 15s，经 ffmpeg 安全解码为 16kHz 单声道 float32 PCM。
3. 支持 context / prompt 注入纯 Ticker 热词列表；单锁串行推理控制 24GB 机器内存峰值。
"""

from __future__ import annotations

import asyncio
import hmac
import io
import json
import logging
import os
import re
import resource
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import wave
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import uvicorn
from fastapi import FastAPI, File, Form, Request, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.responses import JSONResponse

log = logging.getLogger("ibkr_local_stt")

MAX_AUDIO_BYTES = 2 * 1024 * 1024
MAX_DURATION_SEC = 15
FFMPEG_TIMEOUT_SEC = 5.0
DEFAULT_MODEL_DIR = str(Path.home() / ".local/share/ibkr-local-ai/models/qwen3-asr-1.7b-4bit")
DEFAULT_KWS_DIR = str(
    Path.home() / ".local/share/ibkr-local-ai/models/sherpa-onnx-kws-zipformer-wenetspeech-3.3M-2024-01-01"
)
DEFAULT_KEY_PATH = Path.home() / ".local/share/ibkr-local-ai/local_ai.key"

_WAKE_WORD_RE = re.compile(r"^[\u4e00-\u9fff]{2,8}$")
_KWS_SENSITIVITY_MAP: dict[str, tuple[float, float]] = {
    "low": (1.40, 0.30),
    "mid": (1.80, 0.18),
    "high": (2.10, 0.13),
}
_KWS_TONE_GROUPS: tuple[tuple[str, ...], ...] = (
    ("ā", "á", "ǎ", "à"),
    ("ō", "ó", "ǒ", "ò"),
    ("ē", "é", "ě", "è"),
    ("ī", "í", "ǐ", "ì"),
    ("ū", "ú", "ǔ", "ù"),
    ("ǖ", "ǘ", "ǚ", "ǜ"),
)
_KWS_INI_SWAPS: dict[str, str] = {
    "c": "ch",
    "ch": "c",
    "s": "sh",
    "sh": "s",
    "z": "zh",
    "zh": "z",
}
MAX_KWS_WS_CONNS = 2
MAX_KWS_PCM_BYTES = 65536
MAX_KWS_TEXT_BYTES = 4096
MAX_KWS_CONN_SEC = 12 * 3600

_MODEL_LOCK = threading.Lock()
_INFER_SEM = asyncio.Semaphore(1)
_FULL_WAITING = 0
_MODEL: Any = None
_MODEL_NAME: str = ""
_LOAD_ERR: str = ""

_KWS_LOCK = threading.Lock()
_KWS_EXECUTOR = ThreadPoolExecutor(max_workers=1, thread_name_prefix="ibkr_kws")
_KWS_SPOTTER: Any = None
_KWS_TOKENS: set[str] | None = None
_KWS_MODEL_NAME: str = ""
_KWS_LOAD_ERR: str = ""
_KWS_ACTIVE_CONNS: int = 0
_KWS_CONN_LOCK = threading.Lock()


def _resolve_key_file() -> Path:
    explicit = (os.environ.get("IBKR_LOCAL_AI_KEY_FILE") or "").strip()
    if explicit:
        return Path(explicit).expanduser()
    home = (os.environ.get("IBKR_LOCAL_AI_HOME") or "").strip()
    if home:
        return Path(home).expanduser() / "local_ai.key"
    return DEFAULT_KEY_PATH


def _read_first_key_line(path: Path) -> str:
    try:
        if path.is_symlink() or path.parent.is_symlink() or not path.is_file():
            return ""
        st = path.lstat()
        if hasattr(os, "getuid") and st.st_uid != os.getuid():
            return ""
        if (st.st_mode & 0o077) != 0:
            return ""
        for raw in path.read_text(encoding="utf-8").splitlines():
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            if len(line) < 12 or any(ch.isspace() for ch in line):
                return ""
            return line
    except Exception:
        return ""
    return ""


def _read_api_key() -> str:
    env_k = (os.environ.get("IBKR_ENGINE_LOCAL_AI_KEY") or os.environ.get("IBKR_LOCAL_AI_KEY") or "").strip()
    key_path = _resolve_key_file()
    if key_path.is_symlink() or key_path.parent.is_symlink():
        log.error("密钥路径或其父目录为符号链接，Fail-Closed 拒绝鉴权：%s", key_path)
        return ""
    if os.path.lexists(key_path):
        file_k = _read_first_key_line(key_path)
        if not file_k:
            log.error("密钥文件不可信（权限/属主/内容无效），Fail-Closed 拒绝鉴权：%s", key_path)
            return ""
        if env_k and not hmac.compare_digest(env_k, file_k):
            log.error("环境变量密钥与密钥文件不一致，Fail-Closed 拒绝鉴权：%s", key_path)
            return ""
        return file_k
    if env_k and len(env_k) >= 12 and not any(ch.isspace() for ch in env_k):
        return env_k
    return ""


def _find_ffmpeg() -> str:
    found = shutil.which("ffmpeg")
    if found:
        return found
    for cand in ("/opt/homebrew/bin/ffmpeg", "/usr/local/bin/ffmpeg"):
        if os.path.isfile(cand) and os.access(cand, os.X_OK):
            return cand
    return ""


def _rss_mb() -> float:
    usage = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    if sys.platform == "darwin":
        return round(usage / (1024 * 1024), 1)
    return round(usage / 1024, 1)


def _load_qwen3_asr_mlx(target: str) -> Any:
    """加载 Qwen3-ASR（兼容 mlx-community 4bit/8bit 量化权重，修复 QuantizedEmbedding lm_head）。"""
    import json

    import mlx.core as mx
    import mlx.nn as nn
    from huggingface_hub import snapshot_download
    from qwen3_asr_mlx import Qwen3ASR
    from qwen3_asr_mlx.config import ModelConfig
    from qwen3_asr_mlx.decoder import TextDecoder
    from qwen3_asr_mlx.encoder import AudioEncoder, load_encoder_weights
    from qwen3_asr_mlx.tokenizer import Tokenizer

    path = Path(target)
    if not path.is_dir():
        path = Path(snapshot_download(repo_id=str(target)))
    cfg_dict = json.loads((path / "config.json").read_text(encoding="utf-8"))
    qcfg = cfg_dict.get("quantization") or cfg_dict.get("quantization_config") or {}
    if not qcfg:
        return Qwen3ASR.from_pretrained(path)

    class _QuantTextDecoder(TextDecoder):
        def __call__(self, inputs: mx.array, cache: Any = None, is_embeds: bool = False) -> mx.array:
            h = inputs if is_embeds else self.embed_tokens(inputs)
            for i, layer in enumerate(self.layers):
                h = layer(h, cache, layer_idx=i)
            h = self.norm(h)
            if hasattr(self.embed_tokens, "as_linear"):
                return self.embed_tokens.as_linear(h)
            return h @ self.embed_tokens.weight.T

    config = ModelConfig.from_dict(cfg_dict)
    encoder = AudioEncoder(config.audio_encoder)
    load_encoder_weights(encoder, path)
    decoder = _QuantTextDecoder(config.text_decoder)
    weights_file = path / "model.safetensors"
    raw = mx.load(str(weights_file))
    mapped = [(k[6:], v) for k, v in raw.items() if k.startswith("model.")]
    key_set = {k for k, _ in mapped}
    nn.quantize(
        decoder,
        group_size=int(qcfg.get("group_size", 64)),
        bits=int(qcfg.get("bits", 4)),
        mode=str(qcfg.get("mode", "affine")),
        class_predicate=lambda p, m: isinstance(m, (nn.Linear, nn.Embedding)) and f"{p}.scales" in key_set,
    )
    decoder.load_weights(mapped)
    mx.eval(decoder.parameters())
    tokenizer = Tokenizer(path)
    return Qwen3ASR(config, encoder, decoder, tokenizer)


def _ensure_model() -> Any:
    global _MODEL, _MODEL_NAME, _LOAD_ERR
    with _MODEL_LOCK:
        if _MODEL is not None:
            return _MODEL
        target = (os.environ.get("IBKR_LOCAL_STT_MODEL") or DEFAULT_MODEL_DIR).strip()
        if not Path(target).is_dir():
            target = "mlx-community/Qwen3-ASR-1.7B-4bit"
        try:
            t0 = time.monotonic()
            mdl = _load_qwen3_asr_mlx(target)
            if hasattr(mdl, "warm_up"):
                mdl.warm_up()
            _MODEL = mdl
            _MODEL_NAME = Path(target).name if Path(target).is_dir() else target
            _LOAD_ERR = ""
            log.info("Loaded STT model %s in %.2fs (maxrss=%.1fMB)", _MODEL_NAME, time.monotonic() - t0, _rss_mb())
            return _MODEL
        except Exception as exc:
            _LOAD_ERR = str(exc)
            raise


def _kws_dir() -> Path:
    raw = (os.environ.get("IBKR_LOCAL_KWS_DIR") or DEFAULT_KWS_DIR).strip()
    return Path(raw)


def _ensure_kws() -> tuple[Any, set[str]]:
    global _KWS_SPOTTER, _KWS_TOKENS, _KWS_MODEL_NAME, _KWS_LOAD_ERR
    with _KWS_LOCK:
        if _KWS_SPOTTER is not None and _KWS_TOKENS is not None:
            return _KWS_SPOTTER, _KWS_TOKENS
        mdir = _kws_dir()
        tokens_p = mdir / "tokens.txt"
        enc_p = mdir / "encoder-epoch-12-avg-2-chunk-16-left-64.onnx"
        dec_p = mdir / "decoder-epoch-12-avg-2-chunk-16-left-64.onnx"
        joi_p = mdir / "joiner-epoch-12-avg-2-chunk-16-left-64.onnx"
        kw_p = mdir / "keywords.txt"
        missing = [p.name for p in (tokens_p, enc_p, dec_p, joi_p) if not p.is_file()]
        if missing:
            _KWS_LOAD_ERR = f"未安装 3.3M 唤醒模型或缺少文件：{', '.join(missing)}"
            raise RuntimeError(_KWS_LOAD_ERR)
        try:
            import pypinyin  # noqa: F401
            import sherpa_onnx
        except ImportError as exc:
            _KWS_LOAD_ERR = f"缺少唤醒依赖库（{exc}），请运行 local_ai_stack.sh install-kws"
            raise RuntimeError(_KWS_LOAD_ERR) from exc
        try:
            tok_set = {
                line.split()[0]
                for line in tokens_p.read_text(encoding="utf-8").splitlines()
                if line.strip()
            }
            empty_kw_p = Path(tempfile.gettempdir()) / "ibkr_kws_empty_keywords.txt"
            empty_kw_p.write_text("", encoding="utf-8")
            spotter = sherpa_onnx.KeywordSpotter(
                tokens=str(tokens_p),
                encoder=str(enc_p),
                decoder=str(dec_p),
                joiner=str(joi_p),
                keywords_file=str(empty_kw_p),
                num_threads=1,
                provider="cpu",
            )
            _KWS_SPOTTER = spotter
            _KWS_TOKENS = tok_set
            _KWS_MODEL_NAME = mdir.name
            _KWS_LOAD_ERR = ""
            log.info("Loaded KWS model %s (tokens=%d)", _KWS_MODEL_NAME, len(tok_set))
            return _KWS_SPOTTER, _KWS_TOKENS
        except Exception as exc:
            _KWS_LOAD_ERR = str(exc)
            raise


def _shift_final_tones(fin: str, tokens_set: set[str]) -> list[str]:
    out: list[str] = []
    for grp in _KWS_TONE_GROUPS:
        for ch in grp:
            if ch in fin:
                for alt in grp:
                    if alt != ch:
                        cand = fin.replace(ch, alt, 1)
                        if cand in tokens_set and cand not in out:
                            out.append(cand)
                return out
    return out


def _swap_final_nasal(fin: str, tokens_set: set[str]) -> str:
    if fin.endswith("ng"):
        cand = fin[:-1]
        return cand if cand in tokens_set else ""
    if fin.endswith("n"):
        cand = fin + "g"
        return cand if cand in tokens_set else ""
    return ""


def _build_kws_variant_lines(
    kw: str,
    syls: list[tuple[str, str, list[str]]],
    base_score: float,
    base_thr: float,
    tokens_set: set[str],
) -> list[str]:
    canon = " ".join(t for _, _, ts in syls for t in ts)
    variants: list[tuple[str, float, float]] = [(canon, base_score, base_thr)]
    seen: set[str] = {canon}

    def _add_v(seq_str: str, sc_delta: float, th_delta: float) -> None:
        if seq_str and seq_str not in seen and all(t in tokens_set for t in seq_str.split()):
            seen.add(seq_str)
            variants.append((seq_str, max(1.05, base_score + sc_delta), min(0.45, base_thr + th_delta)))

    n = len(syls)
    is_abab = n == 4 and syls[0] == syls[2] and syls[1] == syls[3]
    if is_abab:
        i0, f0, _ = syls[0]
        i1, f1, _ = syls[1]
        t0_orig = " ".join(x for x in (i0, f0) if x)
        t1_orig = " ".join(x for x in (i1, f1) if x)
        for tf0 in _shift_final_tones(f0, tokens_set):
            t0 = " ".join(x for x in (i0, tf0) if x)
            _add_v(f"{t0} {t1_orig} {t0} {t1_orig}", -0.08, 0.02)
            _add_v(f"{t0_orig} {t1_orig} {t0} {t1_orig}", -0.08, 0.02)
        for tf1 in _shift_final_tones(f1, tokens_set)[:2]:
            t1 = " ".join(x for x in (i1, tf1) if x)
            _add_v(f"{t0_orig} {t1_orig} {t0_orig} {t1}", -0.10, 0.02)
        nf0 = _swap_final_nasal(f0, tokens_set)
        if nf0:
            t0_n = " ".join(x for x in (i0, nf0) if x)
            _add_v(f"{t0_n} {t1_orig} {t0_n} {t1_orig}", -0.12, 0.03)
            _add_v(f"{t0_n} {t1_orig} {t0_orig} {t1_orig}", -0.12, 0.03)
        nf1 = _swap_final_nasal(f1, tokens_set)
        if nf1:
            t1_n = " ".join(x for x in (i1, nf1) if x)
            _add_v(f"{t0_orig} {t1_n} {t0_orig} {t1_n}", -0.12, 0.03)
        for idx_ab in (0, 1):
            ia, fa, _ = syls[idx_ab]
            alt_i = _KWS_INI_SWAPS.get(ia, "")
            if alt_i:
                new_syls = [list(s[2]) for s in syls]
                new_syls[idx_ab] = [x for x in (alt_i, fa) if x]
                new_syls[idx_ab + 2] = [x for x in (alt_i, fa) if x]
                _add_v(" ".join(t for ts in new_syls for t in ts), -0.10, 0.02)
    elif n >= 3:
        for idx in range(n):
            ia, fa, _ = syls[idx]
            nf = _swap_final_nasal(fa, tokens_set)
            if nf:
                ns = [list(s[2]) for s in syls]
                ns[idx] = [x for x in (ia, nf) if x]
                _add_v(" ".join(t for ts in ns for t in ts), -0.12, 0.03)
            alt_i = _KWS_INI_SWAPS.get(ia, "")
            if alt_i:
                ns = [list(s[2]) for s in syls]
                ns[idx] = [x for x in (alt_i, fa) if x]
                _add_v(" ".join(t for ts in ns for t in ts), -0.10, 0.02)
    elif n == 2:
        short_added = 0
        for idx in range(n):
            if short_added >= 2:
                break
            ia, fa, _ = syls[idx]
            alt_i = _KWS_INI_SWAPS.get(ia, "")
            if alt_i and short_added < 2:
                ns = [list(s[2]) for s in syls]
                ns[idx] = [x for x in (alt_i, fa) if x]
                before = len(variants)
                _add_v(" ".join(t for ts in ns for t in ts), -0.15, 0.04)
                if len(variants) > before:
                    short_added += 1
            nf = _swap_final_nasal(fa, tokens_set)
            if nf and short_added < 2:
                ns = [list(s[2]) for s in syls]
                ns[idx] = [x for x in (ia, nf) if x]
                before = len(variants)
                _add_v(" ".join(t for ts in ns for t in ts), -0.15, 0.04)
                if len(variants) > before:
                    short_added += 1

    if n >= 3:
        i0, f0, _ = syls[0]
        rest = " ".join(t for _, _, ts in syls[1:] for t in ts)
        if i0 == "w":
            u_cand = ("u" + f0) if not f0.startswith("u") else f0
            if u_cand in tokens_set:
                _add_v(f"{u_cand} {rest}", -0.10, 0.02)
            if f0 in tokens_set:
                _add_v(f"{f0} {rest}", -0.15, 0.03)
        elif i0 == "y":
            i_cand = ("i" + f0) if not f0.startswith(("i", "ü")) else f0
            if i_cand in tokens_set:
                _add_v(f"{i_cand} {rest}", -0.10, 0.02)

    return [f"{seq} :{sc:.2f} #{th:.2f} @{kw}" for seq, sc, th in variants[:14]]


def _word_to_ppinyin(keyword: str, sensitivity: str, tokens_set: set[str]) -> tuple[str, str, str]:
    kw = str(keyword or "").strip()
    if not _WAKE_WORD_RE.match(kw):
        raise ValueError("唤醒词必须为 2–8 个常用汉字")
    sens = str(sensitivity or "mid").strip().lower()
    if sens not in _KWS_SENSITIVITY_MAP:
        sens = "mid"
    score, threshold = _KWS_SENSITIVITY_MAP[sens]
    from pypinyin import pinyin
    from pypinyin.contrib.tone_convert import to_finals_tone, to_initials

    parts: list[str] = []
    syls: list[tuple[str, str, list[str]]] = []
    for item in pinyin(kw):
        syl = str(item[0] or "").strip()
        ini = to_initials(syl, strict=False)
        fin = to_finals_tone(syl, strict=False)
        toks: list[str] = []
        if ini:
            parts.append(ini)
            toks.append(ini)
        if fin:
            parts.append(fin)
            toks.append(fin)
        syls.append((ini, fin, toks))
    if not parts:
        raise ValueError("无法解析唤醒词发音")
    bad = [p for p in parts if p not in tokens_set]
    if bad:
        raise ValueError(f"唤醒词发音单元不在词表内（{' '.join(bad)}），请换用常用汉字")
    py_str = " ".join(parts)
    kws_lines = _build_kws_variant_lines(kw, syls, score, threshold, tokens_set)
    kws_line = "\n".join(kws_lines)
    return py_str, kws_line, sens


def _decode_to_pcm16k(raw_bytes: bytes, suffix: str) -> tuple[Any, float]:
    # 16kHz 单声道 16-bit WAV 直读快路径（跳过 ffmpeg 子进程延迟）
    if suffix == ".wav" and len(raw_bytes) >= 44 and raw_bytes[:4] == b"RIFF" and raw_bytes[8:12] == b"WAVE":
        try:
            with wave.open(io.BytesIO(raw_bytes), "rb") as wf:
                if wf.getnchannels() == 1 and wf.getsampwidth() == 2 and wf.getframerate() == 16000:
                    nframes = wf.getnframes()
                    if 0 < nframes <= 16000 * (MAX_DURATION_SEC + 1):
                        pcm_raw = wf.readframes(min(nframes, 16000 * MAX_DURATION_SEC))
                        try:
                            import numpy as np

                            samples = np.frombuffer(pcm_raw, dtype="<i2").astype(np.float32) / 32768.0
                            if len(samples) > 0:
                                return np.ascontiguousarray(samples, dtype=np.float32), float(len(samples)) / 16000.0
                        except ImportError:
                            import array

                            arr = array.array("h")
                            arr.frombytes(pcm_raw)
                            if sys.byteorder != "little":
                                arr.byteswap()
                            if len(arr) > 0:
                                return [s / 32768.0 for s in arr], float(len(arr)) / 16000.0
        except Exception:
            pass

    import numpy as np
    import soundfile as sf

    ffmpeg_bin = _find_ffmpeg()
    if not ffmpeg_bin:
        raise RuntimeError("未找到 ffmpeg，无法解码浏览器音频")
    with tempfile.TemporaryDirectory(prefix="ibkr_stt_") as tmpdir:
        src = Path(tmpdir) / f"in{suffix}"
        wav = Path(tmpdir) / "out.wav"
        src.write_bytes(raw_bytes)
        cmd = [
            ffmpeg_bin,
            "-nostdin",
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-t",
            str(MAX_DURATION_SEC),
            "-i",
            str(src),
            "-vn",
            "-sn",
            "-dn",
            "-ar",
            "16000",
            "-ac",
            "1",
            "-f",
            "wav",
            str(wav),
        ]
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=FFMPEG_TIMEOUT_SEC)
        if proc.returncode != 0 or not wav.is_file():
            raise RuntimeError(f"音频解码失败：{(proc.stderr or '').strip()[:120]}")
        samples, sr = sf.read(str(wav), dtype="float32", always_2d=False)
        if samples.ndim > 1:
            samples = np.mean(samples, axis=1, dtype=np.float32)
        if sr != 16000 or len(samples) == 0:
            raise RuntimeError("音频采样率或时长无效")
        dur = float(len(samples)) / float(sr)
        if dur > float(MAX_DURATION_SEC) + 0.6:
            samples = samples[: 16000 * MAX_DURATION_SEC]
            dur = float(MAX_DURATION_SEC)
        return np.ascontiguousarray(samples, dtype=np.float32), dur


def _suffix_for_upload(filename: str | None, content_type: str | None) -> str:
    ct = str(content_type or "").split(";", 1)[0].strip().lower()
    if ct in {"audio/mp4", "audio/m4a", "audio/x-m4a"}:
        return ".m4a"
    if ct == "audio/ogg":
        return ".ogg"
    if ct in {"audio/wav", "audio/x-wav"}:
        return ".wav"
    if ct in {"audio/mpeg", "audio/mp3"}:
        return ".mp3"
    ext = Path(filename or "").suffix.lower()
    if ext in {".webm", ".m4a", ".mp4", ".ogg", ".wav", ".mp3"}:
        return ext
    return ".webm"


def _is_loopback_host(host_header: str, peer_host: str) -> bool:
    peer = (peer_host or "").strip().lower().split("%")[0]
    if peer not in {"127.0.0.1", "::1", "localhost", "testclient"}:
        return False
    h_raw = (host_header or "").strip().lower()
    if not h_raw:
        return True
    parsed = urlsplit(f"//{h_raw}")
    hn = (parsed.hostname or "").strip().lower()
    allowed = {"127.0.0.1", "localhost", "::1"}
    if peer == "testclient":
        allowed = allowed | {"testserver", "testclient"}
    return hn in allowed


def _check_auth_strict(conn: Any, *, require_no_origin: bool = True) -> tuple[bool, int, str]:
    """全端点 Fail-Closed 鉴权：未配置有效 local_ai.key、非回环 Host、带浏览器 Origin 或 Bearer 不匹配一律拒接。"""
    expected = _read_api_key()
    if not expected:
        return False, 403, "未配置有效 local_ai.key，拒绝访问本机语音侧车"
    headers = getattr(conn, "headers", None) or {}
    client = getattr(conn, "client", None)
    peer = str(getattr(client, "host", "") or "")
    host_hdr = str(headers.get("host") or "")
    if not _is_loopback_host(host_hdr, peer):
        return False, 403, "仅允许本机回环连接"
    if require_no_origin and str(headers.get("origin") or "").strip():
        return False, 403, "仅允许引擎内部代理连接本机语音侧车"
    auth = str(headers.get("authorization") or "").strip()
    token = auth[7:].strip() if auth.lower().startswith("bearer ") else ""
    if not token or not hmac.compare_digest(token, expected):
        return False, 403, "local_ai.key 鉴权失败"
    return True, 200, ""


app = FastAPI(title="ibkrAI Local STT", docs_url=None, redoc_url=None, openapi_url=None)


@app.middleware("http")
async def _fail_closed_http_auth_middleware(request: Request, call_next: Any) -> Any:
    """在 FastAPI 解析 multipart/UploadFile 之前短路拦截所有未授权或跨源 HTTP 请求。"""
    ok_auth, code, err = _check_auth_strict(request, require_no_origin=True)
    if not ok_auth:
        return JSONResponse({"ok": False, "ready": False, "error": err}, status_code=code)
    return await call_next(request)


def _is_kws_only() -> bool:
    """是否运行于轻量仅唤醒模式（不加载 1.7B MLX 语音转写模型，释放 ~1.5GB 内存，ADR-0029）。"""
    return (os.environ.get("IBKR_LOCAL_STT_KWS_ONLY") or "0").strip().lower() in {"1", "true", "yes", "on"}


@app.on_event("startup")
def _warmup_on_boot() -> None:
    if not _is_kws_only():
        try:
            _ensure_model()
        except Exception as exc:
            log.warning("STT startup warmup skipped: %s", exc)
    else:
        log.info("18081 运行于 KWS-only 轻量仅唤醒模式（跳过 1.7B MLX 模型加载）")
    try:
        _ensure_kws()
    except Exception as exc:
        log.info("KWS startup warmup skipped: %s", exc)


@app.get("/health")
def health(request: Request) -> JSONResponse:
    ok_auth, code, err = _check_auth_strict(request, require_no_origin=True)
    if not ok_auth:
        return JSONResponse({"ok": False, "error": err}, status_code=code)
    if _is_kws_only():
        kws_ok = _KWS_SPOTTER is not None
        if not kws_ok:
            try:
                _ensure_kws()
                kws_ok = _KWS_SPOTTER is not None
            except Exception:
                kws_ok = False
        return JSONResponse(
            {
                "ok": kws_ok,
                "kws_only": True,
                "model": _KWS_MODEL_NAME or "kws-only-3.3M",
                "backend": "sherpa-onnx-kws",
                "rss_mb": _rss_mb(),
                "error": _KWS_LOAD_ERR if not kws_ok else "",
            },
            status_code=200 if kws_ok else 503,
        )
    ok = _MODEL is not None
    return JSONResponse(
        {
            "ok": ok,
            "model": _MODEL_NAME or os.environ.get("IBKR_LOCAL_STT_MODEL") or "Qwen3-ASR-1.7B-4bit",
            "backend": "mlx",
            "rss_mb": _rss_mb(),
            "error": _LOAD_ERR if not ok else "",
        },
        status_code=200 if ok else 503,
    )


@app.get("/v1/models")
def list_models(request: Request) -> JSONResponse:
    ok_auth, code, err = _check_auth_strict(request, require_no_origin=True)
    if not ok_auth:
        return JSONResponse({"ok": False, "error": err}, status_code=code)
    name = _MODEL_NAME or "Qwen3-ASR-1.7B-4bit"
    return JSONResponse({"object": "list", "data": [{"id": name, "object": "model"}]})


@app.post("/v1/audio/transcriptions")
async def transcribe_endpoint(
    request: Request,
    file: UploadFile = File(...),
    model: str = Form(""),
    language: str = Form(""),
    prompt: str = Form(""),
    context: str = Form(""),
    partial: str = Form("0"),
) -> JSONResponse:
    global _FULL_WAITING
    del model
    ok_auth, code, err = _check_auth_strict(request, require_no_origin=True)
    if not ok_auth:
        return JSONResponse({"ok": False, "error": err}, status_code=code)
    if _is_kws_only():
        return JSONResponse(
            {
                "ok": False,
                "kws_only": True,
                "error": "本机 18081 运行于轻量仅唤醒模式（KWS-only），语音识别已由云端 Gemini 4 直通接管",
            },
            status_code=503,
        )

    is_partial = str(partial or "").strip().lower() in {"1", "true", "yes"}
    raw = await file.read(MAX_AUDIO_BYTES + 1)
    if not raw:
        return JSONResponse({"ok": False, "error": "音频为空"}, status_code=400)
    if len(raw) > MAX_AUDIO_BYTES:
        return JSONResponse({"ok": False, "error": "音频超过 2MB 上限"}, status_code=413)

    if is_partial:
        if await request.is_disconnected() or _INFER_SEM.locked() or _FULL_WAITING > 0:
            return JSONResponse({"ok": False, "busy": True, "partial": True, "text": ""}, status_code=200)

    suffix = _suffix_for_upload(file.filename, file.content_type)
    ctx_text = (context or prompt or "").strip()[:480] or None
    lang_arg = (language or "").strip() or None

    if not is_partial:
        _FULL_WAITING += 1
        try:
            await _INFER_SEM.acquire()
        finally:
            _FULL_WAITING = max(0, _FULL_WAITING - 1)
    else:
        await _INFER_SEM.acquire()
    try:
        t0 = time.monotonic()
        try:
            if is_partial and (_FULL_WAITING > 0 or await request.is_disconnected()):
                return JSONResponse({"ok": False, "busy": True, "partial": True, "text": ""}, status_code=200)
            samples, dur = await asyncio.to_thread(_decode_to_pcm16k, raw, suffix)
            if is_partial:
                if _FULL_WAITING > 0 or await request.is_disconnected():
                    return JSONResponse({"ok": False, "busy": True, "partial": True, "text": ""}, status_code=200)
                if len(samples) > 40000:
                    samples = samples[-40000:]
                    if not isinstance(samples, list):
                        import numpy as np

                        samples = np.ascontiguousarray(samples, dtype=np.float32)
                    dur = float(len(samples)) / 16000.0
            mdl = await asyncio.to_thread(_ensure_model)
            if is_partial and (_FULL_WAITING > 0 or await request.is_disconnected()):
                return JSONResponse({"ok": False, "busy": True, "partial": True, "text": ""}, status_code=200)
            res = await asyncio.to_thread(
                mdl.transcribe,
                samples,
                language=lang_arg,
                temperature=0.0,
                context=ctx_text,
            )
            text = str(getattr(res, "text", "") or "").strip()
            ms = int(round((time.monotonic() - t0) * 1000))
            payload: dict[str, Any] = {
                "ok": True,
                "text": text,
                "language": str(getattr(res, "language", "") or ""),
                "duration_sec": round(dur, 2),
                "latency_ms": ms,
                "model": _MODEL_NAME,
            }
            if is_partial:
                payload["partial"] = True
            return JSONResponse(payload)
        except Exception as exc:
            return JSONResponse({"ok": False, "error": str(exc)[:180]}, status_code=500)
    finally:
        _INFER_SEM.release()


@app.get("/v1/audio/wake-status")
def wake_status_endpoint(request: Request) -> JSONResponse:
    ok_auth, code, err = _check_auth_strict(request)
    if not ok_auth:
        return JSONResponse({"ok": False, "ready": False, "error": err}, status_code=code)
    ready = False
    err_msg = ""
    try:
        _, tok_set = _ensure_kws()
        ready = True
        tok_cnt = len(tok_set)
    except Exception as exc:
        err_msg = str(exc)
        tok_cnt = 0
    with _KWS_CONN_LOCK:
        active = _KWS_ACTIVE_CONNS
    return JSONResponse(
        {
            "ok": True,
            "ready": ready,
            "model": _KWS_MODEL_NAME or _kws_dir().name,
            "tokens_loaded": tok_cnt,
            "active_ws": active,
            "error": err_msg,
        }
    )


@app.post("/v1/audio/wake-validate")
async def wake_validate_endpoint(request: Request) -> JSONResponse:
    ok_auth, code, err = _check_auth_strict(request)
    if not ok_auth:
        return JSONResponse({"ok": False, "error": err}, status_code=code)
    try:
        body = await request.json()
    except Exception:
        return JSONResponse({"ok": False, "error": "JSON 无效"}, status_code=400)
    if not isinstance(body, dict):
        return JSONResponse({"ok": False, "error": "JSON 无效"}, status_code=400)
    kw = str(body.get("keyword") or "").strip()
    sens = str(body.get("sensitivity") or "mid").strip().lower()
    try:
        _, tok_set = await asyncio.to_thread(_ensure_kws)
        py_str, kws_line, norm_sens = _word_to_ppinyin(kw, sens, tok_set)
        return JSONResponse(
            {
                "ok": True,
                "keyword": kw,
                "pinyin": py_str,
                "kws_line": kws_line,
                "sensitivity": norm_sens,
            }
        )
    except ValueError as exc:
        return JSONResponse({"ok": False, "error": str(exc)}, status_code=400)
    except Exception as exc:
        return JSONResponse({"ok": False, "error": str(exc)}, status_code=503)


@app.websocket("/v1/audio/wake-ws")
async def wake_ws_endpoint(websocket: WebSocket) -> None:
    global _KWS_ACTIVE_CONNS
    ok_auth, _, _ = _check_auth_strict(websocket, require_no_origin=True)
    if not ok_auth:
        await websocket.close(code=4403)
        return

    over_cap = False
    with _KWS_CONN_LOCK:
        if _KWS_ACTIVE_CONNS >= MAX_KWS_WS_CONNS:
            over_cap = True
        else:
            _KWS_ACTIVE_CONNS += 1
    if over_cap:
        await websocket.close(code=4429)
        return

    try:
        await websocket.accept()
        try:
            spotter, tok_set = await asyncio.get_running_loop().run_in_executor(_KWS_EXECUTOR, _ensure_kws)
        except Exception as exc:
            await websocket.send_json({"type": "error", "message": str(exc)})
            await websocket.close(code=1011)
            return

        cur_kw = str(websocket.query_params.get("keyword") or "旺财旺财").strip() or "旺财旺财"
        cur_sens = str(websocket.query_params.get("sensitivity") or "mid").strip().lower()
        try:
            cur_py, kws_line, cur_sens = _word_to_ppinyin(cur_kw, cur_sens, tok_set)
        except ValueError as exc:
            await websocket.send_json({"type": "error", "message": str(exc)})
            await websocket.close(code=4400)
            return

        loop = asyncio.get_running_loop()
        stream = await loop.run_in_executor(_KWS_EXECUTOR, spotter.create_stream, kws_line)
        await websocket.send_json(
            {
                "type": "ready",
                "keyword": cur_kw,
                "pinyin": cur_py,
                "sensitivity": cur_sens,
                "sample_rate": 16000,
            }
        )

        import numpy as np

        total_samples = 0
        stream_base_sample = 0
        cur_epoch = 0
        started_at = time.monotonic()

        def _read_spotter_hit(st: Any) -> tuple[str, list[float]]:
            inner = getattr(spotter, "keyword_spotter", None)
            if inner is not None and hasattr(inner, "get_result"):
                res_obj = inner.get_result(st)
                kw = str(getattr(res_obj, "keyword", "") or "").lstrip("@").strip()
                ts_raw = getattr(res_obj, "timestamps", None) or []
                return kw, [float(x) for x in ts_raw]
            kw = str(spotter.get_result(st) or "").lstrip("@").strip()
            ts_fn = getattr(spotter, "timestamps", None)
            ts_raw = ts_fn(st) if callable(ts_fn) else []
            return kw, [float(x) for x in (ts_raw or [])]

        def _compute_hit_end(ts_list: list[float], cur_total: int) -> int:
            if ts_list:
                rel_end = int(round((float(ts_list[-1]) + 0.16) * 16000))
                return min(cur_total, max(stream_base_sample, stream_base_sample + rel_end))
            return cur_total

        def _feed_pcm(samples_f32: Any, cur_total: int, expected_kw: str, line_to_recreate: str) -> tuple[str, int]:
            nonlocal stream, stream_base_sample
            stream.accept_waveform(16000, samples_f32)
            matched = ""
            hit_end = cur_total
            while spotter.is_ready(stream):
                spotter.decode_stream(stream)
                kw, ts_list = _read_spotter_hit(stream)
                if kw:
                    if kw == expected_kw:
                        matched = kw
                        hit_end = _compute_hit_end(ts_list, cur_total)
                        stream = spotter.create_stream(line_to_recreate)
                        stream_base_sample = cur_total
                        break
                    spotter.reset_stream(stream)
            return matched, hit_end

        def _flush_stream(cur_total: int, expected_kw: str, line_to_recreate: str) -> tuple[str, int]:
            nonlocal stream, stream_base_sample
            stream.input_finished()
            matched = ""
            hit_end = cur_total
            while spotter.is_ready(stream):
                spotter.decode_stream(stream)
                kw, ts_list = _read_spotter_hit(stream)
                if kw:
                    if kw == expected_kw:
                        matched = kw
                        hit_end = _compute_hit_end(ts_list, cur_total)
                        break
                    spotter.reset_stream(stream)
            stream = spotter.create_stream(line_to_recreate)
            stream_base_sample = cur_total
            return matched, hit_end

        while (time.monotonic() - started_at) < MAX_KWS_CONN_SEC:
            msg = await websocket.receive()
            if msg.get("type") == "websocket.disconnect":
                break
            raw_bytes = msg.get("bytes")
            if raw_bytes is not None:
                blen = len(raw_bytes)
                if blen < 2 or blen > MAX_KWS_PCM_BYTES or (blen % 2) != 0:
                    await websocket.close(code=1009)
                    break
                arr = np.frombuffer(raw_bytes, dtype="<i2").astype(np.float32) / 32768.0
                total_samples += blen // 2
                hit, hit_end = await loop.run_in_executor(_KWS_EXECUTOR, _feed_pcm, arr, total_samples, cur_kw, kws_line)
                if hit:
                    await websocket.send_json(
                        {
                            "type": "wake",
                            "keyword": hit,
                            "end_sample": hit_end,
                            "epoch": cur_epoch,
                            "ts": time.time(),
                        }
                    )
                continue

            raw_text = msg.get("text")
            if raw_text is not None:
                if len(raw_text.encode("utf-8", errors="ignore")) > MAX_KWS_TEXT_BYTES:
                    await websocket.close(code=1009)
                    break
                try:
                    ev = json.loads(raw_text)
                except Exception:
                    continue
                if not isinstance(ev, dict):
                    continue
                etype = str(ev.get("type") or "").strip().lower()
                if etype == "ping":
                    await websocket.send_json({"type": "pong"})
                elif etype == "reset":
                    if isinstance(ev.get("epoch"), int):
                        cur_epoch = int(ev["epoch"])
                    stream = await loop.run_in_executor(_KWS_EXECUTOR, spotter.create_stream, kws_line)
                    total_samples = 0
                    stream_base_sample = 0
                    await websocket.send_json({"type": "reset_ok", "epoch": cur_epoch})
                elif etype == "flush":
                    hit, hit_end = await loop.run_in_executor(_KWS_EXECUTOR, _flush_stream, total_samples, cur_kw, kws_line)
                    if hit:
                        await websocket.send_json(
                            {
                                "type": "wake",
                                "keyword": hit,
                                "end_sample": hit_end,
                                "epoch": cur_epoch,
                                "ts": time.time(),
                            }
                        )
                elif etype == "config":
                    next_kw = str(ev.get("keyword") or cur_kw).strip()
                    next_sens = str(ev.get("sensitivity") or cur_sens).strip().lower()
                    try:
                        next_py, next_line, norm_sens = _word_to_ppinyin(next_kw, next_sens, tok_set)
                    except ValueError as exc:
                        await websocket.send_json({"type": "error", "message": str(exc)})
                        continue
                    if isinstance(ev.get("epoch"), int):
                        cur_epoch = int(ev["epoch"])
                    cur_kw, cur_py, kws_line, cur_sens = next_kw, next_py, next_line, norm_sens
                    stream = await loop.run_in_executor(_KWS_EXECUTOR, spotter.create_stream, kws_line)
                    total_samples = 0
                    stream_base_sample = 0
                    await websocket.send_json(
                        {
                            "type": "config_ok",
                            "keyword": cur_kw,
                            "pinyin": cur_py,
                            "sensitivity": cur_sens,
                            "epoch": cur_epoch,
                        }
                    )
    except WebSocketDisconnect:
        pass
    finally:
        with _KWS_CONN_LOCK:
            _KWS_ACTIVE_CONNS = max(0, _KWS_ACTIVE_CONNS - 1)


if __name__ == "__main__":
    host = (os.environ.get("IBKR_LOCAL_STT_HOST") or "127.0.0.1").strip()
    if host not in {"127.0.0.1", "localhost", "::1"}:
        raise SystemExit("local_stt_server 仅允许监听本机回环地址")
    if not _read_api_key():
        raise SystemExit("安全拦截：未配置有效 local_ai.key，拒绝启动 local_stt_server（Fail-Closed）")
    port = int(os.environ.get("IBKR_LOCAL_STT_PORT") or "18081")
    uvicorn.run(app, host=host, port=port, log_level="warning")
