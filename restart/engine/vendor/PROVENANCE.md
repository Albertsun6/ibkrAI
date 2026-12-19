# 引擎用的 ibapi 从哪来

PyPI 上名字叫 `ibapi` 的官方包（作者 IBG LLC，主页 `https://interactivebrokers.github.io/tws-api`）只有 `9.81.1` 和 `9.81.1.post1`。没有官方 10.x。`ibapi-latest` / `ibapi-stable` 是第三方转发包，仓库地址还写着 `github.com/yourusername/ibapi`，这里不用。

本目录 `ibapi-10.54.01/` 是 Interactive Brokers 官网安装包里的 Python 客户端，原样拷进来，没有改源码。

- 页面：https://download2.interactivebrokers.com/installers/tws-api/index.html
- 文件：TWS API Latest for macOS（`tws-api-1054.01.dmg`）
- 发布：API 1054，2026-12-17
- 安装包 SHA256：`aa31287e08b06af729e5e07e0ecf551841c6f0fd9729ca93320e682ab37d33cd`
- 包内 `API_VersionNum.txt`：`API_Version=1054.01`
- `ibapi/__init__.py` 的 `get_version_string()`：`1054.1`
- `server_versions.py`：`MIN_CLIENT_VER = 100`，`MAX_CLIENT_VER = 228`（`UNIFIED_VERSION_EARLY_SESSION = 228`），`MIN_SERVER_VER_FRACTIONAL_SIZE_SUPPORT = 163`
- 官方 `setup.py` 的依赖：`protobuf==7.36.2`
- 许可证：GPL-3.0-or-later，全文在 `ibapi-10.54.01/LICENSE`

升级到 1054.01（`ADR-0032`），是为了原生支持 2026-12-17 上线的美股 24/7 周末交易协议字段 `Order.includeEarly`（Protobuf field `146`）、`Order.conditionsIncludeEarly`（field `147`）以及 `OrderState.ticketOwnerSession`。

握手时客户端报的版本范围是 `v100..228`。当对端 Gateway 版本 `< 228` 时，`trading/submit.py` 会自动回落到 `includeOvernight`；`>= 228` 时原生下发 `includeEarly`。

安装（在 `restart/engine` 目录、要用的那个虚拟环境里）：

```bash
python -m pip install --upgrade "./vendor/ibapi-10.54.01"
python -c "import ibapi; from ibapi.server_versions import MAX_CLIENT_VER; print(ibapi.__version__, MAX_CLIENT_VER)"
```

打印应为 `1054.1 228`。`pip install -e ".[dev]"` 不会从 PyPI 再拉 `ibapi`，避免装回 9.81.1.post1。
