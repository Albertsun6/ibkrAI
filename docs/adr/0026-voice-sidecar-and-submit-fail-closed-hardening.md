---
status: Accepted
date: 2026-12-14
decision-makers:
  - 峰哥
supersedes: []
superseded-by: []
tags:
  - security
  - fail-closed
  - voice-sidecar
  - trading-submit
  - route-retirement
---

# ADR-0026：本机语音侧车全端点 Fail-Closed 鉴权、报单/改撤全链路未知结果收敛与退役路由分批下线

> **一句结论**：在保持 `127.0.0.1` 本机单人运维零配置体验的前提下，对 `18081`/`18082` 语音侧车实施全端点 Fail-Closed 鉴权与原子密钥引导、对 `trading/submit.py` 全链路实施单锁权威快照校验与未知结果自动对账收敛，并分两批物理退役 26 条历史路由（首批下线 20 条零引用路由）。

---

## 1. 背景与问题陈述（Context & Problem Statement）

`v1.28.0` 全栈十维体检发现三类高优先级风险与技术债：
1. **本机语音侧车暴露面（Top 1）**：`18081`（`local_stt_server.py`）旧 `_check_auth()` 在未配置密钥时 Fail-Open 放行且仅覆盖部分端点，`/v1/audio/transcriptions` 在鉴权前即解析 multipart `UploadFile`；`18082`（`llama-server`）未强制启动期探针验证 `--api-key-file` / `--no-webui` / `--no-slots` / `--cors-origins`；`local_stt_server.py` 依赖的 7 个本机语音包未在 `requirements-local-stt.txt` 显式声明。
2. **交易报单与改撤链路隐性 Fail-Open 与未知结果风险（Top 2）**：
   - `submit.py:_manual_order_reject()` 捕获 `open_orders()` 异常后返回 `None`（Fail-Open）；`confirm_cancel` / `confirm_amend` 默认 `fail_closed_book=False`；`submit.py` 缺少 `import math` 导致部分成交改量路径存在潜伏 `NameError`。
   - `submit_confirmed_draft` / `_submit_bracket` / `_submit_oca_pair` 在 `_send_place` 遇到非守卫网络/传输异常时直接 `clear_oid` 并释放提交锁，存在同号重放风险。
   - `trading/manual_amend.py` 与 `ib/safe_client.py:open_bound_manual_order_client0` 存在 `live_tgt is None` 回退令牌旧值、`con_id=0` 宽匹配、生成器异常二次 `yield` 与未核验 `openOrder` 回显即判成功等隐患。
3. **临界棘轮文件与历史退役路由债务（Top 2a & Top 3）**：6 个核心文件距棘轮上限不足 15%；记账/收益弹窗尚未接入 `DeskCore` LIFO `Esc` 栈；26 条已被新协议替代的历史路由仍挂载在运行时。

---

## 2. 决策驱动因素与硬约束（Decision Drivers）

- **安全 / 资金红线**：
  - `placeOrder(`、`.transmit = True`、`reqGlobalCancel(` 物理唯一限制在 `restart/engine/src/ibkr_engine/trading/submit.py`；
  - `18081` 侧车所有端点（含 `/health`、`/v1/models`、`/v1/kws/*`、`/v1/audio/transcriptions`）及 `18082` 全部推理/元数据端点均禁止无密钥访问，且阻断浏览器跨源（`Origin`）访问；
  - `reqGlobalCancel`（全账户一键全撤）必须保持独立于 `open_orders_strict()`，确保在挂单快照卡死或断连抖动时仍可作为紧急止损通道，但 `readonly_status()` 探测异常必须 Fail-Closed。
- **单人运维与自动化兼容**：
  - 本机 launchd 常驻服务重启自动从 `0700` 目录 / `0600` 文件原子引导密钥（POSIX `ln` 竞争安全，禁止 symlink 与环境变量/文件冲突），不向 launchd plist 写入明文密钥。
- **架构与测试门禁兼容**：
  - 严格遵守 `runtime.py < 1780`、`submit.py < 1950`、顶层零循环导入与 `CLAUDE.md` / `.mcp.json` 零修改红线。

---

## 3. 备选方案对比（Considered Options）

| 方案 | 核心思路 | 优点 | 缺点与风险 | 结论 |
|---|---|---|---|---|
| **方案 A（入选）** | 3 枚可独立回滚原子提交：Commit 1 侧车全端点鉴权与独立 `requirements-local-stt.txt`；Commit 2 纯结构减负 + Esc 栈 + 首批 20 条零引用路由退役；Commit 3 纯语义 Fail-Closed 报单/改撤 + 3 态未知结果自动对账 + `clientId=0` 回显核验 | 变更语义与结构解耦、易审查易回滚；全链路无静默 Fail-Open；紧急通道 `reqGlobalCancel` 不被快照锁阻塞 | 离线 `MockGateway` 单测需同步注入 `ObservedOrder` 以匹配生产 Fail-Closed 默认值 | **采纳** |
| **方案 B（否决）** | 仅修补 `_manual_order_reject` 异常返回与 `18081` 局部路由装饰器 | 改动最小 | 遗留 `fail_closed_book=False` 默认值、multipart 预解析 DoS、传输异常 `clear_oid` 重放与 `clientId=0` 无回显误判风险 | 否决 |
| **方案 C（保留观察）** | 一次性物理移除全部 26 条退役路由（含 6 条旧 MPA 页面/模板路由） | 路由面最干净 | 影响历史书签与部分旧页面集成测试，回退半径偏大，延至 Batch 2 分批下线 | 暂不采用 |

