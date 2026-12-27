/* 「设置 → 提建议 / 报问题」：把写好的内容带到 GitHub 的新建 Issue 页，由本人登录后提交。
   面板里不放 GitHub 令牌，也不替人提交。 */
(function (root) {
  "use strict";

  var NEW_ISSUE = "https://github.com/Albertsun6/ibkrAI/issues/new";
  /* IBKR 账户号的样子：U 或 DU、F 或 DF 开头，后面 6 到 9 位数字。 */
  var ACCOUNT = /(^|[^A-Za-z0-9])(D?U|D?F)\d{6,9}(?![A-Za-z0-9])/i;

  /* 返回 {url} 或 {error}。 */
  function build(form) {
    var title = String(form.title || "").trim(), text = String(form.text || "").trim();
    if (!title) return { error: "先写一句标题。" };
    if (ACCOUNT.test(title + "\n" + text)) return { error: "里面有像账户号的内容。提交后所有人都能看到，请先删掉。" };
    var body = (text || "（没有补充说明）") + "\n\n---\n合天 " + form.version + "\n" + form.agent;
    return { url: NEW_ISSUE + "?title=" + encodeURIComponent("[" + form.kind + "] " + title) + "&body=" + encodeURIComponent(body) };
  }

  root.Feedback = { build: build };
  if (typeof document === "undefined" || !document.getElementById("feedback-box")) return;
  var $ = function (id) { return document.getElementById(id); };
  $("fb-go").addEventListener("click", function () {
    var made = build({
      kind: document.querySelector('[name="fb-kind"]:checked').value, title: $("fb-title").value, text: $("fb-text").value,
      version: $("status-version-pill").textContent.trim(), agent: root.navigator.userAgent
    });
    $("fb-msg").textContent = made.error || "已经打开 GitHub。到那个页面点提交才算提好；没有弹出来的话，看看浏览器是不是拦了弹窗。";
    if (made.url) root.open(made.url, "_blank", "noopener,noreferrer");
  });
  document.querySelectorAll('[data-focus-box="feedback-box"]').forEach(function (link) {
    link.addEventListener("click", function () {
      setTimeout(function () { $("feedback-box").scrollIntoView({ block: "start" }); $("fb-title").focus({ preventScroll: true }); }, 80);
    });
  });
})(typeof window === "undefined" ? globalThis : window);
