---
status: Accepted
date: 2026-10-05
decision-makers:
  - 峰哥
supersedes:
  - docs/架构决策_2026-09-11.md#决策-a
superseded-by: []
tags:
  - runtime
  - ib-gateway
  - deployment
  - isolation
---

# ADR-0001：本地常驻引擎 `restart/engine` 与本机 IB Gateway 运行架构

> **一句结论**：退役「仅靠云端官方 IBKR MCP connector、不建服务、不跑 IB Gateway」的初期方案，改用本机常驻引擎 `restart/engine`（`ibkr_engine`）直连本机 IB Gateway（实盘 `4001`），并以严格的双环境隔离（`8787` 实盘只读监控台 vs `8788` 模拟试单台）运行。

---

## 1. 背景与问题陈述（Context & Problem Statement）

2026-09-11 初版架构（见 [架构决策_2026-09-11.md](../架构决策_2026-09-11.md) 决策 A）曾尝试零部署模式：完全不跑本机服务与 IB Gateway，仅依赖 Claude 官方 IBKR MCP connector 与定时 routine 完成看盘和起草。

在实际演进中，纯云端 connector 暴露出结构性瓶颈：
1. **高频看盘与实时数据缺失**：云端 routine 最小间隔 1 小时且有每日配额上限，无法支撑盘中连续看盘、期权链 T 型报价、逐笔成交方向推断及日内高低点期权测算。
2. **权限控制不可靠**：经 11 个并行 agent 跨模型红队裁决（见 [门禁裁决_workflow_2026-09-11.md](../门禁裁决_workflow_2026-09-11.md)），云端 connector 的审批流与权限配置存在漂移和工具全放行风险，无法作为结构性只读门。
3. **跨模块状态沉淀需求**：交易账本（FIFO/手动改配、双人分账）、挂单 4 源时域追溯、SEC 结构化档案及操作报告均需要本地确定性持久化状态机（SQLite WAL）。

---

## 2. 决策驱动因素与硬约束（Decision Drivers）

- **单人自用、低运维复杂度**：优先依托已有 Mac（现役 MacBook，后续目标办公 Mac mini）本机运行，不引入额外云主机租金与远端凭据托管风险。
- **确定性行情与风控口径**：直连官方 `ibapi 10.50.02` 与本地 SQLite WAL，保证盘口、逐笔、保证金安全垫、期权 Greeks 的数据一致性与毫秒级响应。
- **实盘与模拟盘绝对隔离**：实盘默认只读看盘，模拟试单绝不能误写实盘数据库或触发实盘外联推送。
- **可远程安全访问**：在不把 FastAPI 面板直接暴露公网的前提下，支持手机/外部浏览器安全访问。

---

## 3. 备选方案对比（Considered Options）

| 方案 | 核心思路 | 优点 | 缺点与风险 | 结论 |
|---|---|---|---|---|
| **方案 A：本机 `restart/engine` + 本机 IB Gateway（入选）** | 本机 `launchd` 常驻 `ibkr_engine` + IBC 拉起 IB Gateway，`127.0.0.1:8787` 面板经 `tailscale serve` 访问 | 全天候低延迟行情与盘中流式推送；本地 SQLite 完整状态与双人账本；物理与软件双重隔离开关可控 | 需本机常驻并配合 IB Gateway 每周 2FA；需维护双环境隔离规范 | **采纳** |
| **方案 B：延续纯云端 IBKR MCP connector** | 不建本机服务，只靠 Claude/Cowork routine 与官方 connector | 零本机进程维护 | 无分钟级实时行情/期权链/逐笔；权限模型不可控（红队裁决否决）；无本地账本 | 退役（2026-10-05） |
| **方案 C：云主机（VPS）托管 TWS/Gateway** | 把 IB Gateway 与引擎部署在公有云 VM | 不受个人电脑开关机影响 | 凭据与 2FA 需托管上云，攻击面大，且违背单人本机优先成本原则 | 暂不采用 |

---

## 4. 最终决策与理由（Decision Outcome）

