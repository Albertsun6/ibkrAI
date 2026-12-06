# 引擎用的 ibapi 从哪来

PyPI 上名字叫 `ibapi` 的官方包（作者 IBG LLC，主页 `https://interactivebrokers.github.io/tws-api`）只有 `9.81.1` 和 `9.81.1.post1`。没有官方 10.x。`ibapi-latest` / `ibapi-stable` 是第三方转发包，仓库地址还写着 `github.com/yourusername/ibapi`，这里不用。

本目录 `ibapi-10.50.02/` 是 Interactive Brokers 官网压缩包里的 Python 客户端，原样拷进来，没有改源码。

- 页面：https://interactivebrokers.github.io/
- 文件：TWS API Stable for Mac / Linux
- 地址：https://interactivebrokers.github.io/downloads/twsapi_macunix.1050.02.zip
- 发布：API 1050，2026-09-09
- 压缩包 SHA256：`673129e5cba58c4d77bc40647265f84ea42f605eccf88fa4c1221d62d12454f3`
- 包内 `IBJts/API_VersionNum.txt`：`API_Version=10.50.02`
- `ibapi/__init__.py` 的 `get_version_string()`：`10.50.2`
- `server_versions.py`：`MIN_CLIENT_VER = 100`，`MAX_CLIENT_VER = 226`，`MIN_SERVER_VER_FRACTIONAL_SIZE_SUPPORT = 163`
- 官方 `setup.py` 的依赖：`protobuf==5.29.5`
- 许可证：GPL-3.0-or-later，全文在 `ibapi-10.50.02/LICENSE`（压缩包里的 `IBJts/LICENSE`）

选稳定版 10.50.02，是因为它和这台机器上的 IB Gateway 10.50 同一代。官网同时提供的 Latest API 1051（2026-09-30）写的是建议 TWS / IB Gateway 1051 或更高；Gateway 不升级。

握手时客户端报的版本范围是 `v100..226`。226 大于 163，Gateway 才会按小数数量下发持仓、成交、盘口和历史成交量，不再发 2176，也不再把 3.5761 股截成整数。

安装（在 `restart/engine` 目录、要用的那个虚拟环境里）：

```bash
python -m pip install --upgrade "./vendor/ibapi-10.50.02"
python -c "import ibapi; from ibapi.server_versions import MAX_CLIENT_VER; print(ibapi.__version__, MAX_CLIENT_VER)"
```

打印应为 `10.50.2 226`。`pip install -e ".[dev]"` 不会从 PyPI 再拉 `ibapi`，避免装回 9.81.1.post1。
