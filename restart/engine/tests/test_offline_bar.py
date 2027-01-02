"""断线红条：盘中断线要当场出现在页面上，不用刷新；恢复就消失。真跑 panel-render.js。"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

WEB = Path(__file__).resolve().parents[1] / "src" / "ibkr_engine" / "web"

RUNNER = r"""
const bar = { hidden: true, textContent: "" };
const stream = { hidden: true, textContent: "", classList: { toggle() {}, remove() {} } };
let timers = [];
global.document = {
  body: { classList: { contains: (c) => c === "desk-body" }, getAttribute: () => "", setAttribute() {} },
  documentElement: { getAttribute: () => "" },
  getElementById: (id) => ({ "offline-bar": bar, "stream-status": stream }[id] || null),
  querySelector: () => null, querySelectorAll: () => [], addEventListener() {},
};
global.window = global;
global.setTimeout = (fn, ms) => { const t = { fn, ms }; timers.push(t); return t; };
global.clearTimeout = (t) => { timers = timers.filter((x) => x !== t); };
require(process.argv[1]);
const R = global.PanelRender;
const seen = () => (bar.hidden ? "" : bar.textContent);
const wait = () => { const t = timers; timers = []; t.forEach((x) => x.fn()); return seen(); };
const snap = (connected, state, closed) => { R.apply({ status: { connected, connectivity_state: state }, session: { closed: !!closed } }); return seen(); };
const out = {};
out.ok = snap(true, "ok");
out.gateway = snap(false, "disconnected");
out.back = snap(true, "ok");
out.feedAtOnce = snap(true, "degraded");
out.feedDelay = timers.map((t) => t.ms);
out.feedLater = wait();
out.feedBack = snap(true, "ok");
snap(true, "degraded"); snap(true, "ok");
out.blip = wait();
snap(true, "degraded", true);
out.closed = wait();
R.setStreamStatus({ state: "offline" });
out.page = wait();
R.setStreamStatus({ state: "reconnecting" });
out.pageRetry = seen();
R.setStreamStatus({ state: "live" });
out.pageBack = seen();
console.log(JSON.stringify(out));
"""


@pytest.mark.skipif(shutil.which("node") is None, reason="需要 node")
def test_offline_bar_follows_every_push_without_a_reload():
    res = subprocess.run(["node", "-e", RUNNER, str(WEB / "static" / "panel-render.js")], capture_output=True, text=True, timeout=30)
    assert res.returncode == 0, res.stderr
    assert json.loads(res.stdout.strip().splitlines()[-1]) == {
        "ok": "", "gateway": "网关断线，价格不准", "back": "",
        "feedAtOnce": "", "feedDelay": [5000], "feedLater": "行情中断，价格不准", "feedBack": "",
        "blip": "", "closed": "",
        "page": "合天断线，价格不准", "pageRetry": "合天断线，价格不准", "pageBack": "",
    }


def test_offline_bar_is_on_the_page_before_any_push():
    html = (WEB / "templates" / "dashboard.html").read_text(encoding="utf-8")
    assert 'id="offline-bar" role="alert"{% if status.connected %} hidden{% endif %}' in html
    assert "disconnect-banner" not in html


BANNERS_RUNNER = r"""
const banners = { innerHTML: '<div class="warnbar">IBKR / Gateway 维护窗内：暂停心跳掉线判定，不刷断开告警。</div>' };
const bar = { hidden: true, textContent: "" };
global.document = {
  body: { classList: { contains: (c) => c === "desk-body" }, getAttribute: () => "desk", setAttribute() {} },
  documentElement: { getAttribute: () => "" },
  getElementById: (id) => ({ "status-banners": banners, "offline-bar": bar }[id] || null),
  querySelector: () => null, querySelectorAll: () => [], addEventListener() {},
};
global.window = global;
require(process.argv[1]);
const R = global.PanelRender;
const out = {};
R.apply({ status: { connected: true, in_maintenance: false, needs_owner_2fa: false, account_ready: true } });
out.cleared = banners.innerHTML;
R.apply({ status: { connected: true, in_maintenance: true, needs_owner_2fa: false, account_ready: true } });
out.maint = banners.innerHTML;
R.apply({ status: { connected: true, in_maintenance: true, needs_owner_2fa: true, account_ready: true } });
out.twofa = banners.innerHTML;
R.apply({ status: { connected: true, in_maintenance: false, needs_owner_2fa: false, account_ready: false } });
out.acct = banners.innerHTML;
R.apply({ status: { connected: true, in_maintenance: false, needs_owner_2fa: false, account_ready: true } });
out.done = banners.innerHTML;
console.log(JSON.stringify(out));
"""


@pytest.mark.skipif(shutil.which("node") is None, reason="需要 node")
def test_status_banners_follow_every_push_on_desk_shell():
    res = subprocess.run(["node", "-e", BANNERS_RUNNER, str(WEB / "static" / "panel-render.js")], capture_output=True, text=True, timeout=30)
    assert res.returncode == 0, res.stderr
    data = json.loads(res.stdout.strip().splitlines()[-1])
    assert data["cleared"] == ""
    assert "维护窗内" in data["maint"]
    assert "2FA" in data["twofa"] and "维护窗内" not in data["twofa"]
    assert "AccountReady=false" in data["acct"]
    assert data["done"] == ""