---

## 4. 最终决策与理由（Decision Outcome）

### 4.1 语音侧车全端点 Fail-Closed 鉴权与 `18082` 实测边界
1. **统一密钥引导（`restart/engine/scripts/_local_ai_key.sh` + `ibkr_engine/local_stt.py`）**：
   - 目录 `0700`、密钥文件 `0600`、校验 UID 归属且严禁符号链接；并发引导使用临时文件 + POSIX `ln` 原子链接；环境变量与落盘文件并存且不一致时直接退出（Fail-Closed）。
   - `local_ai_stack.sh` 仅向 launchd plist 注入非敏感路径变量 `IBKR_LOCAL_AI_HOME` / `IBKR_LOCAL_AI_KEY_FILE`。
2. **`18081`（`local_stt_server.py`）**：关闭 `openapi_url=None`，注册 `@app.middleware("http")` 在 FastAPI 解析 multipart `UploadFile` 之前对全端点执行 `hmac.compare_digest` 鉴权并拒绝带 `Origin` 头的浏览器跨源请求；启动缺少有效密钥直接 `sys.exit(1)`。
3. **`18082`（`local_intent_llm.sh` + `local_llm_auth_proxy.py` + `llama-server`）**：
   - 启动前硬探测 `llama-server --help` 必须支持 `--api-key-file`、`--no-webui`、`--no-slots`、`--cors-origins`、`--no-cors-credentials`，缺失即拒绝启动。
   - 对外 `127.0.0.1:18082` 入口前置轻量 Fail-Closed 鉴权代理 `local_llm_auth_proxy.py`，将 `llama-server` 隔离在内部临时回环端口并启用 `--api-key-file`、`--no-webui`、`--no-slots`、`--cors-origins ""`、`--no-cors-credentials` 双重纵深防御；外部 `18082` 入口对**含 `/health` 与 `/v1/health` 在内的 100% 端点**统一执行 `hmac.compare_digest` Bearer 鉴权（缺/错密钥返回 `401`）并拒绝任意带 `Origin` 头的浏览器跨源请求（返回 `403`）。
4. **独立依赖声明**：新增 `restart/engine/requirements-local-stt.txt` 显式声明 11 个直接依赖，消除 `restart/engine` 7 个幽灵依赖告警。

### 4.2 报单 / 改撤 / `clientId=0` 端到端 Fail-Closed 与自动对账
1. **单锁原子挂单快照**：`IbapiBroker.open_orders_strict()` 在同一 `self._lock` 下原子校验连接状态与 `_orders_snapshot is None`，失败提示紧急通道 `reqGlobalCancel`；`book_orders_strict` 优先调用之。`confirm_cancel`、`confirm_amend`、`cancel_confirmed_order`、`amend_confirmed_order` 全部默认 `fail_closed_book=True`；`_manual_order_reject` 与 `flatten_max.py` 均改为 `book_orders_strict` Fail-Closed。
2. **Construct-Before-Write-Ahead 与 3 态异常语义**：
   - `OutboundContract` 与 `_build_order` / `_build_leg_order` 全部在 `record_pending_order_id` 与 `save_record` 之前完成；`record_pending_order_id` 返回 `bool(cur.rowcount == 1)`。
   - `_send_place` 遇 `OrderSubmitForbidden`（0 字节发送）清空预写单号与 `order_legs`/`bracket_ids` 并释放提交锁；遇任何非守卫传输异常或组合单第 2+ 腿异常，严禁 `clear_oid`，立即转 `SUBMITTED` + `extra["reconcile_required"] = True`，禁止 `_retire_failed_panel_audit` 隐藏/作废，同 `client_nonce` 重放返回 `409 (ok=False, placed=False, reconcile_required=True)`，并冻结 `source_draft_id` 防换 `nonce` 重发。
   - `runtime.py:_observe()` 末尾调用 `trading/order_checks.py:reconcile_pending_drafts()`，凭权威快照自动收敛 `reconciled_live` 或 `reconciled_absent`（转 `CANCELLED` 并解冻 `source_draft_id`）及 `pending_op_reconcile`。