自 2026-10-05 起正式确立本机运行拓扑（详见 [现行架构.md](../现行架构.md) 与 [合天操作手册.md](../合天操作手册.md)）：
1. **核心服务**：运行仓库 `restart/engine`（包名 `ibkr_engine`，FastAPI + `ibapi 10.50.02` + SQLite WAL + SSE），现役 MacBook 由 `launchd` 守护进程 `com.fengge.ibkr-engine` 常驻托管；旧 `restart/macbook-kit/` 归档退役。
2. **本机网关与绑定限制**：连接由 IBC 拉起的本机 IB Gateway；`account.mode`（`config/engine.yaml`）与环境变量 `IBKR_ENGINE_ACCOUNT_MODE` 两者**必须同时为 `live`** 才连接实盘 `127.0.0.1:4001`（TWS `7496`），缺任一即安全回落至模拟端口 `4002`（TWS `7497`）；`client_id` 与 `master_client_id` 固定为 `71`（禁止设为 `0`）。
3. **面板与远端鉴权**：Web 面板仅监听回环 `127.0.0.1:8787`，外部经 `tailscale serve` 代理访问并校验 `Tailscale-User-Login`；外部助理读取账户信息统一走 `/assistant/v1`（Bearer 或 HMAC）。
4. **双环境硬隔离（8787 vs 8788）**：
   - `8787` 为实盘只读监控台（主库 `restart/engine/data/engine.db`、`IBKR_ENGINE_TRADING_ENABLED=false` + Gateway 勾选 `Read-Only API`）；
   - `8788` 为隔离模拟试单台，必须使用独立数据目录 `$HOME/.ibkr-engine-paper/`、`client_id=72`、`IBKR_ENGINE_LOAD_DOTENV=0` 并显式禁用 GrokBot Webhook 与 Flex 拉取。

---

## 5. 影响、后果与风险缓解（Consequences）

- **正向收益**：解除了云端 MCP 频次与权限枷锁，落地了高密度看盘看板、期权链 T 型台、Range Pricer 高低点选优、三栏账本以及右侧 AI 副驾。
- **引入的代价与风险**：本地单机故障或未开机时服务中断；实盘误配环境变量或连接参数可能触及实盘端口。
- **风险缓解**：
  - 实盘连接需 yaml 与 env **双 `live` 门禁**才进 `4001`，默认回落 `paper`；
  - 默认 `IBKR_ENGINE_TRADING_ENABLED` 关闭且 Gateway 启用 Read-Only API，配合 `ADR-0002` 三重报单锁保证默认零报单；
  - 提供独立 8788 启动脚本模板防止测试污染实盘库或误发推送。

---

## 6. 可证伪的验证门禁（Verification & Gates）

- [ ] 面板健康探针 `GET http://127.0.0.1:8787/healthz` 返回正常，且进程仅绑定回环地址 `127.0.0.1`。
- [ ] `account.mode` 与 `IBKR_ENGINE_ACCOUNT_MODE` 任一不为 `live` 时，连接逻辑自动回落至模拟盘端口（非 `4001`）。
- [ ] 8788 模拟试单启动时不读取实盘 `.env` 与 `restart/engine/data/engine.db`。

---

## 7. 重开条件（Reopen Triggers）

1. 当需要脱离本地 Mac 实现 7×24 全托管云端运行、且已解决 IBKR 无人值守 2FA 与云端凭据硬件级安全隔离时；
2. 当 IBKR 推出具备稳定权限隔离、高频行情流与低延迟发单能力的官方现代 Web API（含 OAuth2）且不再依赖本地 Gateway 时。

---

## 8. 关联文档与代码指针

- 现行运行事实：[现行架构.md](../现行架构.md)
- 已退役初版记录：[架构决策_2026-09-11.md](../架构决策_2026-09-11.md)
- 双环境隔离 SOP：[合天操作手册.md](../合天操作手册.md#22-双环境硬隔离规范8787-实盘只读-vs-8788-模拟试单台)
- 核心实现：`../../restart/engine/src/ibkr_engine/runtime.py`、`../../restart/engine/src/ibkr_engine/ib/ibapi_session.py`
