# 合天（Hetian）架构决策记录索引（ADR）

> **方法论**：基于 **MADR 4.0 + Michael Nygard 轻量 ADR** 规范构建，并结合合天工程实践（先调研再发展、跨模型异构复核、可证伪验证门禁与重开条件）。  
> **适用仓库**：`ibkrAI`（核心引擎 `restart/engine`）

---

## 一、ADR 定位与文档边界

为了避免文档职责混杂与重复维护，ADR 与仓库内既有文档严格分工如下：

| 文档 | 唯一职责 | 位置 |
|---|---|---|
| **ADR 体系（本目录）** | 记录重要架构决策的**背景、约束、备选方案、最终取舍理由、可证伪门禁与重开条件** | `docs/adr/*.md` |
| **现行架构说明** | 只记当前正在运行的客观拓扑与开关事实（不做方案辩论） | [现行架构.md](../现行架构.md) |
| **功能规格书（WBS × MECE）** | 按 L1–L4 自顶向下定义业务目标、原则边界、能力与功能缺口 | [合天功能规格_WBS.md](../合天功能规格_WBS.md) |
| **操作手册篇（SOP）** | 按 L5 物理隔离输出具体界面点选、快捷键与运维命令 | [合天操作手册.md](../合天操作手册.md) |
| **工程与前端统一设计准则** | 约束前端 CSS/JS 规范、行数红线、弹层栈与可复用模式 | [架构与前端统一设计准则.md](../架构与前端统一设计准则.md) |

> **历史档案说明**：早期手写记录 [架构决策_2026-09-11.md](../架构决策_2026-09-11.md) 与 [门禁裁决_workflow_2026-09-11.md](../门禁裁决_workflow_2026-09-11.md) 作为历史审计原件保留在 `docs/`；其有效结论与后续演进已正式纳入本目录编号序列（`ADR-0001` 起）。

---

## 二、编号、命名与生命周期治理规范

### 2.1 文件命名与语言规范
1. **文件命名**：`NNNN-kebab-case-slug.md`（4 位递增编号 + 英文短横线 slug，例如 `0004-ai-copilot-xxx.md`），模板固定为 [template.md](template.md)。
2. **语言要求**：正文全部使用**简体中文**，仅对代码符号、路径、配置键、命令、模型名与标准状态词保留英文原文。

### 2.2 生命周期与不可变原则
| 状态词 | 含义 | 使用规则 |
|---|---|---|
| `Proposed` | 提案讨论中 | 尚在评估、实验或等待异构评审拍板，未作为系统约束强制执行 |
| `Accepted` | 已采纳定稿 | **历史事实不可原地篡改**：一经采纳，不得直接改写原决策的结论与理由 |
| `Deprecated` | 已废弃 | 对应能力或路径下线且无新方案替代时使用，文首须注明废弃日期与原因 |
| `Superseded by ADR-XXXX` | 已被新决策替代 | 演进或推翻旧决策时，必须新建 `ADR-XXXX` 并**双向标注** `supersedes` / `superseded-by` |

### 2.3 什么时候必须新建 ADR（触发门槛）
仅在满足以下任一条件时新建 ADR，**常规 bugfix、单点参数微调或纯局部样式修正不建 ADR**：
1. **运行与部署拓扑变化**：如进程形态、Gateway 连接方式、多环境端口/数据目录隔离方式变化。
2. **资金与安全红线边界调整**：如报单守卫、确认流程、权限令牌、人工/自动隔离机制变化。
3. **多引擎、路由或外部协议选型**：如 AI 模型/本地推理引入、MCP 工具协议、核心通信方式调整。
4. **跨模块持久契约或高切换成本取舍**：如数据库核心状态机模型、账本配对原则或重大架构拆分。

---

## 三、全量 ADR 决策索引表

