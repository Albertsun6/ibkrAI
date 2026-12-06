# Tailscale Funnel（不要和 panel_auth=tailscale 一起用）

推荐入口是 [`README.md`](README.md) 里的 **tailscale serve**（内网免登录）。

Funnel 把面板公开到整个互联网，**不会**加 `Tailscale-User-Login`。
当前部署是 `panel_auth=tailscale`：Funnel 过来的请求会被 403。
也不要把 Funnel 和 Serve 同时开着。

面板没有登录页，也不再校验 `IBKR_ENGINE_PANEL_TOKEN`。
把 `panel_auth` 改成 `token` 只会变成「打开即进」，不会给 Funnel 加上门锁。
不要开 Funnel。
