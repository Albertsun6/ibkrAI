# Tailscale Serve（推荐：内网 HTTPS）

Mac mini 已经在 Tailscale 网上。面板只绑 `127.0.0.1:8787`。
**不要**开路由器端口，**不要**和 `panel_auth=tailscale` 一起开 Funnel。

部署配置：`web.panel_auth: tailscale`（或 `IBKR_ENGINE_PANEL_AUTH=tailscale`）。
`tailscale serve` 会给 Tailscale 网内用户加上 `Tailscale-User-Login` 头。
面板认这个头 + 来自 127.0.0.1。没有登录页，也不校验面板 token。

Funnel **不会**加身份头。开着 Funnel 时，从公网进来的请求会 403。
`panel_auth=tailscale` 时若合天能跑到 `tailscale funnel status` 且看起来 Funnel 开着，启动会打大字警告。

炒股小助的 `/assistant/v1/*` 仍用 Bearer / HMAC，和面板免登录无关。

## 1. 确认 Tailscale 已登录

```bash
tailscale status
```

## 2. 关掉 Funnel（若以前开过）

```bash
tailscale funnel reset
tailscale funnel status
```

## 3. 打开 Serve（后台）

合天已经在听 8787 时：

```bash
tailscale serve --bg 8787
tailscale serve status
```

浏览器在 Tailscale 网内打开：

`https://alberts-mac-mini.tailcf3ccf.ts.net/`

应直接进面板，顶栏有小灰标 **真实**（live，下单开关关着；打开后是 **真实·可下单**）和 **Tailscale 内网免登录**，没有登录页。

## 4. 关掉 Serve

```bash
tailscale serve reset
```

## 5. 允许名单（可选）

只让某些 Tailscale 登录进面板时，在 `.env` 里写：

```bash
IBKR_ENGINE_TAILSCALE_ALLOWED_LOGINS=you@github
```

空着 = 网内任意已登录用户。这个环境变量会覆盖 yaml 里的 `web.tailscale_allowed_logins`。

合天已关掉 uvicorn 的 `proxy_headers`。`tailscale serve` 带来的 `X-Forwarded-For` 不会再把对端改成访客 IP。
若 `.env` 里还有临时绕过用的 `FORWARDED_ALLOW_IPS=192.0.2.1`，这个修复落地后可以删掉。