3. **TWS 手动单（`clientId=0`）回显确认**：`manual_amend.py` 签发与确认均经 `book_orders_strict`，禁止 `live_tgt is None` 回退旧值并核验 `con_id`/`side`/`order_type`/原价/原量；`open_bound_manual_order_client0` 严格匹配 `conId`、拒绝重复 `permId`、修复生成器二次 `yield`，要求收到匹配 `bound_oid`、`permId` 与目标价量的 `openOrder` 回显才确认 `ack_ok=True`，未确认一律返回 `reconcile_required=True` 且严禁乐观 `patch_broker_open_order_after_amend`。

### 4.3 退役路由分批下线账本
- **Batch 1（本 ADR 已物理下线，20 条零引用路由）**：`routes_bookkeeping.py` 3 条、`routes_traders.py` 3 条、`routes_ledger.py` 4 条、`routes_desk.py` 2 条、`routes_orders.py` 8 条（含 `/actions/confirm-amend|cancel/{draft_id}`），均已在 `test_structural_unification.py` 固化 exact `(method, path)` 404 退场断言。
- **Batch 2（保留待下期评估，6 条旧 MPA/模板路由）**：`/orders`、`/trades`、`/reports`、`/drafts`、`/health`（HTML）等旧页面路由。
- **永久保留契约**：7 条外部/运维契约路由（`/assistant/v1/*`、`/api/ai/act`、`GET /picks`、`GET /stock/{symbol}`、`/api/market-lines`、`/api/news/push`）及 `routes_ledger.py` 11 条 `ops`/`pairings` 路由。

---

## 5. 影响、后果与风险缓解（Consequences）

- **正向收益**：彻底封堵本机语音侧车无鉴权与跨源暴露面；消除报单/改撤/手动单链路的静默 Fail-Open 与传输异常重放风险；7 个临界文件脱离棘轮红线；`restart/engine` 幽灵依赖归零。
- **引入的新复杂度或代价**：本机 `8787` 与 `18081`/`18082` 需同步重启以加载统一密钥文件；传输异常草稿需等待下一次权威快照收敛（通常数秒内）。
- **针对性缓解措施**：`session-wrapup` 同步 `kickstart` 重启 `com.fengge.ibkr-engine`、`com.fengge.ibkr-local-stt` 与 `com.fengge.ibkr-local-llm`；紧急止损仍可随时通过独立 `reqGlobalCancel` 通道执行。

---

## 6. 跨模型 / 异构评审结论

- **写前双审（L 级 `triad_review.py plan-review`）**：Codex 与 Claude 联合指出 18081 multipart 预解析、18082 命令行标志探测、POSIX 原子密钥引导、单锁 `open_orders_strict`、`submit.py` 缺 `import math`、`clientId=0` `openOrder` 回显验证与 Batch 1/2 路由拆分等核心盲区，已全部吸收并纳入 Commit 1–3 与自动化红绿测试。

---

## 7. 可证伪的验证门禁（Verification & Gates）

- [x] `test_voice_sidecar_auth_failclosed.py`：`18081` 全端点 Fail-Closed、multipart 短路、`Origin` 拒绝、`18082` 标志探针与密钥冲突退出全绿；
- [x] `test_bookkeeping_ledger_esc_stack.py` + 沙盒浏览器 E2E（`0 console.error`、`0 HTTP >= 400`）；
- [x] `test_submit_failclosed_and_reconcile.py` + `test_no_place_order.py` + 全量 `pytest` 0 失败；
- [x] `repo_pulse.py` 零循环导入、`[restart/engine]` 0 幽灵依赖、`submit.py < 1950`、`runtime.py < 1780`；
- [x] `triad_review.py dual` 与 `check-gate` 全部通过。

---

## 8. 重开条件（Reopen Triggers）

1. 若上游 `llama-server` 升级后改变 `--api-key-file` / `--no-webui` 行为或新增未鉴权端点，必须立即重评 `local_intent_llm.sh` 探针与实测矩阵；
2. 若后续决定物理移除 Batch 2 剩余 6 条历史 MPA 路由，须在完成页面访问零流量确认后增补新记录或专项 PR。

---

## 9. 关联文档与代码指针

- 关联规格 / 手册：[合天功能规格_WBS.md](../合天功能规格_WBS.md) · [ADR 索引](README.md)
- 关键实现文件：`restart/engine/scripts/_local_ai_key.sh`、`restart/engine/scripts/local_stt_server.py`、`restart/engine/scripts/local_intent_llm.sh`、`restart/engine/requirements-local-stt.txt`、`restart/engine/src/ibkr_engine/ib/ibapi_session.py`、`restart/engine/src/ibkr_engine/ib/safe_client.py`、`restart/engine/src/ibkr_engine/trading/order_checks.py`、`restart/engine/src/ibkr_engine/trading/submit.py`、`restart/engine/src/ibkr_engine/trading/manual_amend.py`
- 关联测试文件：`restart/engine/tests/test_voice_sidecar_auth_failclosed.py`、`restart/engine/tests/test_bookkeeping_ledger_esc_stack.py`、`restart/engine/tests/test_submit_failclosed_and_reconcile.py`
