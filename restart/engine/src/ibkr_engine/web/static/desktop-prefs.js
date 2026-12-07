/* 桌面安装的账户偏好。页面先读取该代资料的快照，再按变动的键依次写回。 */
(function () {
  "use strict";
  var el = document.getElementById("desktop-prefs-state");
  if (!el) return;
  var prefs = JSON.parse(el.textContent);
  var allowed = new Set(prefs.keys);
  var pending = {};
  var sending = false;

  function warn(message) {
    if (window.DeskCore) window.DeskCore.toast(message, "warn");
  }
  function flush() {
    if (sending || !prefs.scope || !Object.keys(pending).length) return;
    var changes = pending;
    pending = {};
    sending = true;
    var body = JSON.stringify({scope: prefs.scope, values: changes});
    fetch("/desktop/preferences", {
      method: "POST", credentials: "same-origin", keepalive: new Blob([body]).size < 60000,
      headers: {"Content-Type": "application/json", "X-Hetian-Settings": "1"}, body: body
    }).then(function (response) {
      if (!response.ok) {
        if (response.status === 409 || response.status === 403) {
          prefs.scope = "";
          pending = {};
          warn("当前页面已过期，请重新打开交易台后保存偏好。");
          return;
        }
        throw Error();
      }
      sending = false;
      flush();
    }).catch(function () {
      sending = false;
      pending = Object.assign({}, changes, pending);
      warn("桌面偏好尚未保存。请检查连接后重试。");
    });
  }
  window.DesktopDeskPrefs = {
    has: function (key) { return allowed.has(key); },
    get: function (key, fallback) {
      return Object.prototype.hasOwnProperty.call(prefs.values, key) ? prefs.values[key] : fallback;
    },
    addWatch: function (symbol) {
      if (prefs.scope) fetch("/desktop/preferences/watchlist", {
        method: "POST", credentials: "same-origin",
        headers: {"Content-Type": "application/json", "X-Hetian-Settings": "1"},
        body: JSON.stringify({scope: prefs.scope, symbol: symbol})
      }).catch(function () {});
    },
    set: function (key, value) {
      if (!allowed.has(key)) return;
      prefs.values[key] = value;
      if (!prefs.scope) return;
      pending[key] = value;
      flush();
    }
  };
  window.addEventListener("online", flush);
  window.addEventListener("beforeunload", function (event) {
    if (Object.keys(pending).length) {
      flush();
      event.preventDefault();
      event.returnValue = true;
    }
  });
  if (prefs.error) window.addEventListener("DOMContentLoaded", function () { warn(prefs.error); });
})();
