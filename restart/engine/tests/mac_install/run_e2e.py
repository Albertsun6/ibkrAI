"""Mac 安装包实测：在隔离的 HOME 里真的装、升、退、备份、恢复、卸载。不是 pytest 用例，发包前手动跑：

    python scripts/build_mac_package.py --arch arm64 --allow-dirty --out /tmp/x/dist
    python tests/mac_install/run_e2e.py /tmp/x/dist /tmp/x/work [场景…]

真的部分：安装脚本、安装包、Python、引擎、网页接口、数据库。假的部分：launchctl（见 fake_launchctl.py）、券商、open。
PATH 最前面放了绊线：安装和运行过程中只要有人调用 git、python3、uv、编译器等开发工具，就会留下记录并判失败。
每个场景用自己的 HOME 和端口，可以同时跑。
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import functools
import hashlib
import http.server
import json
import os
from pathlib import Path
import platform
import re
import shutil
import signal
import socket
import sqlite3
import subprocess
import sys
import tarfile
import threading
import time
import traceback
import urllib.error
import urllib.request

HERE = Path(__file__).resolve().parent
TRIPWIRES = ("git", "python3", "python", "pip", "pip3", "uv", "brew", "node", "npm", "cc", "gcc", "clang", "make", "xcrun", "xcode-select", "swift")
FIRST_PORT = 8850


def free_port(start: int) -> int:
    for port in range(start, start + 9):
        with socket.socket() as s:
            if s.connect_ex(("127.0.0.1", port)) != 0:
                return port
    raise RuntimeError("没有空端口")


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class Mac:
    """一台「干净的电脑」：自己的 HOME，PATH 里没有开发工具。"""

    def __init__(self, work: Path, name: str, port: int | None) -> None:
        self.root = work / name
        shutil.rmtree(self.root, ignore_errors=True)
        self.home = self.root / "home"
        self.base = self.home / "Library" / "Application Support" / "Hetian"
        self.bin = self.root / "bin"
        self.trip = self.root / "trip.log"
        self.opened = self.root / "opened.log"
        self.bin.mkdir(parents=True)
        self.home.mkdir()
        for tool in TRIPWIRES:
            self._stub(tool, f'echo "{tool} $*" >> "$TRIPWIRE_LOG"; exit 97')
        shims = self.root / "shims"
        shims.mkdir()
        self.shims = shims
        self._stub("launchctl", f'exec "{sys.executable}" "{HERE / "fake_launchctl.py"}" "$@"', shims)
        self._stub("open", f'echo "$*" >> "{self.opened}"', shims)
        self.port = port
        if port:
            (self.base / "program").mkdir(parents=True)
            (self.base / "program" / "install.json").write_text(json.dumps({"port": port}))

    def _stub(self, name: str, body: str, folder: Path | None = None) -> None:
        path = (folder or self.bin) / name
        path.write_text(f"#!/bin/sh\n{body}\n")
        path.chmod(0o755)

    def env(self, **extra: str) -> dict[str, str]:
        return {
            "HOME": str(self.home), "USER": "tester", "TMPDIR": str(self.root), "LANG": "zh_CN.UTF-8",
            "PATH": f"{self.shims}:{self.bin}:/usr/bin:/bin:/usr/sbin:/sbin",
            "TRIPWIRE_DIR": str(self.bin), "TRIPWIRE_LOG": str(self.trip), "IBKR_ENGINE_DISABLE_KEYCHAIN": "1", **extra,
        }

    def run(self, script: Path, **extra: str) -> tuple[int, str]:
        p = subprocess.run(["/bin/bash", str(script)], env=self.env(**extra), capture_output=True, text=True, timeout=420, stdin=subprocess.DEVNULL)
        text = p.stdout + p.stderr
        with (self.root / "installer.log").open("a") as fh:
            fh.write(f"$ {script.name} {extra}\n{text}\n[{p.returncode}]\n\n")
        return p.returncode, text

    def current(self) -> str:
        return (self.base / "program" / "current").read_text().strip()

    def get(self, path: str) -> dict:
        port = json.loads((self.base / "program" / "install.json").read_text())["port"]
        with urllib.request.urlopen(f"http://127.0.0.1:{port}{path}", timeout=5) as r:
            raw = r.read().decode()
        return json.loads(raw) if path.startswith(("/api", "/healthz")) else {"html": raw}

    def call(self, path: str, body: dict | None = None, method: str = "POST") -> dict:
        port = json.loads((self.base / "program" / "install.json").read_text())["port"]
        csrf = re.search(r'name="ibkr-csrf" content="([^"]+)"', self.get("/")["html"]).group(1)
        req = urllib.request.Request(f"http://127.0.0.1:{port}{path}", method=method, data=json.dumps(body or {}).encode(),
                                     headers={"Content-Type": "application/json", "X-CSRF-Token": csrf, "Origin": f"http://127.0.0.1:{port}"})
        try:
            with urllib.request.urlopen(req, timeout=200) as r:
                return json.load(r)
        except urllib.error.HTTPError as exc:
            return json.load(exc)

    def settle(self, old_boot: str, within: float = 200) -> dict:
        """等升级或恢复定下来，和页面用同样的判断。"""
        end = time.monotonic() + within
        while time.monotonic() < end:
            try:
                s = self.get("/api/system/update/status")
                if s["boot_id"] != old_boot and not s["pending_upgrade"] and not s["draining"]:
                    return s
            except (OSError, ValueError):
                pass
            time.sleep(0.5)
        raise AssertionError("等不到结果")

    def fill(self) -> None:
        """往账本和个人设置里放虚构内容。"""
        r = self.call("/api/setup/settings", {"timezone": "Europe/London"}, "PUT")
        assert r["ok"], r
        r = self.call("/api/setup/progress", {"step": "finish", "done": True}, "PUT")
        assert r["ok"], r
        db = sqlite3.connect(self.base / "data" / "engine.db", timeout=20)
        with db:
            db.executemany("INSERT OR REPLACE INTO engine_meta(key, value) VALUES (?, ?)", [(f"demo.{i}", f"虚构记录 {i}") for i in range(500)])
            db.execute("INSERT INTO outbound_events VALUES ('demo.1', 'demo', '{}', '2026-01-02T00:00:00+00:00', '2026-01-02T00:00:00+00:00')")
        db.close()

    def content(self) -> dict[str, str]:
        """数据里使用者在意的内容：数据库逐表逐行，个人设置逐文件。运行时自己会变的不算。"""
        out = {}
        data = self.base / "data"
        for path in sorted((data / "user").rglob("*")):
            if path.is_file():
                out[f"user/{path.name}"] = sha(path)
        db = sqlite3.connect(data / "engine.db", timeout=20)
        for (table,) in db.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name").fetchall():
            if table in {"panel_audit", "sqlite_sequence"}:
                continue
            rows = [r for r in db.execute(f'SELECT * FROM "{table}"').fetchall() if table not in {"engine_meta", "outbound_events"} or str(r[0]).startswith("demo.")]
            out[f"db/{table}"] = hashlib.sha256(repr(sorted(map(repr, rows))).encode()).hexdigest()
        out["db/schema"] = hashlib.sha256(repr(db.execute("SELECT sql FROM sqlite_master ORDER BY name").fetchall()).encode()).hexdigest()
        db.close()
        return out

    def stop(self) -> None:
        subprocess.run([str(self.shims / "launchctl"), "bootout", f"gui/{os.getuid()}/com.hetian.engine"], env=self.env(), check=False, capture_output=True)
        for _ in range(60):
            if not list(self.home.glob(".fake-launchd-*")):
                return
            time.sleep(0.5)

    def no_tools_used(self) -> None:
        assert not self.trip.exists(), f"调用了开发工具：{self.trip.read_text()}"


def unzip(dist: Path, mac: Mac) -> Path:
    bundle = next(dist.glob("hetian-*-mac.zip"))
    dest = mac.home / "Downloads"
    subprocess.run(["ditto", "-x", "-k", str(bundle), str(dest)], check=True)
    folder = next(dest.iterdir())
    # 和浏览器下载的一样带上隔离标记。
    subprocess.run(["xattr", "-dr", "com.apple.quarantine", str(folder)], check=False, capture_output=True)
    subprocess.run(["xattr", "-wr", "com.apple.quarantine", "0081;00000000;Safari;", str(folder)], check=True)
    return folder


def variant(dist: Path, out: Path, version: str, patch: dict[str, str] | None = None) -> Path:
    """从真的安装包改出另一个版本。patch 是 {文件: 追加的代码}。"""
    done = out / "latest.json"
    if done.is_file():
        return out
    out.mkdir(parents=True, exist_ok=True)
    src = next(dist.glob("hetian-*-arm64.tar.gz"))
    tmp = out / "tree"
    shutil.rmtree(tmp, ignore_errors=True)
    with tarfile.open(src) as tar:
        tar.extractall(tmp, filter="data")
    old = next(tmp.iterdir())
    release = f"{version}-{hashlib.sha256(version.encode()).hexdigest()[:7]}"
    tree = old.rename(tmp / release)
    info = json.loads((tree / "package.json").read_text())
    info.update(id=release, version=version, git_sha=release[-7:])
    (tree / "package.json").write_text(json.dumps(info))
    (tree / "VERSION").write_text(version + "\n")
    init = tree / "restart/engine/src/ibkr_engine/__init__.py"
    init.write_text(re.sub(r'__version__\s*=\s*"[^"]+"', f'__version__ = "{version}"', init.read_text()))
    for rel, code in (patch or {}).items():
        path = tree / "restart/engine/src/ibkr_engine" / rel
        path.write_text(path.read_text() + "\n" + code)
    dest = out / f"hetian-{release}-arm64.tar.gz"
    with tarfile.open(dest, "w:gz", compresslevel=1) as tar:
        tar.add(tree, arcname=release)
    shutil.rmtree(tmp)
    shutil.copy(dist / "install.sh", out / "install.sh")
    done.write_text(json.dumps({"id": release, "version": version, "git_sha": release[-7:], "notes": ["虚构的更新说明"],
                                "files": {"arm64": {"name": dest.name, "sha256": sha(dest), "size": dest.stat().st_size}}}))
    return out


class Quiet(http.server.SimpleHTTPRequestHandler):
    cut_after: int | None = None
    seen: list[str] = []

    def log_message(self, *a: object) -> None:
        pass

    def do_GET(self) -> None:  # noqa: N802
        type(self).seen.append(f"{self.path} {self.headers.get('Range') or ''}")
        path = Path(self.translate_path(self.path))
        if not path.is_file():
            self.send_error(404)
            return
        raw, start = path.read_bytes(), 0
        if m := re.match(r"bytes=(\d+)-", self.headers.get("Range") or ""):
            start = int(m.group(1))
            self.send_response(206)
            self.send_header("Content-Range", f"bytes {start}-{len(raw) - 1}/{len(raw)}")
        else:
            self.send_response(200)
        self.send_header("Content-Length", str(len(raw) - start))
        self.end_headers()
        body = raw[start:]
        if type(self).cut_after is not None and path.suffix == ".gz":
            body = body[: type(self).cut_after]
            type(self).cut_after = None
            self.close_connection = True
        self.wfile.write(body)


def serve(folder: Path, port: int) -> tuple[http.server.ThreadingHTTPServer, type[Quiet]]:
    handler = type("H", (Quiet,), {"seen": [], "cut_after": None})
    server = http.server.ThreadingHTTPServer(("127.0.0.1", port), functools.partial(handler, directory=str(folder)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, handler


# ---------- 场景 ----------

def fresh(dist: Path, work: Path, port: int) -> list[str]:
    """从零双击安装 → 向导；重跑；卸载；重装接着用。"""
    mac, notes = Mac(work, "fresh", port), []
    try:
        folder = unzip(dist, mac)
        began = time.monotonic()
        code, text = mac.run(folder / "安装合天.command")
        assert code == 0, text
        notes.append(f"安装用时 {time.monotonic() - began:.0f} 秒")
        html = mac.get("/")["html"]
        assert 'id="setup-wizard" data-pending="1"' in html, "打开不是向导"
        assert mac.opened.read_text().strip() == f"http://127.0.0.1:{port}/"
        assert 'id="backup-box"' in html
        assert not subprocess.run(["xattr", "-r", str(mac.base / "program")], capture_output=True, text=True).stdout.count("quarantine")
        fill_before = mac.get("/api/setup")["features"]
        assert {f["name"] for f in fill_before if f["on"]} == {"news", "picks"}
        mac.fill()
        before = mac.content()
        boot = mac.get("/healthz")["boot_id"]
        code, text = mac.run(folder / "安装合天.command")
        assert code == 0 and "已经装过" in text, text
        assert mac.get("/healthz")["boot_id"] != boot, "重跑后服务没有重启"
        after = mac.content()
        assert after == before, f"重跑后数据变了：{sorted(k for k in before.keys() | after.keys() if before.get(k) != after.get(k))}"
        plist = mac.home / "Library/LaunchAgents/com.hetian.engine.plist"
        assert subprocess.run(["plutil", "-lint", str(plist)], capture_output=True).returncode == 0
        outside = [p for p in mac.home.iterdir() if p.name not in {"Library", "Downloads"} and not p.name.startswith(".fake")]
        assert not outside, f"写到了别处：{outside}"
        code, text = mac.run(folder / "卸载合天.command")
        assert code == 0 and "已卸载" in text, text
        assert not (mac.base / "program").exists() and not plist.exists(), "没删干净"
        assert mac.content() == before, "卸载后数据变了"
        code, text = mac.run(folder / "安装合天.command")
        assert code == 0, text
        assert mac.content() == before and 'data-pending="1"' not in mac.get("/")["html"], "重装后没接着用原来的数据"
        mac.no_tools_used()
    finally:
        mac.stop()
    return notes


def busy_port(dist: Path, work: Path, port: int) -> list[str]:
    """默认端口 8787 被占：自动换一个并说明。"""
    mac = Mac(work, "busy_port", None)
    blocker = None
    try:
        with socket.socket() as s:
            taken = s.connect_ex(("127.0.0.1", 8787)) == 0
        if not taken:
            blocker = socket.create_server(("127.0.0.1", 8787))
        code, text = mac.run(unzip(dist, mac) / "安装合天.command")
        assert code == 0 and "端口 8787 被别的程序占着" in text, text
        assert 'data-pending="1"' in mac.get("/")["html"]
        mac.no_tools_used()
        return [line.strip() for line in text.splitlines() if "8787" in line]
    finally:
        mac.stop()
        if blocker:
            blocker.close()


def network(dist: Path, work: Path, port: int) -> list[str]:
    """一行命令从网上装：断网、下到一半断、续传、文件被改。"""
    mac, notes = Mac(work, "network", port), []
    script = work / "network" / "piped.sh"
    script.write_text(f'cat "{dist / "install.sh"}" | /bin/bash\n')
    web = free_port(port + 20)
    source = f"http://127.0.0.1:{web}/"
    server = None
    try:
        code, text = mac.run(script, HETIAN_SOURCE=source)
        assert code == 1 and "连不上下载地址" in text, text
        # 打包时没写更新地址（--source ""）的安装脚本：说清楚缺程序文件，不去联网。
        no_source = work / "network" / "no_source.sh"
        plain = re.sub(r"(?m)^SOURCE_DEFAULT=.*$", 'SOURCE_DEFAULT=""', (dist / "install.sh").read_text())
        (work / "network" / "install.sh").write_text(plain)
        no_source.write_text(f'cat "{work / "network" / "install.sh"}" | /bin/bash\n')
        code, text = mac.run(no_source)
        assert code == 1 and "程序文件" in text, text
        code, text = mac.run(script, HETIAN_SOURCE="http://example.com/")
        assert code == 1 and "https://" in text, text
        bad = work / "network" / "bad"
        shutil.copytree(dist, bad)
        tarball = next(bad.glob(f"*-{platform.machine()}.tar.gz"))
        raw = bytearray(tarball.read_bytes())
        raw[len(raw) // 2] ^= 1
        tarball.write_bytes(raw)
        server, _ = serve(bad, web)
        code, text = mac.run(script, HETIAN_SOURCE=source)
        assert code == 1 and "不一致" in text and not (mac.base / "program/current").exists(), text
        server.shutdown(); server.server_close()
        server, handler = serve(dist, web)
        handler.cut_after = 9_000_000
        code, text = mac.run(script, HETIAN_SOURCE=source)
        assert code == 1 and "下载中断" in text, text
        code, text = mac.run(script, HETIAN_SOURCE=source)
        assert code == 0, text
        assert any("bytes=9000000-" in s for s in handler.seen), handler.seen
        notes.append("断在 9 MB 处，重跑从 9 MB 接着下")
        chk = mac.call("/api/system/update/check")
        assert chk.get("state") == "up_to_date", chk
        mac.no_tools_used()
    finally:
        if server:
            server.shutdown()
        mac.stop()
    return notes


def interrupted(dist: Path, work: Path, port: int) -> list[str]:
    """安装过程中在不同时间点强行杀掉，重跑都能装好。"""
    mac, notes = Mac(work, "interrupted", port), []
    try:
        folder = unzip(dist, mac)
        for delay in (0.3, 1.0, 2.0, 3.5, 5.0):
            p = subprocess.Popen(["/bin/bash", str(folder / "安装合天.command")], env=mac.env(), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, start_new_session=True)
            time.sleep(delay)
            if p.poll() is None:
                os.killpg(p.pid, signal.SIGKILL)
            lines = p.communicate()[0].decode().strip().splitlines()
            notes.append(f"{delay}s：{lines[-1] if lines else '刚开始'}")
        # 「正在启动」之后才写端口、版本和自启动文件，这一段也要断得起。
        for delay in (0.0, 0.4, 1.5):
            p = subprocess.Popen(["/bin/bash", str(folder / "安装合天.command")], env=mac.env(), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, start_new_session=True)
            for line in p.stdout:
                if "正在启动" in line.decode():
                    break
            time.sleep(delay)
            assert p.poll() is None, "还没来得及中断就装完了"
            os.killpg(p.pid, signal.SIGKILL)
            p.communicate()
            notes.append(f"开始启动后 {delay}s：自启动文件{'已' if (mac.home / 'Library/LaunchAgents/com.hetian.engine.plist').exists() else '还没'}写")
        code, text = mac.run(folder / "安装合天.command")
        assert code == 0 and mac.get("/healthz")["ok"], text
        assert not list((mac.base / "program/versions").glob(".unpack*")), "留下了半截文件"
        mac.no_tools_used()
    finally:
        mac.stop()
    return notes


MIGRATE = '''
def _e2e_break(path):
    import sqlite3
    db = sqlite3.connect(path)
    with db:
        db.execute("CREATE TABLE e2e_new_version (x)")
        db.execute("DELETE FROM engine_meta WHERE key LIKE 'demo.%'")
        db.execute("DELETE FROM outbound_events")
    db.close()
'''

def upgrade(dist: Path, work: Path, port: int) -> list[str]:
    """页面里升级成功：数据和设置不变，只留一个旧版本。"""
    mac, notes = Mac(work, "upgrade", port), []
    server = None
    try:
        good = variant(dist, work / "v2", "2.0.0")
        web = free_port(port + 20)
        code, text = mac.run(unzip(dist, mac) / "安装合天.command", HETIAN_SOURCE=f"http://127.0.0.1:{web}/")
        assert code == 0, text
        mac.fill()
        first, before = mac.current(), mac.content()
        chk = mac.call("/api/system/update/check")
        assert not chk["ok"] and "网络" in chk["message"], chk
        server, _ = serve(good, web)
        chk = mac.call("/api/system/update/auto-boot")
        assert chk["update_available"] and not chk["upgraded"] and chk["notes"], chk
        assert mac.current() == first, "没点就升级了"
        began = time.monotonic()
        res = mac.call("/api/system/update/apply", {"expected_sha": chk["remote_sha_full"]})
        assert res["ok"] and res["restarting"], res
        seen = mac.settle(res["old_boot_id"])
        notes.append(f"页面升级用时 {time.monotonic() - began:.0f} 秒")
        assert seen["local_version"] == "2.0.0" and not seen["last_receipt"]["rolled_back"], seen
        assert mac.current().startswith("2.0.0-") and mac.content() == before, "升级后数据变了"
        assert any(b["kind"] == "before-upgrade" for b in mac.get("/api/backups")["backups"])
        assert mac.call("/api/setup/progress", {"step": "finish"}, "PUT")["ok"], "升级完还在拒绝写操作"
        # 再用新安装包（双击）升到 4.0.0，最早的版本应被清掉。
        newer = variant(dist, work / "v4", "4.0.0")
        code, text = mac.run(newer / "install.sh", HETIAN_SOURCE="")
        assert code == 0 and "升级好了" in text, text
        assert mac.current().startswith("4.0.0-") and mac.content() == before
        assert sorted(p.name.split("-")[0] for p in (mac.base / "program/versions").iterdir()) == ["2.0.0", "4.0.0"]
        code, text = mac.run(good / "install.sh", HETIAN_SOURCE="")
        assert code == 1 and "已经是更新的版本" in text, text
        assert mac.get("/healthz")["version"] == "4.0.0"
        mac.no_tools_used()
    finally:
        if server:
            server.shutdown()
        mac.stop()
    return notes


def _rollback(dist: Path, work: Path, port: int, name: str, version: str, patch: dict[str, str], want: str, *, power_cut: bool = False) -> list[str]:
    mac, notes = Mac(work, f"rollback_{name}", port), []
    try:
        code, text = mac.run(unzip(dist, mac) / "安装合天.command")
        assert code == 0, text
        mac.fill()
        first, before, boot = mac.current(), mac.content(), mac.get("/healthz")["boot_id"]
        bad = variant(dist, work / f"bad_{name}", version, patch)
        if power_cut:
            p = subprocess.Popen(["/bin/bash", str(bad / "install.sh")], env=mac.env(), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
            db = mac.base / "data/engine.db"
            for _ in range(400):
                pend = mac.base / "program/pending.json"
                if pend.is_file() and '"trying"' in pend.read_text() and "e2e_new_version" in str(sqlite3.connect(db).execute("SELECT name FROM sqlite_master").fetchall()):
                    break
                time.sleep(0.1)
            else:
                raise AssertionError("没等到试运行")
            fake = int(next(mac.home.glob(".fake-launchd-*")).read_text())
            os.kill(fake, signal.SIGKILL)
            for line in subprocess.run(["ps", "-axo", "pid=,command="], capture_output=True, text=True).stdout.splitlines():
                pid, _, command = line.strip().partition(" ")
                if str(mac.base / "program") in command:
                    os.kill(int(pid), signal.SIGKILL)
            next(mac.home.glob(".fake-launchd-*")).unlink()
            p.kill(); p.communicate()
            assert mac.current() == first
            subprocess.run([str(mac.shims / "launchctl"), "bootstrap", f"gui/{os.getuid()}", str(mac.home / "Library/LaunchAgents/com.hetian.engine.plist")], env=mac.env(), check=True)
            mac.settle(boot, 60)
        else:
            began = time.monotonic()
            code, text = mac.run(bad / "install.sh")
            assert code == 1 and "自动退回" in text and want in text, text
            notes.append(f"{time.monotonic() - began:.0f} 秒后退回：{text.strip().splitlines()[-1]}")
        seen = mac.get("/api/system/update/status")
        assert mac.current() == first and seen["last_receipt"]["rolled_back"] and want in seen["last_receipt"]["reason"], seen
        assert mac.content() == before, f"退回后数据不一样：{[k for k, v in mac.content().items() if before.get(k) != v]}"
        assert "e2e_new_version" in str(sqlite3.connect(mac.base / "data.before-restore/engine.db").execute("SELECT name FROM sqlite_master").fetchall()), "坏版本没改到数据库，这次测试不说明问题"
        assert mac.call("/api/setup/progress", {"step": "finish"}, "PUT")["ok"]
        mac.no_tools_used()
    finally:
        mac.stop()
    return notes


BREAK_DB = MIGRATE + '''
_real_open = EngineStore.open.__func__
def _open(cls, path, **kw):
    store = _real_open(cls, path, **kw)
    _e2e_break(path)
    THEN
    return store
EngineStore.open = classmethod(_open)
'''


def bad_crash(dist: Path, work: Path, port: int) -> list[str]:
    """新版本改了数据库以后崩掉。"""
    return _rollback(dist, work, port, "crash", "3.0.0", {"state_machine.py": BREAK_DB.replace("THEN", "raise SystemExit(3)")}, "自己退出")


def bad_hang(dist: Path, work: Path, port: int) -> list[str]:
    """新版本改了数据库以后卡住，网页一直打不开。"""
    return _rollback(dist, work, port, "hang", "3.0.1", {"state_machine.py": BREAK_DB.replace("THEN", "import time; time.sleep(9999)")}, "没有准备好")


def bad_power(dist: Path, work: Path, port: int) -> list[str]:
    """试运行到一半断电，重新开机。"""
    return _rollback(dist, work, port, "power", "3.0.2", {"state_machine.py": BREAK_DB.replace("THEN", "import time; time.sleep(9999)")}, "中途被打断", power_cut=True)


def bad_import(dist: Path, work: Path, port: int) -> list[str]:
    """新版本连导入都做不到：不切换，旧版本一直没停。"""
    mac = Mac(work, "bad_import", port)
    server = None
    try:
        web = free_port(port + 20)
        code, text = mac.run(unzip(dist, mac) / "安装合天.command", HETIAN_SOURCE=f"http://127.0.0.1:{web}/")
        assert code == 0, text
        mac.fill()
        before, boot = mac.content(), mac.get("/healthz")["boot_id"]
        server, _ = serve(variant(dist, work / "bad_import_pkg", "3.0.3", {"runtime.py": "raise RuntimeError('坏')"}), web)
        res = mac.call("/api/system/update/apply")
        assert not res["ok"] and "打不开" in res["error"], res
        assert mac.get("/healthz")["boot_id"] == boot and mac.content() == before
        assert len(list((mac.base / "program/versions").iterdir())) == 1
        mac.no_tools_used()
        return [res["error"]]
    finally:
        if server:
            server.shutdown()
        mac.stop()


def backup(dist: Path, work: Path, port: int) -> list[str]:
    """备份 → 删掉数据 → 恢复；换一台电脑恢复；坏的备份不影响现有数据。"""
    mac, other = Mac(work, "backup", port), Mac(work, "backup_other", port + 5)
    try:
        folder = unzip(dist, mac)
        code, text = mac.run(folder / "安装合天.command")
        assert code == 0, text
        mac.fill()
        second = mac.base / "data" / "accounts" / "live"
        second.mkdir(parents=True)
        (second / ".shares_user_dir").write_text("")
        shutil.copy(mac.base / "data/user/engine.yaml", second / "note.yaml")
        db = sqlite3.connect(second / "engine.db"); db.execute("CREATE TABLE t (x)"); db.execute("INSERT INTO t VALUES ('虚构')"); db.commit(); db.close()
        (mac.base / "data" / "my_api_key.txt").write_text("不该进备份")
        before = mac.content()
        made = mac.call("/api/backups")
        assert made["ok"], made
        saved = mac.root / "copy.zip"
        saved.write_bytes((mac.base / "backups" / made["created"]).read_bytes())
        names = subprocess.run(["unzip", "-l", str(saved)], capture_output=True, text=True).stdout
        assert "accounts/live/engine.db" in names and not re.search(r"key|token|\.lock|logs/|market_cache", names), names
        mac.stop()
        shutil.rmtree(mac.base / "data")
        code, text = mac.run(folder / "安装合天.command")
        assert code == 0 and mac.content() != before, text
        boot = mac.get("/healthz")["boot_id"]
        res = mac.call("/api/backups/restore", {"name": made["created"]})
        assert res["ok"], res
        seen = mac.settle(boot)
        assert seen["last_receipt"]["kind"] == "restore" and not seen["last_receipt"]["rolled_back"], seen
        assert mac.content() == before, "恢复后内容不一致"
        assert sqlite3.connect(second / "engine.db").execute("SELECT x FROM t").fetchall() == [("虚构",)]
        # 另一台电脑：上传同一个文件再恢复。
        code, text = other.run(unzip(dist, other) / "安装合天.command")
        assert code == 0, text
        csrf = re.search(r'name="ibkr-csrf" content="([^"]+)"', other.get("/")["html"]).group(1)
        url = f"http://127.0.0.1:{port + 5}"

        def send(path: Path) -> dict:
            out = subprocess.run(["curl", "-s", "-F", f"file=@{path}", "-H", f"X-CSRF-Token: {csrf}", "-H", f"Origin: {url}", f"{url}/api/backups/import"], capture_output=True, text=True).stdout
            return json.loads(out)

        broken = mac.root / "broken.zip"
        raw = bytearray(saved.read_bytes()); raw[len(raw) // 2] ^= 255; broken.write_bytes(raw)
        assert not send(broken)["ok"]
        assert not send(next(dist.glob("*.zip")))["ok"]
        got = send(saved)
        assert got["ok"], got
        boot = other.get("/healthz")["boot_id"]
        assert other.call("/api/backups/restore", {"name": got["created"]})["ok"]
        other.settle(boot)
        assert other.content() == before, "换电脑后内容不一致"
        mac.no_tools_used(); other.no_tools_used()
        return [f"备份文件 {saved.stat().st_size / 1024:.0f} KB"]
    finally:
        mac.stop()
        other.stop()


def transfer(dist: Path, work: Path, port: int) -> list[str]:
    """导出到桌面，另一台电脑装好后带密码导入；密码不对时什么都不变。"""
    mac, other = Mac(work, "transfer", port), Mac(work, "transfer_other", port + 5)
    try:
        (mac.home / "Desktop").mkdir()
        code, text = mac.run(unzip(dist, mac) / "安装合天.command")
        assert code == 0, text
        mac.fill()
        made = mac.call("/api/transfer/export", {"password": "fake-pass-123"})
        assert made["ok"] and made["folder"] == "桌面", made
        saved = mac.home / "Desktop" / made["name"]
        want = {k: v for k, v in mac.content().items() if k.startswith("db/")}
        code, text = other.run(unzip(dist, other) / "安装合天.command")
        assert code == 0, text
        csrf = re.search(r'name="ibkr-csrf" content="([^"]+)"', other.get("/")["html"]).group(1)
        url = f"http://127.0.0.1:{port + 5}"

        def send(password: str) -> dict:
            out = subprocess.run(["curl", "-s", "-F", f"file=@{saved}", "-F", f"password={password}", "-H", f"X-CSRF-Token: {csrf}", "-H", f"Origin: {url}", f"{url}/api/transfer/import"], capture_output=True, text=True).stdout
            return json.loads(out)

        boot, before = other.get("/healthz")["boot_id"], other.content()
        assert not send("wrong-pass-123")["ok"]
        assert other.get("/healthz")["boot_id"] == boot and other.content() == before
        got = send("fake-pass-123")
        assert got["ok"], got
        seen = other.settle(got["old_boot_id"])
        assert seen["last_receipt"]["kind"] == "restore" and not seen["last_receipt"]["rolled_back"], seen
        have = other.content()
        assert {k: have.get(k) for k in want} == want, "导入后账本不一致"
        setup = other.get("/api/setup")
        assert (setup["pending"], setup["step"]) == (True, "gateway"), setup
        mac.no_tools_used(); other.no_tools_used()
        return [f"导出文件 {saved.stat().st_size / 1024:.0f} KB"]
    finally:
        mac.stop()
        other.stop()


SCENARIOS = [fresh, busy_port, network, interrupted, upgrade, bad_crash, bad_hang, bad_power, bad_import, backup, transfer]


def main() -> int:
    dist, work = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
    chosen = [s for s in SCENARIOS if len(sys.argv) < 4 or s.__name__ in sys.argv[3:]]
    work.mkdir(parents=True, exist_ok=True)

    def one(item: tuple[int, object]) -> bool:
        i, scenario = item
        began = time.monotonic()
        try:
            notes = scenario(dist, work, FIRST_PORT + SCENARIOS.index(scenario) * 40)
            print(f"通过  {scenario.__name__}（{time.monotonic() - began:.0f}s） {scenario.__doc__.splitlines()[0]}\n" + "".join(f"        {n}\n" for n in notes), end="", flush=True)
            return True
        except Exception:
            print(f"失败  {scenario.__name__}\n{traceback.format_exc()[-1800:]}", flush=True)
            return False

    with ThreadPoolExecutor(4) as pool:
        ok = all(list(pool.map(one, enumerate(chosen))))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
