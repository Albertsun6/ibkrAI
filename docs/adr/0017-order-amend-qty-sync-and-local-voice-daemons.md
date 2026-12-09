---
status: Accepted
date: 2026-12-10
decision-makers:
  - 峰哥
supersedes: []
superseded-by: []
tags:
  - trading
  - amend-qty
  - client-id-0
  - open-order-sync
  - voice-order
  - launchd
---

# ADR-0017：单笔委托原地改数量安全边界、0ms 挂单状态同步与本机语音常驻守护架构

> **一句结论**：在严格保持 `ADR-0002` / `ADR-0009` / `ADR-0016` 物理边界（`placeOrder(` 与 `.transmit = True` 仅限 `trading/submit.py`、`reqOpenOrders(` 仅限 `ib/safe_client.py`、本机语音绝不静默上云）前提下，决定对**单笔独立挂单**（引擎单与 `clientId=0` TWS 手动单）开放原子级「改数量 + 改价」，对**括号单 / OCA 关联单**首版严格禁改数量防敞口错配，引入版本化 0ms 乐观挂单同步与回执纠偏，并将 `18081` STT 与 `18082` 本地意图 LLM 固定锚定主仓注册 macOS `LaunchAgent` 常驻守护。

---

## 1. 背景与问题陈述（Context & Problem Statement）

1. **改单只能改价不能改数量，且改完不立即刷新**：既有的 `OrderModal.openAmend` 与后端改单通道仅透传 `limit_price`/`stop_price`，无法原地调整 `totalQuantity`；同时 `clientId=0` 绑定改价后未主动刷新主连接内存挂单，叠加前端 `DeskInspector.ordersForSymbol` 优先返回旧快照遮蔽新单标的列表，导致确认改单后页面挂单价格长期停留在旧值。
2. **本机语音服务因临时 worktree 清理离线且票据缺录音入口**：`18081`（Qwen3-ASR）与 `18082`（Qwen3.5-4B）缺少 `LaunchAgent` 守护，上次从临时 worktree 手动启动后随清理退出；右侧默认交易票据内语音栏缺少真实本地麦克风录音按钮。

---

## 2. 决策驱动因素与硬约束（Decision Drivers）

- **安全 / 资金红线**：
  - 绝不原地改写 `ADR-0009` 与 `ADR-0016` 历史结论；
  - 仅单笔独立挂单（无 `parent_id`、无活动 `child_order_ids`、无 `oca_group`、非多腿括号/OCA 记录）允许原地修改 `totalQuantity`；括号单与 OCA 关联单仅允许改价，禁止改量以防主单与止盈止损子腿数量错配引发无保护敞口或反向超卖；
  - 已部分成交单（`filled > 0`）须在 `_contract_lock` 内送单前二次核对最新已成交量，强制 `new_total_qty > filled`（正整数），一次性令牌同时绑定 `(orig_qty, orig_filled, new_qty, new_limit_price, new_stop_price)`，并在界面明示「部分成交单改量将重置交易所排队优先级」；
  - `verify_amend_outbound_parity` 先校验实盘挂单与改前 `draft.qty` 一致再送出新数量，仅在发单/回执后落库并在 IBKR 异步拒单时自动回滚 `draft.qty`；
  - 界面隐藏负内部单号（如 `-2`）仅作展示处理，底层传输与绑定严格保留 `permId` 与原始有符号 `bound_oid`。
- **延迟 / 状态一致性**：
  - 前端挂单展示改用带单调序号的版本合并层（支持空列表覆盖以防复活已撤单）；改单返回成功后 0ms 乐观更新挂单条、票据列表与 K 线挂单胶囊，后端同步乐观更新 `broker` 内存挂单并触发 `request_open_orders(force=True)` 与快照广播，收到券商权威回执后覆盖或拒单回滚。
- **运维稳定性**：
  - 本机 `18081` 与 `18082` 通过 `LaunchAgent` 绑定主仓绝对路径 `~/code/ibkrAI/restart/engine/scripts/`，仅监听 `127.0.0.1` 并校验证书级共享密钥，离线时严格 Fail-Closed 报错不回退云端。

---

## 3. 备选方案对比（Considered Options）

| 方案 | 核心思路 | 优点 | 缺点与风险 | 结论 |
|---|---|---|---|---|
| **方案 A（入选）** | 独立单开放原地改量+改价；括号/OCA 首版禁改量；版本化乐观刷新 + 后端内存同步；主仓 `LaunchAgent` 守护 `18081/18082` | 彻底消除关联子腿敞口错配风险；保留单笔原地改量体验；0ms 视觉反馈且可回滚；重启后语音链路持续可用 | 括号/OCA 调量需先撤后下 | **采纳** |
| **方案 B（否决）** | 对括号单与 OCA 同时开放前端一键连环改量 | 覆盖面更广 | 部分成交或中间单笔被拒极易造成止损缺口或超卖，复杂度与资金风险高 | 否决 |
| **方案 C（否决）** | 改单不乐观更新，等待 5 秒轮询自然刷新 | 代码简单 | 实盘连续改单体验卡顿，易导致用户误以为未生效而重复改单 | 否决 |

