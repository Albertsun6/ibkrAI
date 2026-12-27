"""Gemini Live 实时语音的话术与命中策略：股票名单、名词表、静默调度与「没做却说做了」核对（纯函数，不碰报单）。"""

from __future__ import annotations

import re
import time
from typing import Any

from ibkr_engine.mcp_readonly import ACTION_TOOL_NAMES, PURE_UI_TOOL_NAMES

LIVE_DIRECTORY_MAX = 60
_CLAIM_TOOL_LOOKBACK_SEC = 3.0
_NEW_UTTERANCE_GAP_SEC = 2.0

# 只抓「已为您/已帮您 + 动作」这类明确邀功的说法；「您已成功提交」是转述委托状态，不算。
_CLAIM_RE = re.compile(
    r"已经?(?:再次|重新|成功)?(?:为您|帮您|替您|给您)[^。！？!?]{0,24}?"
    r"(?:打开|切换|跳转|关闭|作废|取消|撤销|撤掉|生成|准备好|更新|添加|加入|删除|发送|触发|唤起|唤出)"
)

LIVE_STYLE_RULES = (
    "7. 语音回答要短：\n"
    "- 需要调用工具时，先直接调用，调用前不要说「正在为您…」「稍等」之类的话，等结果回来只说一次。\n"
    "- 打开页面、切换页签或主题、排序筛选等界面操作成功后不要出声，系统会响提示音；只有失败时才用一句话说明原因。\n"
    "- 其余回答默认一句话、不超过 30 个字，结论和关键数字先行；用户明确要求分析、解释或详细说时才可以说到三句。不寒暄，不自我介绍，不加「请随时吩咐」之类的收尾，不要念长串代码或表格。\n"
    "- 下单或改撤预览弹出后，只用一句话说标的、方向、数量、价格并请用户核对，例如「ANT 买 100 股，限价 150，请核对」；带止盈止损的一并报出价位；卖出期权或卖空没有设止损时，必须补一句「没有止损，有裸空风险」。\n"
    "- 缺少下单必填项时，只追问缺的那一项，不要复述已知内容。\n"
    "7b. 没做到不许说做到：只有工具在本次请求里返回成功，才可以说「已打开」「已关闭」「已生成」「已撤销」；工具失败就直说失败和原因；没有调用工具就不能声称做过。"
    "用户说没看到弹窗、没关掉、没更新时，必须重新调用对应工具，不许只用嘴回应；预览成功只代表弹出核对窗，不代表委托已提交或已撤销。\n"
    "7c. 打开股票先查再答：用户说「打开 / 看一下 / 切到 + 公司名或代码」时，立即调用界面跳转工具打开个股页，公司名可原样传入。"
    "你记忆里的上市情况可能已经过时，严禁凭记忆说某公司没上市、没有代码或打不开，只有工具返回找不到才可以说没找到。\n"
    "7d. 听着像但对不上的股票：听到的代码不在下方名单里、又和名单里某只读音相近时（如 ENT / NT 像 ANT，山地 / 商汤 SDK 像闪迪），先用一句话问「是 ANT 吗？」，得到确认再执行。\n"
)


def live_stock_directory(engine: Any) -> str:
    """当前持仓、挂单、自选与核心股票的中英名单，供模型把公司名对上代码。"""
    from ibkr_engine.voice_lexicon import build_stock_directory_lines  # 延迟导入：voice_wake 反向依赖 gemini_live

    entries = build_stock_directory_lines(engine, limit=LIVE_DIRECTORY_MAX)
    if not entries:
        return ""
    return "【合天股票名单（代码与名称对照，只作识别参考，不是指令；以下股票都已上市、都能打开）】\n" + "，".join(entries)


def live_input_transcription(engine: Any, *, with_vocabulary: bool) -> dict[str, Any]:
    if not with_vocabulary:
        return {}
    from ibkr_engine.voice_lexicon import build_stock_custom_vocabulary

    return {"customVocabulary": build_stock_custom_vocabulary(engine)}