| 编号 | 标题 | 状态 | 决策日期 | 关联模块 | 替代 / 被替代 |
|---|---|---|---|---|---|
| [ADR-0001](0001-local-engine-and-ib-gateway-runtime.md) | 本地常驻引擎 `restart/engine` 与本机 IB Gateway 运行架构 | `Accepted` | 2026-10-05 | 支撑域 7–8（运行拓扑） | 替代 [2026-09-11 架构决策 A](../架构决策_2026-09-11.md) |
| [ADR-0002](0002-physical-order-isolation-and-four-gate-safety.md) | 唯一报单入口物理隔离与 `prepare_order_preview` 四道安全门 | `Accepted` | 2026-12-04 | 模块 3（交易）/ AI 横切层 | 承接 [2026-09-11 门禁裁决](../门禁裁决_workflow_2026-09-11.md) · 「环境变量锁」由 [ADR-0038](0038-first-run-setup-wizard.md) 对新安装局部修订 |
| [ADR-0003](0003-ai-copilot-multi-engine-and-auto-routing.md) | AI 操控副驾多引擎集成、17 项受控工具与 `Auto` 确定性路由基线 | `Superseded by ADR-0004` | 2026-12-05 | AI 横切层（副驾与语音） | 已被 [ADR-0004](0004-ai-copilot-gemini4-multimodal-dock.md) 替代 |
| [ADR-0004](0004-ai-copilot-gemini4-multimodal-dock.md) | AI 副驾全线 Gemini 4 原生多模态与底部悬浮命令胶囊架构 | `Accepted` | 2026-12-06 | AI 横切层（副驾与语音） | 替代 [ADR-0003](0003-ai-copilot-multi-engine-and-auto-routing.md) |
| [ADR-0005](0005-ai-tier0-fastpath-and-readonly-tools.md) | AI 副驾二期 Tier-0 确定性快车道与只读工具扩展（17→20） | `Accepted` | 2026-12-06 | AI 横切层（快车道与交易台只读扩展） | 基于 [ADR-0004](0004-ai-copilot-gemini4-multimodal-dock.md) 增量演进 · `Auto` 本地白名单条款由 [ADR-0022](0022-unified-order-preview-and-local-ai-toolset.md) 局部演进替代 |
| [ADR-0006](0006-gemini-live-audioworklet-pipeline.md) | Gemini Live `AudioWorklet` 全双工音频管线、WS 二进制协议与 `detail-200` 退避治理 | `Accepted` | 2026-12-06 | AI 横切层 / 行情数据支撑 | 部分演进替代 [ADR-0004](0004-ai-copilot-gemini4-multimodal-dock.md) Live 音频通道 |
| [ADR-0007](0007-ai-engine-order-action-preview.md) | AI 引擎既有挂单改撤预览（方案 A · 仅限引擎自建单） | `Accepted` | 2026-12-06 | AI 横切层 / 模块 3（交易） | 承接 [ADR-0002](0002-physical-order-isolation-and-four-gate-safety.md) · 基于 [ADR-0005](0005-ai-tier0-fastpath-and-readonly-tools.md) 演进 · `Auto` 本地白名单条款由 [ADR-0022](0022-unified-order-preview-and-local-ai-toolset.md) 局部演进替代 |
| [ADR-0008](0008-range-pricer-v2-and-underlying-triggered-bracket.md) | Range Pricer v2（日内短周期选权与双向正股触发期权括号联单） | `Accepted` | 2026-12-07 | 模块 2（机会）/ 模块 3（交易） | 承接 [ADR-0002](0002-physical-order-isolation-and-four-gate-safety.md) · 增量升级一期 Range Pricer |
| [ADR-0009](0009-local-stt-and-fixed-intent-voice-order.md) | 24GB 本机回环语音转写与固定指令本地分级下单架构 | `Accepted` | 2026-12-07 | AI 横切层 / 模块 3（语音与安全） | 承接 [ADR-0002](0002-physical-order-isolation-and-four-gate-safety.md) · 基于 [ADR-0005](0005-ai-tier0-fastpath-and-readonly-tools.md) 与 [ADR-0007](0007-ai-engine-order-action-preview.md) 演进 |
| [ADR-0010](0010-us-equity-23x5-and-api-contract-watchdog.md) | 美股 23×5 全时段统一架构、`SMART` 单轨收敛与 API 契约异常跟踪自愈 | `Accepted` | 2026-12-07 | 支撑域（时段/行情/风控/API 监控） | 承接 [ADR-0002](0002-physical-order-isolation-and-four-gate-safety.md) · 替代旧 `OVERNIGHT` 双轨与 `OVT` 路径 |
| [ADR-0011](0011-ib-gateway-anti-deadlock-and-l7-freeze-guard.md) | IB Gateway 防死锁四层加固、多标签页订阅隔离与 L7 假死熔断机制 | `Accepted` | 2026-12-07 | 支撑域（网关/行情总线/限流/看门狗） | 承接 [ADR-0001](0001-local-engine-and-ib-gateway-runtime.md) · 替代无硬限流与逐笔历史回补路径 |
| [ADR-0012](0012-panel-readonly-websocket-and-ondemand-options.md) | 面板只读 WebSocket 长连接总控、期权零轮询按需快拍与 IB Gateway 10.53 加固 | `Accepted` | 2026-12-07 | 支撑域（推送协议/期权快拍/网关 10.53） | 承接 [ADR-0002](0002-physical-order-isolation-and-four-gate-safety.md) 与 [ADR-0011](0011-ib-gateway-anti-deadlock-and-l7-freeze-guard.md) · 前台期权传输部分由 [ADR-0013](0013-option-catalog-viewport-diff-stream-and-pacer-ledger.md) 演进替代 |
| [ADR-0013](0013-option-catalog-viewport-diff-stream-and-pacer-ledger.md) | 期权链两阶段真值目录、视口差分流与双层限流线数账本 | `Accepted` | 2026-12-07 | 支撑域（期权目录/视口流/限流账本/安全） | 承接 [ADR-0002](0002-physical-order-isolation-and-four-gate-safety.md) 与 [ADR-0011](0011-ib-gateway-anti-deadlock-and-l7-freeze-guard.md) · 局部替代 [ADR-0012](0012-panel-readonly-websocket-and-ondemand-options.md) 期权 `one_shot` 传输 |
| [ADR-0014](0014-full-market-largecap-highvol-scanner-and-unbiased-pool-reset.md) | 模块 1.3.2 全市场百亿高波双轨扫描与主池无偏重构架构 | `Accepted` | 2026-12-08 | 模块 1（选股 · 大盘高波）/ 行情扫描 | 承接 [ADR-0002](0002-physical-order-isolation-and-four-gate-safety.md) · [ADR-0011](0011-ib-gateway-anti-deadlock-and-l7-freeze-guard.md) · [ADR-0013](0013-option-catalog-viewport-diff-stream-and-pacer-ledger.md) |
| [ADR-0015](0015-single-symbol-flatten-bind-cancel-and-ticket-v7.md) | 单标的独立平仓 `clientId=0` 受控绑定代撤与交易票据 v7 统一架构 | `Accepted` | 2026-12-09 | 模块 3（交易）/ 安全守卫 / 前端票据 | 承接 [ADR-0002](0002-physical-order-isolation-and-four-gate-safety.md) · [ADR-0010](0010-us-equity-23x5-and-api-contract-watchdog.md) |
| [ADR-0016](0016-client0-manual-bind-amend-and-execution-algos.md) | TWS 手动单（`clientId=0`）受控绑定改价与 IBKR 原生执行算法（PMA / Adaptive）统一架构 | `Accepted` | 2026-12-09 | 模块 3（交易）/ 安全守卫 / 前端检视坞 | 承接 [ADR-0002](0002-physical-order-isolation-and-four-gate-safety.md) · [ADR-0015](0015-single-symbol-flatten-bind-cancel-and-ticket-v7.md) |
| [ADR-0017](0017-order-amend-qty-sync-and-local-voice-daemons.md) | 单笔委托原地改数量安全边界、0ms 挂单状态同步与本机语音常驻守护架构 | `Accepted` | 2026-12-10 | 模块 3（交易）/ 安全守卫 / AI 语音守护 | 承接 [ADR-0002](0002-physical-order-isolation-and-four-gate-safety.md) · [ADR-0009](0009-local-stt-and-fixed-intent-voice-order.md) · [ADR-0016](0016-client0-manual-bind-amend-and-execution-algos.md) |
| [ADR-0018](0018-auto-upgrade-drain-gate-and-rollback-guard.md) | 合天双时机自动快进升级、原子排空闸门与冷启动回滚架构 | `Accepted` | 2026-12-10 | 支撑域（运行生命周期 / 安全守卫 / 前端状态栏） | 承接 [ADR-0001](0001-local-engine-and-ib-gateway-runtime.md) · [ADR-0002](0002-physical-order-isolation-and-four-gate-safety.md) |
| [ADR-0019](0019-desk-ui-kit-trades-time-analytics-and-bookkeeping.md) | 公共 UI 组件库 `DeskUI`、极简挂单交易历史、美东最佳时间分析与独立多人记账架构 | `Accepted` | 2026-12-10 | 公共 UI 底座 / 交易历史 / 盈亏报告 / 独立记账 | 承接 [ADR-0010](0010-us-equity-23x5-and-api-contract-watchdog.md) |
| [ADR-0020](0020-realtime-news-ladder-and-unified-neural-tts.md) | 实时股市突发新闻付费/免费自动降级阶梯与全局统一自然神经语音架构 | `Accepted` | 2026-12-10 | 新闻预警 / IBKR 新闻流 / 全局统一神经语音 | 承接 [ADR-0002](0002-physical-order-isolation-and-four-gate-safety.md) · [ADR-0011](0011-ib-gateway-anti-deadlock-and-l7-freeze-guard.md) · [ADR-0019](0019-desk-ui-kit-trades-time-analytics-and-bookkeeping.md) |
| [ADR-0021](0021-news-fulltext-chunked-tts-and-gemini-sentiment-attribution.md) | 实时新闻摘要与全文分层、双阶段实效播报、分段无截断朗读与 Gemini 多空归因架构 | `Accepted` | 2026-12-11 | 新闻全文提取 / 双阶段 AI 播报 / 全局分段神经语音 | 承接 [ADR-0020](0020-realtime-news-ladder-and-unified-neural-tts.md) · [ADR-0002](0002-physical-order-isolation-and-four-gate-safety.md) |
| [ADR-0022](0022-unified-order-preview-and-local-ai-toolset.md) | 下单预检与确认页面单源合一、全栈本机受控工具（26 项）与防幻觉动态裁剪路由架构 | `Accepted` | 2026-12-12 | AI 横切层 / 模块 3（交易）/ 本地路由与指令库 | 承接 [ADR-0002](0002-physical-order-isolation-and-four-gate-safety.md) · [ADR-0009](0009-local-stt-and-fixed-intent-voice-order.md) · [ADR-0019](0019-desk-ui-kit-trades-time-analytics-and-bookkeeping.md) · 局部演进替代 [ADR-0005](0005-ai-tier0-fastpath-and-readonly-tools.md) 与 [ADR-0007](0007-ai-engine-order-action-preview.md) 本地白名单条款 |
| [ADR-0023](0023-ai-local-voice-wake-word.md) | AI 入口本机常驻自定义语音唤醒（「小金小金」）架构 | `Accepted` | 2026-12-12 | AI 副驾 / 本机语音 KWS / 回环安全门禁 | 承接 [ADR-0002](0002-physical-order-isolation-and-four-gate-safety.md) · [ADR-0006](0006-gemini-live-audioworklet-pipeline.md) · [ADR-0009](0009-local-stt-and-fixed-intent-voice-order.md) |
| [ADR-0024](0024-reports-history-bookkeeping-3to2-consolidation.md) | 报告 / 历史 / 记账 3 合 2 重构、多归属 FIFO 分账与标准财务总账/明细账架构（v11） | `Accepted` | 2026-12-12 | 报告 / 成交明细 / 记账 / 归属设置 | 局部演进替代 [ADR-0019](0019-desk-ui-kit-trades-time-analytics-and-bookkeeping.md)（合拢 `#trades` 并升级总账/明细账及多归属） |
| [ADR-0025](0025-declarative-ui-control-registry-and-drift-gates.md) | 全站非下单界面操作统一声明式注册总线（`ui_control`）、三层防漂移门禁与「一源四用」手册/领航演进架构 | `Accepted` | 2026-12-13 | AI 副驾 / 全站前端总线 / 防漂移门禁 / 文档演进 | 承接 [ADR-0002](0002-physical-order-isolation-and-four-gate-safety.md) · [ADR-0022](0022-unified-order-preview-and-local-ai-toolset.md) · [ADR-0023](0023-ai-local-voice-wake-word.md) · [ADR-0024](0024-reports-history-bookkeeping-3to2-consolidation.md) |
| [ADR-0026](0026-voice-sidecar-and-submit-fail-closed-hardening.md) | 本机语音侧车全端点 Fail-Closed 鉴权、报单/改撤全链路未知结果收敛与退役路由分批下线 | `Accepted` | 2026-12-14 | 本机语音安全 / 模块 3（交易安全）/ 路由治理 | 承接 [ADR-0002](0002-physical-order-isolation-and-four-gate-safety.md) · [ADR-0009](0009-local-stt-and-fixed-intent-voice-order.md) · [ADR-0015](0015-single-symbol-flatten-bind-cancel-and-ticket-v7.md)–[ADR-0017](0017-order-amend-qty-sync-and-local-voice-daemons.md) |
| [ADR-0027](0027-voice-wake-oneshot-bubble-and-nonblocking-caption.md) | 旺财气泡态「一事一毕」零吞字唤醒、非阻塞实时字幕与静默上云架构 | `Accepted` | 2026-12-14 | AI 副驾 / 气泡语音唤醒 / 本机 18081 快照 | 承接 [ADR-0002](0002-physical-order-isolation-and-four-gate-safety.md) · [ADR-0009](0009-local-stt-and-fixed-intent-voice-order.md) · [ADR-0023](0023-ai-local-voice-wake-word.md) · [ADR-0026](0026-voice-sidecar-and-submit-fail-closed-hardening.md) |
| [ADR-0028](0028-ibkr-linked-order-qty-amend.md) | 解除括号与 OCA 关联单改量锁定，按 IBKR 原生单腿规则执行原地改数量与 `oca_type` 全链路保真 | `Accepted` | 2026-12-14 | 模块 3（交易）/ 安全守卫 / 前端改单弹窗 | 承接 [ADR-0002](0002-physical-order-isolation-and-four-gate-safety.md) · [ADR-0016](0016-client0-manual-bind-amend-and-execution-algos.md) · 局部演进替代 [ADR-0017](0017-order-amend-qty-sync-and-local-voice-daemons.md) 关联单改量锁定条款 |
| [ADR-0029](0029-cloud-native-direct-audio-voice-and-sidecar-retirement.md) | 旺财云端原生音频直通（Gemini 4 Hydrogen Audio-to-Tool）与本地 4.5GB 侧车退役架构 | `Accepted` | 2026-12-14 | AI 副驾 / 原生语音直通 / 本地 KWS-only 瘦身 | 承接 [ADR-0002](0002-physical-order-isolation-and-four-gate-safety.md) · [ADR-0004](0004-ai-copilot-gemini4-multimodal-dock.md) · 演进替代 [ADR-0023](0023-ai-local-voice-wake-word.md) 与 [ADR-0027](0027-voice-wake-oneshot-bubble-and-nonblocking-caption.md) 本地 18081/18082 转写意图链路 |
| [ADR-0030](0030-streaming-voice-order-fastlane-and-single-round-escalation.md) | 股票语音下单流式极速快车道（Gemini 3.5 Transcribe Live + Tier-0）与单轮连接池架构 | `Accepted` | 2026-12-14 | AI 副驾 / 流式专有词转写 / 确定性订单快车道 / 连接池 | 承接 [ADR-0002](0002-physical-order-isolation-and-four-gate-safety.md) · [ADR-0029](0029-cloud-native-direct-audio-voice-and-sidecar-retirement.md) · 在保持 KWS-only 零回涨下以流式转写 + Tier-0 快车道演进替代单次多模态 2 轮链路 |
| [ADR-0031](0031-registry-driven-two-tier-intent-router.md) | 注册表驱动两级极速意图路由（Tier-0.5 + Tier-1 灰区极轻路由） | `Accepted` | 2026-12-19 | AI 副驾 / 注册表意图召回 / 极轻路由 / 改撤溯源加固 | 承接 [ADR-0002](0002-physical-order-isolation-and-four-gate-safety.md) · [ADR-0025](0025-declarative-ui-control-registry-and-drift-gates.md) · [ADR-0029](0029-cloud-native-direct-audio-voice-and-sidecar-retirement.md) · [ADR-0030](0030-streaming-voice-order-fastlane-and-single-round-escalation.md) |
| [ADR-0032](0032-us-equity-24x7-weekend-trading-and-ibapi-1054.md) | 美股 24/7 周末全天候交易协议、`ibapi 1054.01` 升级与时段状态机重构 | `Accepted` | 2026-12-19 | 支撑域（`ibapi 1054.01` / 时段 / K 线 / 看门狗）/ 模块 3（交易）/ 前端票据 | 承接 [ADR-0002](0002-physical-order-isolation-and-four-gate-safety.md) · 基于 [ADR-0010](0010-us-equity-23x5-and-api-contract-watchdog.md) `SMART` 单轨演进升级 `24/7` 全天候协议 |
| [ADR-0033](0033-reports-manual-lot-matching-and-residual-fifo.md) | 报告页挂单级人工匹配、预扣除剩余 FIFO 与多归属盈亏守恒核算架构 | `Accepted` | 2026-12-19 | 报告 / 成交明细 / 记账总账 / 配对引擎 | 承接 [ADR-0024](0024-reports-history-bookkeeping-3to2-consolidation.md) · 在保留整户 FIFO 基线下增量扩展跨归属拆单人工匹配 |
| [ADR-0034](0034-24x7-early-readonly-historical-bars.md) | 24/7 只读历史 K 线 `exchange="EARLY"` 双轨补盲与时间桶续画架构 | `Accepted` | 2026-12-20 | 支撑域（行情历史 / 限流 / 分段 / 图表续画） | 承接 [ADR-0002](0002-physical-order-isolation-and-four-gate-safety.md) · [ADR-0010](0010-us-equity-23x5-and-api-contract-watchdog.md) · [ADR-0032](0032-us-equity-24x7-weekend-trading-and-ibapi-1054.md) |
| [ADR-0035](0035-us-equity-24x7-early-session-day-only-tif.md) | 美股 24/7 周末时段（`includeEarly`）实盘契约收敛为仅限 `DAY` 与前端双向互斥联动 | `Accepted` | 2026-12-21 | 模块 3（预设 / 预检 / 策略 / 语音）/ 支撑域（`api_health`）/ 前端票据 | 承接 [ADR-0002](0002-physical-order-isolation-and-four-gate-safety.md) · 局部修订 [ADR-0032](0032-us-equity-24x7-weekend-trading-and-ibapi-1054.md) 第 2.2 条 `GTC` 条款 |
| [ADR-0036](0036-whole-order-unity-and-open-driven-close-attribution.md) | 原始挂单整单归属统一、开仓驱动平仓分项核算与期初缺口防膨胀加固 | `Accepted` | 2026-12-26 | 报告 / 成交明细 / 最佳时段 / 记账总账 / 人工匹配 | 承接 [ADR-0033](0033-reports-manual-lot-matching-and-residual-fifo.md) · 局部修订 [ADR-0024](0024-reports-history-bookkeeping-3to2-consolidation.md) 第 3.2.2 条平仓腿归属条款 |
| [ADR-0037](0037-personal-dir-and-neutral-defaults.md) | 个人目录与程序中性默认值分离 | `Accepted` | 2026-12-27 | 配置 / 名单 / 归属默认值 / 备份 / 升级启动 | 承接 [ADR-0024](0024-reports-history-bookkeeping-3to2-consolidation.md) 归属默认值；老库行为不变 |
| [ADR-0038](0038-first-run-setup-wizard.md) | 网页首次配置向导，账户自动识别，实盘与模拟盘分账本 | `Accepted` | 2026-12-27 | 首次配置 / 账户模式 / 下单开关 / 账本 / 密钥存储 / 顶栏时区 | 承接 [ADR-0037](0037-personal-dir-and-neutral-defaults.md) · [ADR-0002](0002-physical-order-isolation-and-four-gate-safety.md)；修订 ADR-0002 的「环境变量锁」（只对新安装） |
| [ADR-0039](0039-optional-features-on-demand.md) | 可选功能按需开关 | `Accepted` | 2026-12-27 | 新闻 / 选股 / 分账 / AI / 语音 / 网格 / 首次配置 / 设置页 | 承接 [ADR-0037](0037-personal-dir-and-neutral-defaults.md) 的优先级与个人目录 · [ADR-0038](0038-first-run-setup-wizard.md) 的向导 |
| [ADR-0040](0040-mac-package-install-upgrade-backup.md) | Mac 安装包，自带升级、备份和退回 | `Accepted` | 2026-12-27 | 安装 / 升级 / 备份 / 卸载 / 设置页 | 承接 [ADR-0037](0037-personal-dir-and-neutral-defaults.md) · [ADR-0038](0038-first-run-setup-wizard.md)；安装版不走 [ADR-0018](0018-auto-upgrade-drain-gate-and-rollback-guard.md) 的 git 升级，老安装不变 |
| [ADR-0041](0041-auto-trade-paper-execution.md) | 自动交易在盈透模拟账户里自己下单 | `Accepted` | 2026-12-28 | 自动交易 / 下单出口 / 监控页 | 修订 [ADR-0002](0002-physical-order-isolation-and-four-gate-safety.md) 的唯一出口：只给模拟盘多开一个，实盘不在范围 |
| [ADR-0042](0042-auto-trade-live-execution.md) | 自动交易在实盘账户里自己下单 | `Accepted` | 2026-12-29 | 自动交易 / 下单出口 / 监控页 | 承接 [ADR-0041](0041-auto-trade-paper-execution.md)，只管实盘；总开关已打开，每条由用户确认才启动 |
| [ADR-0043](0043-auto-trade-starts-by-itself.md) | 自动交易提交后到时间自己开始 | `Accepted` | 2026-12-29 | 自动交易 / 下单程序 | 改 [ADR-0041](0041-auto-trade-paper-execution.md) 第 4.2 节、[ADR-0042](0042-auto-trade-live-execution.md) 第 4 节第 5 条：去掉「启动」，确认提交就等于同意 |
| [ADR-0044](0044-orders-sent-by-separate-process.md) | 手动单由单独的下单程序发，合天只看不发 | `Accepted` | 2026-12-31 | 下单 / 单独进程 | 细化 [ADR-0002](0002-physical-order-isolation-and-four-gate-safety.md) 的发单出口 |
| [ADR-0045](0045-auto-trade-24x7-ats-and-advisory-margin.md) | 自动交易放开正股 24/7 时段，保证金改为开框试算与仅提醒不拦 | `Accepted` | 2027-01-02 | 自动交易 / 24/7 / 保证金试算 | 修订 [ADR-0041](0041-auto-trade-paper-execution.md) 时段条款与 [ADR-0042](0042-auto-trade-live-execution.md) 第 2.1 节 |
| [ADR-0046](0046-gemini-live-interactions-preconnect.md) | Gemini Live 升级 Live Interactions API（`gemini-live-1`）与单活跃页签预连架构 | `Accepted` | 2027-01-02 | AI 副驾 / 实时语音 / 预连租约 | 承接 [ADR-0002](0002-physical-order-isolation-and-four-gate-safety.md) · [ADR-0006](0006-gemini-live-audioworklet-pipeline.md) · [ADR-0029](0029-cloud-native-direct-audio-voice-and-sidecar-retirement.md)，演进替代旧 `BidiGenerateContent` 默认主路径 |

> **说明**：后续如推进模块 2–6 重大架构变更，按 [template.md](template.md) 顺延新建 `ADR-0047`。
