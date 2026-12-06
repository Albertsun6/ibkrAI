# Cloudflare Tunnel（附录，备选）

首选是 `deploy/tailscale/funnel.md`。只有不用 Funnel 时才走这里。

1. 安装 `cloudflared`（按 Cloudflare 当前文档）。
2. `cloudflared tunnel login`（峰哥本人用自己的账号）。
3. `cloudflared tunnel create ibkr-engine`
4. 把隧道 ID 和本机 credentials 路径填进 `config.yml`。
5. 在 Cloudflare DNS 里给一个主机名指到这条隧道。
6. 运行：`cloudflared tunnel --config deploy/cloudflare/config.yml run`

面板仍然只绑 `127.0.0.1:8787`。面板没有登录页，也不校验 token。
不要把这条隧道开到公网当入口。不要开路由器端口。凭证文件不要进 Git。
