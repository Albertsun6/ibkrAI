---
trigger: always_on
---

> 入口是仓库根目录 `AGENTS.md`，冲突时以它为准。

# 代码快速定位与省 Token 规范（L0 路由）

1. **主干链路先读活地图，散点定位再查索引（禁全仓盲扫）**：
   - 梳理跨模块业务流程、入口到安全边界的主干调用链时，**L0 首读 `docs/FLOW_MAP.md`** 直接获取 `路径::符号` 与路由坐标；查看现行运行拓扑与开关事实读 `docs/现行架构.md`。
   - 定位散点路由、SQLite 表、类/函数或单文件模块时，执行 `python3 scripts/code_index.py locate "<路由/表名/符号/关键词>"`；仅在需要全仓模块清单或全局红线时按需查阅 `.agents/CODE_MAP.md`。
2. **大文件只读行号切片**：任何 `> 500` 行的 `.py` / `.js` 文件，先执行：
   `python3 scripts/code_index.py outline <相对路径>`
   拿到精确行号后用 `read_file(StartLine, EndLine)` 局部读取，禁止整文件吞入。
3. **最小影响面快测**：修改模块后先运行 `python3 scripts/code_index.py impact <相对路径>` 获取上游调用方与最小 `pytest` 子集快速验证，收尾前再跑全量门禁。
4. **索引与链路图零漂移**：凡增删或重命名源码 `.py`/`.js`、HTTP/WS 路由、关键分发符号、SQLite 表或新建编号 ADR，提交前必跑：
   `python3 scripts/code_index.py sync --write && python3 scripts/code_index.py check-flows`
   （新建架构 ADR 时须同步更新 `docs/FLOW_MAP.md` 与 `docs/现行架构.md` 头部的 `ADR 水位上限`）。
5. **受保护边界**：`CLAUDE.md` 铁律原文不得改，严禁提交 `.mcp.json`，报单口只有两处：引擎的 `restart/engine/src/ibkr_engine/trading/submit.py`，和自动交易下单程序的 `restart/papertrader/src/papertrader/`（发单只经 `guard.py`，ADR-0041、ADR-0042）。
