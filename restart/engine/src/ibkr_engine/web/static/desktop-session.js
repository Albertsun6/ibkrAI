/* 每个标签页只修改它打开时的账户资料。源码部署不加载此文件。 */
(function () {
  "use strict";
  var stamp = document.querySelector('meta[name="hetian-view"]').content;
  var fetchOriginal = window.fetch.bind(window);
  window.fetch = function (input, init) {
    var req = input instanceof Request ? input : null;
    var method = String((init && init.method) || (req && req.method) || "GET").toUpperCase();
    var url = new URL(req ? req.url : input, document.baseURI);
    if (url.origin === location.origin && method !== "GET" && method !== "HEAD") {
      init = Object.assign({}, init);
      var headers = new Headers(init.headers || (req && req.headers) || undefined);
      headers.set("X-Hetian-View", stamp);
      init.headers = headers;
    }
    return fetchOriginal(input, init);
  };
  document.addEventListener("submit", function (event) {
    var form = event.target;
    if (!(form instanceof HTMLFormElement) || form.method.toLowerCase() !== "post") return;
    var url = new URL(form.action, document.baseURI);
    if (url.origin !== location.origin) return;
    url.searchParams.set("hetian_view", stamp);
    form.action = url.href;
  }, true);
}());