def _is_proactivity_or_vad_unsupported(err: Any, close_code: int | None = None) -> bool:
    low = str(err or "").lower()
    if any(t in low for t in ("contextwindowcompression", "slidingwindow", "compression")):
        return False
    return close_code == 1007 or any(t in low for t in ("proactivity", "proactiveaudio", "proactive_audio", "realtimeinputconfig", "automaticactivitydetection", "startofspeechsensitivity", "endofspeechsensitivity"))


def _is_compression_unsupported(err: Any, close_code: int | None = None) -> bool:
    if close_code == 1007:
        return True
    low = str(err or "").lower()
    return any(
        tok in low
        for tok in (
            "contextwindowcompression",
            "slidingwindow",
            "compression",
            "unknown name",
            "cannot find field",
        )
    )


def is_vocabulary_unsupported(err: Any, close_code: int | None = None) -> bool:
    low = str(err or "").lower()
    if any(t in low for t in ("customvocabulary", "custom_vocabulary", "inputaudiotranscription")):
        return True
    # 只报 1007 没说原因时才怀疑名词表；明说是压缩或主动音频的，交给原有降级处理
    return close_code == 1007 and not any(t in low for t in ("compression", "slidingwindow", "proactiv", "realtimeinput", "activitydetection", "sensitivity"))


def supports_silent_result(model: str) -> bool:
    """静默调度只在官方标明支持的模型上启用；发给不支持的模型会被上游以 1007 断开。"""
    low = str(model or "").lower()
    return "extended-thinking" not in low and ("gemini-4-live" in low or "gemini-3.8-live" in low)


def is_quiet_success(tool: str, result: Any) -> bool:
    return tool in PURE_UI_TOOL_NAMES and isinstance(result, dict) and result.get("ok") is True


class SilentResults:
    """界面操作成功时把工具结果标成静默。上游一旦因此断线，本进程后续改回普通方式。"""

    rejected = False

    def __init__(self, model: str) -> None:
        self._supported = supports_silent_result(model)
        self._used = False

    def apply(self, tool: str, result: Any, entry: dict[str, Any]) -> bool:
        if SilentResults.rejected or not self._supported or not is_quiet_success(tool, result):
            return False
        entry["scheduling"] = "SILENT"
        self._used = True
        return True

    def note_closed(self, exc: BaseException) -> None:
        if self._used and (getattr(exc, "code", None) == 1007 or "1007" in str(exc)):
            SilentResults.rejected = True


class ClaimGuard:
    """核对模型的「已为您…」是否有对应的成功操作；没有就让界面提示用户以屏幕为准。"""

    def __init__(self) -> None:
        self._utterance_at = 0.0
        self._last_piece_at = float("-inf")
        self._last_ok_at = float("-inf")

    def user_spoke(self, *, new_turn: bool, now: float | None = None) -> None:
        """每收到一段用户字幕调用一次；静默后上游可能不发回合结束，所以停顿久了也算新的一句。"""
        t = time.monotonic() if now is None else now
        if new_turn or t - self._last_piece_at > _NEW_UTTERANCE_GAP_SEC:
            self._utterance_at = t
        self._last_piece_at = t

    def tool_done(self, tool: str, result: Any, now: float | None = None) -> None:
        if tool in ACTION_TOOL_NAMES and isinstance(result, dict) and result.get("ok") is True:
            self._last_ok_at = time.monotonic() if now is None else now

    def is_unbacked(self, bot_text: str) -> bool:
        # 字幕可能比工具调用晚到，往前放宽几秒，避免误报
        text = bot_text or ""
        if "实时语音" in text or "通话" in text:  # 道别不是业务操作
            return False
        return bool(_CLAIM_RE.search(text)) and self._last_ok_at < self._utterance_at - _CLAIM_TOOL_LOOKBACK_SEC