---

## 4. 最终决策与理由（Decision Outcome）

1. **后端改量双通道（引擎单 + TWS `clientId=0` 手动单）**：
   - `trading/confirm_token.py` 与 `trading/manual_amend.py` 令牌指纹纳入 `amend_qty` 与 `orig_qty`/`orig_filled`；
   - `trading/order_checks.py` 统一封装 `check_amend_qty_eligibility`、`validate_amend_total_qty` 与 `patch_broker_open_order_after_amend`；
   - `trading/submit.py` 唯一报单守卫内对独立单写入 `_ib_qty(qty)`，在 `clientId=0` 真实会话内额外二次校验捕获原单的 `parentId`/`ocaGroup`；
   - `trading/order_ack.py:finalize_amend_ack` 在 IBKR 异步拒单时同步回滚 `draft.qty` 与 `notional_usd`。
2. **前端 0ms 版本合并与统一风格弹窗**：
   - `desk-inspector.js` 用单调序号合并 `liveOpenOrders` 与 `ctxOrdersBySym` 并提供 `applyOptimisticAmend`，彻底修复旧快照遮蔽新单标的与已撤单复活缺陷；
   - `OrderModal.openAmend` 统一 v7 风格（`dir-buy`/`dir-sell`、隐藏 `-2`、正股/期权统一 L1 快捷填价、数量与价格步进器）。
3. **本机语音常驻与票据录音闭环**：
   - `restart/engine/scripts/local_ai_stack.sh` 新增 `install-launchd` / `uninstall-launchd`，生成并加载指向主仓绝对路径的 `com.fengge.ibkr-local-stt` 与 `com.fengge.ibkr-local-intent`；
   - `voice-ptt.js` 暴露冻结 `{symbol, epoch}` 的 `toggleTicketRecord`，接入默认「交易」票据内语音栏，严格仅走本机 `/api/voice-order/local-transcribe`。

---

## 5. 影响、后果与风险缓解（Consequences）

- **正向收益**：独立挂单改量改价一次完成且 0ms 即时可见；关联单与部分成交单具备完整服务端硬拦截；重启后 `Space` 全局语音与票据内录音开箱即用。
- **针对性缓解措施**：非 `placeOrder` 辅助函数下沉至 `order_checks.py`、`manual_amend.py`、`order-ticket-v7.js` 与 `voice-ptt.js`，严守全仓库单向行数棘轮上限。

---

## 6. 跨模型 / 异构评审结论

编码前并发完成 Claude 与 Codex 只读架构双审，全量采纳两项核心共识：
1. 括号单 / OCA 关联单首版严格禁改数量，并把「部分成交单改量会重置交易所排队优先级」明确写入本 ADR 与弹窗提示；
2. Codex 只读探针直接复现了 `DeskInspector.ordersForSymbol` 的旧快照遮蔽与空列表被忽略缺陷，已升级为单调序号合并层。

---

## 7. 可证伪的验证门禁（Verification & Gates）

- [ ] `test_no_place_order.py` 全绿：`placeOrder(` / `.transmit = True` 仅在 `submit.py`；`reqOpenOrders(` 仅在 `safe_client.py`；
- [ ] `test_structural_unification.py` 全绿：全部单向行数棘轮上限、CSS Token 单真源、ADR 索引与 `code_index.py sync --check` 零漂移；
- [ ] 新增改量/括号阻断/部分成交拦截/拒单回滚/0ms 乐观更新与 `18081` 离线 fail-closed 自动化测试全绿；
- [ ] 本机 `18081` + `18082` LaunchAgent 实跑真实合成音频全链路 E2E（1s 冷却锁 + 沙盒落单 1 笔 + 实盘 0 调用）；
- [ ] 独立沙盒 `127.0.0.1:18788` 内置浏览器视觉 E2E 对照原型通过。

---

## 8. 重开条件（Reopen Triggers）

1. 若后续业务确需对括号单实现「子腿 → 主单」级联改量事务状态机，须另建新 ADR 评审失败补偿协议；
2. 若 `18081 + 18082` 常驻内存持续超过 `ADR-0009` 规定的 `5.2 GB` 水位，须重开评估降级量化或按需拉起策略。

---

## 9. 关联文档与代码指针

- 关联 ADR：[ADR-0002](0002-physical-order-isolation-and-four-gate-safety.md)、[ADR-0009](0009-local-stt-and-fixed-intent-voice-order.md)、[ADR-0016](0016-client0-manual-bind-amend-and-execution-algos.md)
- 关键实现文件：`restart/engine/src/ibkr_engine/trading/confirm_token.py`、`restart/engine/src/ibkr_engine/trading/order_checks.py`、`restart/engine/src/ibkr_engine/trading/manual_amend.py`、`restart/engine/src/ibkr_engine/trading/submit.py`、`restart/engine/src/ibkr_engine/trading/order_ack.py`、`restart/engine/src/ibkr_engine/web/static/desk-inspector.js`、`restart/engine/src/ibkr_engine/web/static/order-modal.js`、`restart/engine/src/ibkr_engine/web/static/voice-ptt.js`、`restart/engine/scripts/local_ai_stack.sh`
