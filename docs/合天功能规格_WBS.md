# 合天（Hetian）功能规格书 · WBS × MECE 架构版

> **所属全册**：《合天全栈架构与业务操作规程 · 功能规格篇》｜ **更新日期**：2026-12-27 ｜ **基线版本**：`v1.40.0`（`ADR-0001`–`ADR-0044`）  
> **方法论**：先调研再发展（Research-First） · 功能与操作物理分离 · 自顶向下 5 层逐条确认（WBS × MECE）  
> **网页全规程**：[网页版规程 (`docs/hetian-manual.html`)](hetian-manual.html) ｜ **架构可视化**：[ArchiMate 3.2 业务架构图 (`docs/hetian-business-archimate.html`)](hetian-business-archimate.html) ｜ **操作手册篇**：[合天操作手册 (`docs/合天操作手册.md`)](合天操作手册.md) ｜ **工程实现准则**：[架构与前端统一设计准则 (`docs/架构与前端统一设计准则.md`)](架构与前端统一设计准则.md)

---

## 0. 标准五层讨论框架（全模块通用模板）

全系统每个模块严格按以下 **5 层（自顶向下）** 逐条核对锁定；**本文档只定义 L1–L4（业务为什么、原则边界、能力与功能拆解），绝不混入操作步骤（操作统一收敛至 L5 独立操作手册篇）**：

| 层级 | 名称 | 核心问题（逐条确认什么） | 约束原则 |
|---|---|---|---|
| **L1** | **业务目标（Why）** | 这个模块最终要帮操盘人解决什么实战问题？ | 一句大白话，直击核心诉求 |
| **L2** | **核心原则与 MECE 边界（Rules & Non-Goals）** | 按什么硬原则筛选/执行？**什么归本模块，什么明确不归本模块？** | 先调研业界标杆；各原则正交互斥、穷尽无遗漏（MECE） |
| **L3** | **业务能力（Capabilities）** | 为支撑 L1 目标与 L2 原则，系统必须具备哪几项核心能力？ | 3–5 项顶层能力，相互独立、覆盖完整 |
| **L4** | **WBS 功能拆解（Features）** | 每项能力拆解为哪些可交付功能点（编号 `M.C.F`）？哪些已上线、哪些是缺口？ | 各功能点严格按职责归属唯一能力，跨层依赖以编号引用；标明 `已上线` / `待开盘刷新` / `缺口·待补` / `待拍板` |
| **L5** | **独立操作手册指针（SOP）** | 具体在界面哪里点、怎么操作？ | **物理分离**，统一指向 [合天操作手册.md](合天操作手册.md) 对应小节 |

### 全系统 8 模块 + AI 横切确认进度总表

| 编号 | 模块 | ArchiMate 定位 | 确认状态 |
|---|---|---|---|
| **模块 1** | **选股** | `Value Stream` | **已上线（含 `1.3.2` 全市场百亿高波双轨扫描与无偏主池重构，见 [ADR-0014](adr/0014-full-market-largecap-highvol-scanner-and-unbiased-pool-reset.md)）** |
| **模块 2** | **机会**（`#stock/代码`） | `Value Stream` | **已定稿（L1–L4 五层规格 + `fstat/deepcopy` 缓存加固 + 今日 ±1σ 带入 `Range Pricer` 已闭环）** |
| **模块 3** | **交易**（票据 / 条件单 / 挂单） | `Value Stream` *(可独立直入)* | **已定稿上线（L1–L4 五层规格 + 单源预检摘要锁、原生算法与 `clientId=0` 面板单笔受控改撤已闭环；仅剩 `8788` 接 `4002` 开盘端到端复测 `#orders`）** |
| **模块 4** | **跟踪**（持仓 / 保证金 / 新闻 / 追溯） | `Capability` *(横切风控面)* | **已定稿上线（L1–L4 五层规格 + 安全垫三色预警、实时新闻自动降级阶梯与 4 源委托追溯已闭环）** |
| **模块 5** | **调仓**（平仓 / OCA / 展期 / 批次回配） | `Value Stream` | **已定稿上线（L1–L4 五层规格 + 7 态保护覆盖率、在途扣减平仓、期权两步安全展期与跨日 FIFO/原子改配已闭环）** |
| **模块 6** | **报告**（双人分账 / TWR / 日报） | `Value Stream` | **已定稿上线（L1–L4 五层规格 + `ADR-0024` 三并二、6 页签、整户 FIFO 多归属恒等分账与统一总账/明细账已闭环）** |
| **AI 横切** | **AI 副驾与语音**（Gemini 4 多模态 / 悬浮胶囊） | `Business Role & Service` | **一期底座 + 二期 + `ADR-0022`–`ADR-0025` 已闭环（27 项受控工具、本机「旺财旺财」离线唤醒、`ui_control` 21 项声明式界面总线与 `--e2e` 巡检；`ADR-0025` 三期暂缓）** |
| **支撑 7–8** | **基础配置 & 数据系统支撑** | `Support Node` | **已定稿上线（L1–L4 五层规格 + 双环境 `--data-dir` 与 `paper` 模式代码级禁 Flex 硬隔离、网关防死锁四层加固、只读 WS 总线、双层限流与排空自动升级回滚已闭环）** |

---

## 1. 模块 1 · 选股（`#picks` / `#desk` / `#follow` / `#watch` / `#screener`）

> **行业标杆依据**：综合 **Qullamaggie**（高 `ADR%` 日内波幅 + 机构级流动性门槛）、**SMB Capital**（`Stocks in Play` 相对自身均量放量与催化剂）与 **Tastytrade**（期权 `IV Rank` + Bid-Ask 极窄价差）实战选股体系，结合峰哥操盘偏好定稿：**大盘高波（Large-Cap + High Volatility + Tight Spread）**——只抓盘子大、波动大、买卖价差窄的活跃主线，不做小盘妖股与低波防守底仓。

### L1 · 业务目标（定稿）
> 从美股**大盘与行业龙头**中精准挑出 **「市值盘子够大、日内与期权波动够大有肉吃、买卖价差极窄随时能脱身」** 的高弹性标的池，淘汰小盘噪音与不动弹的低波死水票。

### L2 · 核心策略、四大 MECE 原则与职责边界（定稿）
- **核心策略**：**大盘高波导向**（明确排除小盘低质股、低波动防守底仓与宏观被动配置池）。
- **四大 MECE 原则（正交覆盖：规模底线 × 交易摩擦 × 波动弹性 × 催化动能）**：
  1. **大盘规模底线（Large-Cap Floor）**：设定大市值与行业龙头硬门槛（含缺失市值不误放行），保证机构参与深度与基本面底盘，过滤微盘/小盘滑点与停牌风险。
  2. **高流动性与窄买卖价差（Liquidity & Tight Spread）**：聚焦**交易摩擦**——正股绝对日均成交额高、盘口价差窄；期权链同步要求高持仓量（OI）与窄 Bid-Ask 价差，杜绝滑点吞噬利润。
  3. **高波动率与高日内波幅（ADR% / ATR% + IV Rank）**：聚焦**价格与隐含波动弹性**——锁定 20 日平均日内振幅（`ADR%` / `ATR%`）高且期权 `IV / IV Rank` 处于活跃区间的标的，淘汰一天不动的死水票。
  4. **强相对强度与事件催化（RS & Catalysts）**：聚焦**动能与事件驱动**——紧跟资金主线龙头、`RS` 相对强度及财报/行业事件催化下的**相对自身均量异动倍数（`rVol`）**（与原则 2 的绝对成交额正交）。
- **MECE 职责边界（按业务用途划界）**：
  - 候选池比对、多股同屏 K 线比较、迷你行情速览、打开交易票据 → 归 **模块 1 选股**；
  - 单只股票深度研判（7 页签 K 线指标画线 / `Range Pricer` 高低点选权 / SEC 档案）与具体合约选择 → 归 **模块 2 机会**；
  - 下单前参数校验、保证金试算与确认提交 → 归 **模块 3 交易**；
  - 持仓盈亏、仓位上限与止损回撤风控 → 归 **模块 4 跟踪 / 模块 5 调仓**。

### L3 · 核心能力（MECE 4 项）
- **`1.1` 大盘高波标的池构建与量化治理能力**：按大市值门槛、流动性/窄价差底线、波动率与催化规则建池、打分并隔离维护主题池与人工自选。
- **`1.2` 多维行情与波动率看板展示能力**：集中呈现正股全时段价量、流动性、价差、估值与波动率指标，并提示断线/过时状态。
- **`1.3` 多条件动态规则筛选能力**：支持按预设策略或自定义指标区间在池内过滤目标标的。
- **`1.4` 多标的同屏对比与上下文衔接能力**：支持多股 K 线同屏比对，以及衔接右侧迷你详情、打开交易票据与进入个股深析。

### L4 · WBS 功能拆解（`1.1.1`–`1.4.2`，含现状与开发缺口）

| WBS 编号 | 所属能力 | 功能点 | 功能描述（仅定义做什么，不含操作步骤） | 现状与开发缺口（经代码交叉核验） |
|---|---|---|---|---|
| **1.1.1** | 标的池构建 | 大盘高波主题池与分组管理 | 维护主题池及板块展示顺序（`BUCKET_ORDER`），彻底打破历史默认保留权，按大盘高波统一硬标准无偏重评入池 | **已上线（全美股无偏换血闭环，[ADR-0014](adr/0014-full-market-largecap-highvol-scanner-and-unbiased-pool-reset.md)）**：彻底打散旧 65 只历史名单（不设豁免/默认保留权），与全美股百亿底池一视同仁重评（市值 `≥ 100 亿美元` + `20 日 ADR% ≥ 3.0%` + `5 日 ADR% ≥ 1.5%` 防收购死水 + 日均成交额 `≥ 5000 万美元` + 流动性分 `≥ 6`），精选 Top 45 只大盘高波龙头重写 `stock_picks.json`，同时完整保留顶层只读 `watchlist`（`NOK`）与 `watchlist_panel.json` 物理隔离 |
| **1.1.2** | 标的池构建 | 流动性与真实买卖价差评分 | **严格不含市值**；基于正股日均成交额/股数/真实点差与期权链 OI/价差打分 | **已上线（全百亿统一尺子 + 实测点差无损保留）**：`universe_scanner.py` 以全美股百亿有效池按 `60% 成交额 + 30% 点差 + 10% 股数` 十分位打 1–10 分；已有 IBKR 盘中实测点差无损保留，其余标的用 `picks_volatility.py` 同口径 Corwin-Schultz 估算兜底 |
| **1.1.3** | 标的池构建 | **大盘高波量化指标引擎** | 执行大市值硬门槛（`≥ 100 亿美元`，缺值不放行），计算 `20 日 ADR%`、`5 日 ADR%`、`ATR%`、期权 `IV Rank`、`RS` 与 `rVol` | **已上线**：`picks_volatility.py` + `universe_scanner.py` 提供 `20日ADR%`（Qullamaggie）、`5日ADR%`（防现金收购横盘死水锁）、`20日ATR%`（含隔夜跳空）、`rVol`（盘中折算 + 剔除未收完日 K）、横截面 `RS`（0–100）、`TSM` ADR 美元市值兜底；补齐 `ibapi_session.py` `tickGeneric(24)` + 选股 generic tick `106` 与 `detail_feed.py` 1Y `OPTION_IMPLIED_VOLATILITY` 低优回填（离线缺 IV 时诚实显示 `--`，绝不用 HV 冒充） |
| **1.1.4** | 标的池构建 | 人工自选与快捷池隔离管理 | 维护独立「关注」池（上限 30 只）与顶栏快捷池（上限 10 只），经合约校验写入，不被脚本重跑覆盖；另保留只读「峰哥关注」 | **已上线**（`watchlist_panel.json` + `picks_manual.py` + Gateway `reqMatchingSymbols` 校验） |
| **1.2.1** | 多维看板 | 52 列高密度看板与预设视图 | 集中展示行情、盘前/盘后/夜盘、市值/PE/PB/股息、流动性/价差、波动动能、状态自适应技术分析与跨页共享持仓指标，支持排序与导出（渲染能力，具体操作见 L5） | **已上线**：`desk-picks-data.js` 48 基础列（含流动性/价差 3 列、波动动能 6 列及状态自适应技术分析 5 列：`tech_rating`/`tech_regime`/`rsi14`/`boll_pb`/`boll_bw_rank`，`tech_analysis.py` + `desk-tech.js`）叠加 `desk-workbench.js` 跨页共享持仓 4 列（`pos_qty`/`pos_mv`/`pos_pnl`/`pos_pnl_pct`），合计 **52 列**，并提供「大盘高波 / 期权看盘」等列预设 |
| **1.2.2** | 多维看板 | 全时段行情与断线过时标识 | 实时展示盘前、盘中、盘后、夜盘价量；Gateway 断线或超时自动灰化标示过时，防误判 | **已上线**（PR #224 已闭环） |
| **1.3.1** | 动态筛选 | 池内多维筛选与策略存档 | 提供「大盘高波 + 窄价差 / 大市值 / 超大市值 / 今日大涨 / 低估值 / 高股息」预设、人工「手动扫描」按钮、「阈值设置」双端持久化（`engine.yaml` + `screening_config.json`）、板块与 8 维区间组合及策略保存（入池写入依赖 `1.1.4`） | **已上线**：已修复 `desk-grid.js` 缺值穿透（`inRange` / `f.up` / `sectors` 启用条件时缺值一律淘汰），新增「手动扫描」人工按钮与「阈值设置」（大盘下限/超大盘/高波 `ADR%`/点差上限/流动性分随时可配，不做后台自动扫描） |
| **1.3.2** | 动态筛选 | 全市场大盘高波双轨扫描扩展 | **三级漏斗双轨合流（[ADR-0014](adr/0014-full-market-largecap-highvol-scanner-and-unbiased-pool-reset.md)）**：L0 离线构建全美股普通股 + ADR 百亿底池（剔除 ETF/优先股/权证/双层副股与 `5 日 ADR% < 1.5%` 收购死水股）× L1 人工触发 IBKR 4 路只读瞬时雷达（`HOT_BY_VOLUME` / `TOP_PERC_GAIN` / `TOP_PERC_LOSE` / `OPT_VOLUME_MOST_ACTIVE`，收到 `scannerDataEnd` 或超时即撤、0 常驻流、0 历史请求排队），在 `#screener` 提供「当前主池 / 全市场百亿」切换与一键 `+ 关注` 单向晋升 | **已上线（[ADR-0014](adr/0014-full-market-largecap-highvol-scanner-and-unbiased-pool-reset.md)）**：落地 `universe_scanner.py`、`scripts/build_largecap_universe.py`、`ib/ibapi_scanner.py`、只读接口 `/api/picks/universe` 与人工扫描 `/api/picks/universe-scan`（离线自动降级纯 L0）、AI `picks_screener_rank(scope="universe")` 及 `#screener` 双数据源切换 |
| **1.4.1** | 同屏对比 | 1–9 宫格多图与周期联动 | 同屏比对 1/2/4/6/9 只候选标的 K 线，支持跨周期批量同步 | **已上线**（`desk-grid.js` + 多图自动收起右栏防挤占） |
| **1.4.2** | 同屏对比 | 列表联动迷你详情与交易入口 | 即时加载右侧迷你行情/盘口，打开交易票据（遵循模块 3 校验）或进入模块 2 个股深析 | **已上线**（`desk-books.js` + `desk-detail.js`） |

### L5 · 独立操作手册指针
- 界面按键、拖拽换序、关注加减、多图切换与点击操作步骤见：[合天操作手册 · 5.2 选股、关注与多图看盘](合天操作手册.md#52-选股关注与多图看盘picks--desk--follow--screener)。

---

## 2. 模块 1 异构评审与核验结论（Claude + Codex 联合审校）

1. **MECE 正交性已闭环**：原则 1（规模底线 · 市值门槛）归 `1.1.3`、原则 2（交易摩擦 · 不含市值）归 `1.1.2`、原则 3（波动弹性）与原则 4（`RS` + 相对放量 `rVol` + 事件催化）职责清晰无重叠；选股 vs 机会/交易/跟踪按业务用途划界（单股多图保留在选股宫格，打开交易票据与单股深析解耦）。
2. **数据口径与既有代码隐患已显性化**：纠正了此前操作手册对 `#screener` 过滤字段的误写；标出了 `desk-grid.js` 缺市值样本穿透「大市值」预设的边界 bug，以及 `stock_picks.json` 已有 `liquidity_score` / `spread_pct` / `adv_usd` 字段未上表的零成本补齐机会；明确 `#220` 开盘点差验收与「大盘高波」新策略分开验证。
3. **2026-12-06 参数拍板与落地闭环**：
   - **已拍板参数**：① 大市值硬门槛为 `≥ 100 亿美元`（`$10B`，美股通用 Large-Cap 标准，缺值不放行，同步为 `TSM` 等非美元上市 ADR 提供折算后 ADS 美元市值兜底）；② 正式作废 `#50`「分散底仓 15 只」低波配额规则（`run_picks.py` 默认已切为大盘高波，现有 65 只名单留待 `#220` 开盘重跑点差时一并换血）；③ `1.3.2` 本期仅筛本地池，全市场扫描留作独立二期 `[P3]`。
   - **已落地交付**：`1.1.3`（`picks_volatility.py` + `ibapi_session.py` `tickGeneric(24)`/tick `106` + `detail_feed.py` 1Y IV 回填）+ `1.2.1`（上表 9 新列 +「大盘高波 / 期权看盘」列预设）+ `1.3.1`（修复缺值穿透 +「大盘高波 + 窄价差」预设及 5 组新区间筛选）已全部闭环。

---

## 3. AI 横切层 · AI 副驾与原生多模态语音（`#ai-mask` 底部悬浮命令胶囊）

> **架构决策依据**：[ADR-0004（全线 Gemini 4 原生多模态与底部悬浮命令胶囊）](adr/0004-ai-copilot-gemini4-multimodal-dock.md) · [ADR-0005（Tier-0 确定性快车道与只读工具扩展）](adr/0005-ai-tier0-fastpath-and-readonly-tools.md) · [ADR-0006（Gemini Live AudioWorklet 全双工音频管线）](adr/0006-gemini-live-audioworklet-pipeline.md) · [ADR-0007（AI 引擎既有挂单改撤预览）](adr/0007-ai-engine-order-action-preview.md) · [ADR-0022（统一委托预览与本地 AI 工具裁剪）](adr/0022-unified-order-preview-and-local-ai-toolset.md) · [ADR-0023（本机离线唤醒词「旺财旺财」）](adr/0023-ai-local-voice-wake-word.md) · [ADR-0025（声明式界面控制总线 `ui_control` 与防漂移门禁）](adr/0025-declarative-ui-control-registry-and-drift-gates.md) · 安全隔离继承 [ADR-0002](adr/0002-physical-order-isolation-and-four-gate-safety.md)

### L1 · 业务目标（定稿）
> 在**完全不挤压 K 线画布、不遮挡右侧长桥详情与下单票据**的前提下，把跨页面查数、期权区间测算、账本操作与合规填单压缩成 **“文字 / 贴图 / 按住说话 / 实时语音”** 一体化多模态意图入口，并保证物理上绝不直接拥有发单权。

### L2 · 核心原则与 MECE 边界（定稿）
- **四大正交原则（安全红线 × 非侵入布局 × 原生多模态 × 记忆可溯）**：
  1. **物理无发单权（Zero Direct Execution）**：AI 只输出只读研判、可逆 UI 联动、挂单草稿与 `prepare_order_preview` 摘要锁预览弹窗，绝不触碰 `trading/submit.py` 或任何实盘提交凭证；删除整份报告与清空自选强制二次确认卡。
  2. **非侵入式交互（Non-Intrusive Floating Dock）**：常驻态仅占底栏上方居中窄胶囊（`data-ai-layout="floating"`），结果按需上浮且支持一键宽阅或 `Esc` 逐层收起，严禁挤占主区和右侧交易抽屉。
  3. **全线 Gemini 4 原生多模态（Native Multimodal First）**：音频（`Option+Space` Push-to-Talk 与 `Gemini 4 Live`）与截图直接以原生多模态流喂给模型，彻底取消容易听错中英混杂标的的浏览器 STT 中间层。
  4. **单源契约与可溯连续性（Single-Source & Durable Audit）**：全引擎共用唯一工具执行核与模块化 System Prompt，会话历史与无敏工具审计写入 `engine.db` 持久化。
- **MECE 职责边界**：
  - 自然语言/语音/图文意图理解、跨模块查数调用、跳转与填单预览生成 → 归 **AI 横切层**；
  - 具体下单校验、保证金试算与人工点选提交 → 归 **模块 3 交易**（`order_preview.py` + `trading/submit.py`）；
  - 标的打分模型、期权 Greeks 计算与账本 FIFO 算法本体 → 归对应业务模块（AI 仅只读调用或经受控网关写入）。

### L3 · 核心能力（MECE 4 项）
- **`A.1` 全线 Gemini 4 多模态流式推理能力**：支持 `gemini-4-hydrogen`（主力）、`gemini-4-carbon`（深度）、`Codex CLI`（兜底）真流式逐字输出，以及截图粘贴与原生音频直传。
- **`A.2` 底部悬浮命令胶囊与多态语音交互能力**：提供非侵入式命令胶囊、Markdown 表格/可点击标的胶囊渲染、`Option+Space` 按住说话及 `Gemini 4 Live` 实时双工灵动条（含页面上下文实时注入）。
- **`A.3` 单源受控工具执行与业务闭环能力**：统一 **27 项受控工具内核**（16 只读 + 11 受控操控），涵盖选股排行、保证金告警、挂单时域轨迹、仅限引擎自建挂单的防 TOCTOU 改撤预览、本地 26 工具按域动态裁剪（单轮 `≤ 9` 工具，`ADR-0022`）及唯一纯视图界面总线 `ui_control`（21 项幂等动作，`ADR-0025`）。
- **`A.4` 跨轮记忆持久化、鉴权与全链路审计能力**：提供 WS 升级前强鉴权 + 一次性票据、多模态载荷体积/魔数防线、SQLite 跨重启记忆恢复与无敏工具审计留痕。

### L4 · WBS 功能拆解（`A.1.1`–`A.4.3`，含一期/二期进度）

| WBS 编号 | 所属能力 | 功能点 | 功能描述（仅定义做什么，不含操作步骤） | 现状与开发缺口 |
|---|---|---|---|---|
| **A.1.1** | 多模态推理 | 全线 Gemini 4 引擎与真流式 SSE | 对接 `:streamGenerateContent?alt=sse` 输出 `delta` 增量、重组 `thoughtSignature`、跨模型剥离签名，并保留 `Codex CLI` 与折叠高级模式 | **已上线（一期）**（替代旧 `gemini-3-flash-preview` 阻塞式请求） |
| **A.1.2** | 多模态推理 | 原生音频直传与截图理解 | 支持 `Option+Space` / 按住 `🎙` 录制原生音频及最多 2 张贴图直发 Gemini 4，彻底去除 Web Speech STT 中间层 | **已上线（一期）** |
| **A.2.1** | 悬浮交互 | 底部悬浮命令胶囊与上浮结果卡 | `#ai-mask` 改为底栏上方 `44px` 居中悬浮胶囊，按需上浮可宽阅结果卡，支持 Markdown 表格、可点击标的胶囊与 `Esc` 逐层收起 | **已上线（一期）** |
| **A.2.2** | 悬浮交互 | Gemini 4 Live 灵动条与上下文同步 | 实时双向语音通话就地化为胶囊灵动条（静音/电平/模式/挂断/字幕），采用独立 `AudioWorklet` 音频线程 + 二进制 WS + 上下文滑动压缩，并在切换页面/个股时自动注入清洗后上下文 | **已上线（二期 · [ADR-0006](adr/0006-gemini-live-audioworklet-pipeline.md)）**：完成 `AudioWorklet` 采集播放、二进制帧、防串话、降级闭环及软件级外放回声门控/提示音自拾取遮罩/450ms 待命冷却加固（MacBook 外放声学表现待实机通话抽检） |
| **A.2.3** | 悬浮交互 | Tier-0 零模型瞬时指令层 | 纯确定性正则识别极简切页/查报价指令，`< 50ms` 离线瞬时响应 | **已上线（二期 · [ADR-0005](adr/0005-ai-tier0-fastpath-and-readonly-tools.md)）**（严格整句白名单直通本地引擎；高波排行首次冷缓存读盘除外） |
| **A.2.4** | 悬浮交互 | 待机模式与本机离线唤醒词「旺财旺财」 | 低功耗浏览器 AudioWorklet VAD + 本地离线自定义唤醒词「旺财旺财」，唤醒后播短提示音并默认直连 Gemini Live 全双工实时语音（可在设置弹层切换回单次流式转写快车道；待机音频严禁上云，弹窗打开自动静音防误触） | **已上线（[ADR-0023](adr/0023-ai-local-voice-wake-word.md) / [ADR-0029](adr/0029-cloud-native-direct-audio-voice-and-sidecar-retirement.md) / [ADR-0030](adr/0030-streaming-voice-order-fastlane-and-single-round-escalation.md) + PR `#131`）**：`com.fengge.ibkr-local-stt`（`127.0.0.1:18081`）默认以 KWS-only 离线待机唤醒（待机音频零上云），唤醒后默认直连 Gemini Live 全双工语音，可在设置切回单次流式转写快车道；本地 Qwen3-ASR 仅作显式离线回退 |
| **A.3.1** | 受控工具 | 单源 27 项工具核与声明式界面总线 | `ai_tools_core.py` + `ai_ui_catalog.py` 统一进程内与 MCP 双轨，补齐 `greeks` / `fill_notices` / 新闻摘要、统一 System Prompt、本地 26 工具按域裁剪（`≤ 9`/轮）与纯视图工具 `ui_control`（21 项幂等动作） | **已上线（[ADR-0022](adr/0022-unified-order-preview-and-local-ai-toolset.md) + [ADR-0025](adr/0025-declarative-ui-control-registry-and-drift-gates.md) 一/二期闭环，三期暂缓）**：存量未分类控件已清零，`audit_ai_ui_coverage.py --check/--e2e` 守门 |
| **A.3.2** | 受控工具 | 交易台深度只读与预览扩展 | 补入选股活跃排行、`alarm_notices` 保证金告警、`order_change_log` 挂单轨迹及引擎既有挂单改撤预览（严禁碰外部手工单） | **已上线（[ADR-0005](adr/0005-ai-tier0-fastpath-and-readonly-tools.md) + [ADR-0007](adr/0007-ai-engine-order-action-preview.md) + [ADR-0022](adr/0022-unified-order-preview-and-local-ai-toolset.md)）**：`picks_screener_rank`、`risk_and_alarms`、`order_history_trace`、`prepare_order_preview` 与 `prepare_order_action_preview`（仅限 `client_id=71` 引擎单，物理隔离外部手工单） |
| **A.4.1** | 安全审计 | WS 握手强鉴权与媒体防线 | 新增 `/api/ai/live-ticket` 签发一次性票据，`/api/ai/live-ws` 升级前强验鉴权/同源/票据；`/api/ai/stream` 前置 20MB 拦截与解码魔数校验 | **已上线（一期）** |
| **A.4.2** | 安全审计 | SQLite 会话持久化与无敏审计表 | 在 `engine.db` 落盘 `ai_sessions` / `ai_messages` / `ai_tool_audit`，重启保留记录、切引擎继承近 6 轮摘要且禁存原始媒体与账号 | **已上线（一期 + 二期原子整轮写库）** |

### L5 · 独立操作手册指针
- 快捷键、悬浮胶囊操作、`Option+Space` 按住说话与实时语音步骤见：[合天操作手册 · 四、AI 操控副驾与全双工语音 SOP](合天操作手册.md#四ai-操控副驾与全双工语音-sop)。

---

## 4. 模块 2 · 机会（`#stock/代码` 个股深度研判）

> **行业标杆依据**：对标 **TradingView**（多周期四时段技术图表与画线测距）、**长桥证券**（右侧实时盘口/逐笔资金流与基本面速览）与 **Tastytrade / OptionStrat**（T 型期权链与日内高低点期权定价器 `Range Pricer v2` [ADR-0008](adr/0008-range-pricer-v2-and-underlying-triggered-bracket.md)），并坚持**纯客观事实核对（不编造空值、不代填止损价、不隐式发单）**。

### L1 · 业务目标（定稿）
> 在单只标的的统一工作台内，把 **“走势位置（K 线/今日 σ 区间）→ 基本面与事件排雷（财务/估值/SEC 档案）→ 期权链与高低点选权（`Range Pricer v2`）”** 串成一条可验证、无幻觉的机会研判流水线，帮助操盘人快速做出入场价、合约与止盈止损的独立判断。

### L2 · 核心原则与 MECE 边界（定稿）
- **四大 MECE 原则（事实诚信 × 时域完整 × 衍生品定价 × 零隐式执行）**：
  1. **只读事实诚信（Zero Fabrication）**：所有估值、财务、拆股复权与 SEC 档案字段严格标明来源与口径；缺失数据一律返回 `None` / `--`，禁止用历史波动率冒充 IV 或凭空补值；文件级缓存使用 `(path, st_ino, st_mtime_ns, st_size)` + `deepcopy` 防并发污染与陈旧缓存。
  2. **四时段连续观测（Full-Session Continuity）**：覆盖夜盘（`OVERNIGHT`）、盘前、盘中与盘后四时段 K 线与行情，断线/延时/权限退避明确标识。
  3. **风险显性化定价（Risk-Explicit Option Pricing）**：`Range Pricer v2` 采用三段严格单调时间轴（`tau_out < tau_entry <= tau_in`）、理论/可成交双口径卖价、非对称 IV 压力带与双障碍概率，只提供只读参考止损位。
  4. **研判与执行严格解耦（Read-to-Preview Only）**：今日 `±1σ` 波动带支持一键带入 `Range Pricer` 输入框（带标的核验与延时提示），允许人工微调，**严禁**自动触发测算、预览或提交。
- **MECE 职责边界**：
  - 单股多周期图表、今日波动带与新闻情绪、财务/估值/SEC 档案、宽屏 T 型期权链与 `Range Pricer` 测算 → 归 **模块 2 机会**；
  - 跨标的池筛选与 1–9 宫格多股对比 → 归 **模块 1 选股**；
  - 下单校验、摘要锁与确认提交 → 归 **模块 3 交易**（`order_ticket.py` + `order_preview.py` + `trading/submit.py`）。

### L3 · 核心能力（MECE 4 项）
- **`2.1` 多周期四时段行情图表与微结构观测能力**：提供分时至年 K、分钟 K、均线/副图指标、画线测距以及右侧 BBO/逐笔成交/资金流统计。
- **`2.2` 今日日内预期波动与事件/情绪研判能力**：基于期权 IV 或历史 HV 计算 `±0.5σ ~ ±2σ` 波动带、多维支撑阻力梯队、当日新闻情绪聚合，并支持将 `±1σ` 一键带入高低点选权。
- **`2.3` 财务估值与 SEC 结构化投研档案能力**：提供自动定量估值/同行对比、拆股复权口径校准、事件倒计时排雷与纯客观多空事实对照。
- **`2.4` 宽屏 T 型期权链与 `Range Pricer v2` 选优能力**：受控 16 档并发配额期权链、点价入单联动与日内高低点 Top 5 候选及双向正股触发括号联单预览。

### L4 · WBS 功能拆解（`2.1.1`–`2.4.2`，经代码交叉核验）

| WBS 编号 | 所属能力 | 功能点 | 功能描述（仅定义做什么，不含操作步骤） | 现状与开发缺口 |
|---|---|---|---|---|
| **2.1.1** | 图表与微结构 | 四时段多周期 K 线与指标画线 | 分时/5 日/日周月季年 K 与分钟 K，叠加 `MA/EMA/BOLL` 与 `VOL/MACD/KDJ/RSI`、四时段底色与画线测距 | **已上线**（`chart_math.py` + `session_bands.py` + `desk-chart.js`） |
| **2.1.2** | 图表与微结构 | 右侧长桥盘口、逐笔与成交统计 | 实时 BBO、`<1s` 精确逐笔买卖方向（`B/S/N`）与资金流向环图；`10190` 并发上限冷却与自动释放 | **已上线**（`ib/ibapi_book_tape.py` + `desk-longbridge.js`） |
| **2.2.1** | 今日波动与情绪 | 今日 `±σ` 波动带、支撑阻力梯队与新闻情绪 | 计算日 `σ`、Z-Score 位置、枢轴/均线梯队、状态自适应技术诊断、多因子综合评分与中文翻译利好/利空筛选 | **已上线**（`expected_range.py` + `tech_analysis.py` + `desk-tech.js` + `desk-analysis.js`） |
| **2.2.2** | 今日波动与情绪 | **今日 `±1σ` 一键带入高低点选权** | 将今日 `-1σ / +1σ` 价位经标的核验后预填至期权链 `Range Pricer` 输入框并附来源/延时提示，绝不自动测算或发单 | **已上线**（`desk-analysis.js` + `desk-options.js` + `desk-range-pricer.js`） |
| **2.3.1** | 财务与档案 | 自动定量估值、同行对比与拆股校准 | 汇总营收/EPS/ROE/PE/PB/股息率及拆股后股本与每股指标校准，市值偏差 `≥10%` 显式提醒 | **已上线**（`stock_dossier.py` + `stock_detail.py`） |
| **2.3.2** | 财务与档案 | SEC 结构化深度档案与安全缓存 | 展示股权结构、核心业务、近期高危事件排雷与多空事实；`fstat(ino, mtime_ns, size)` + `deepcopy` 缓存防并发污染 | **已上线**（`stock_detail.py` + `stock_dossier.py` + `sec_edgar_dossier.py`；`stock_dossiers.json` 已扩面至 **47 只**核心标的，完整覆盖新版 45 只大盘高波主池及实盘持仓/关注池） |
| **2.4.1** | 期权链与选优 | 宽屏 T 型期权链与单池配额治理 | 24 到期日、中心 16 档行权价翻页、持仓角标、点 Bid/Ask/Mid 联入右侧票据与 `pagehide` 自动释放 | **已上线**（`ib/ibapi_options_pool.py` + `desk-options.js`） |
| **2.4.2** | 期权链与选优 | `Range Pricer v2` 高低点选权与条件括号预览 | 支持 `0DTE`–`≤21D` 与指定行权价直算、Top 5 候选、双障碍概率及双向正股触发括号联单受保护预览 | **已上线**（`ADR-0008`，`option_range_pricer.py` + `engine_options_range.py` + `desk-range-pricer.js`） |

### L5 · 独立操作手册指针
- 7 大页签切换、画线缩放、今日 `±1σ` 带入高低选权、期权链点价与右侧票据联动步骤见：[合天操作手册 · 5.3 个股深度详情（#stock/代码）](合天操作手册.md#53-个股深度详情stock代码机会研判核心页)。

---

## 5. 模块 3 · 交易（统一票据 / 条件与算法单 / 预览锁与活动委托改撤）

> **行业标杆依据**：对标 **Bloomberg EMSX / FlexTrade EMS**（单源交易总线与确定性盘前风控门禁 Pre-Trade Risk Gate）、**IBKR TWS BookTrader & Native Algos**（服务器端 `OrderCondition`、`PMA` 价格管理与 `Adaptive` 自适应算法），承接 [ADR-0002](adr/0002-physical-order-isolation-and-four-gate-safety.md) · [ADR-0007](adr/0007-ai-engine-order-action-preview.md) · [ADR-0008](adr/0008-range-pricer-v2-and-underlying-triggered-bracket.md) · [ADR-0009](adr/0009-local-stt-and-fixed-intent-voice-order.md) · [ADR-0015](adr/0015-single-symbol-flatten-bind-cancel-and-ticket-v7.md)–[ADR-0017](adr/0017-order-amend-qty-sync-and-local-voice-daemons.md) · [ADR-0022](adr/0022-unified-order-preview-and-local-ai-toolset.md)。

### L1 · 业务目标（定稿）
> 在全站任意页面可独立直入的单一票据内，以 **「去草稿化单源预检 → 交易前/中/后三态 `whatIf` 保证金冲击可视 → 单次摘要锁人工拍板 1-RTT 直发」** 完成正股与单腿期权的精准报单、改价改量与撤单，杜绝乌龙指、非实时价盲下与越权自动成交。

### L2 · 核心原则与 MECE 边界（定稿）
- **四大 MECE 原则（物理唯一出口 × 无状态摘要锁 × 品种实时护栏 × 手工单双轨隔离）**：
  1. **物理唯一出口与三重报单锁（Single Exit & Triple Lock）**：全仓 `placeOrder(`、`.transmit = True`、`reqGlobalCancel(` 物理唯一限制在 `trading/submit.py`，必须同时满足环境变量 `IBKR_ENGINE_TRADING_ENABLED` 开启、按路径签发的人工确认凭证及同源/分级 CSRF 校验、与网关未勾 `Read-Only API`。六类写路径凭证与必填参数严格分治：① **普通票据新单提交**（`POST /api/order-ticket/commit`）：必填 `preview_id`（`prv_*`，180s TTL）+ `confirmed`（AI 发起预览强制布尔 `confirmed: true`），可选 `client_nonce`/`ack_over_limit`/`ack_warnings`，**不要求 `confirm_token`**；② **策略/对话草稿确认提交**（`POST /api/order-ticket/draft/{draft_id}/confirm`）：必填一次性 `confirm_token` + `confirmed=true`（可选 `ack_over_limit`/`ack_warnings`）；③ **人工面板对引擎既有单改价/撤单**（`POST /api/order-ticket/order/{draft_id}/amend` 或 `/cancel`）：先经 `/api/order-ticket/confirm-token/{draft_id}` 签发绑定动作与新价/量的令牌，提交必填 `confirm_token` + `confirmed=true`（改单另传 `limit_price` 及可选 `stop_price`/`qty`/`order_id`）；④ **AI 发起的引擎既有单改撤预览提交**（`POST /api/order-ticket/action-preview/{preview_id}/commit`）：必填路径 `preview_id`（`apv_*`，60s TTL 且满 1s 冷静期）+ 请求体布尔 `confirmed: true`，**不要求 `confirm_token`**；⑤ **TWS 手工单（`clientId=0`）面板单笔受控改撤**（`POST /api/order-ticket/manual-order/{perm_id}/amend` 或 `/cancel`）：先经 `/amend-token` 或 `/cancel-token` 签发一次性绑定令牌，提交必填 `confirm_token` + `confirmed=true`（改单另传 `limit_price`/`stop_price`/`qty`）；⑥ **全账户一键全撤**（`POST /api/orders/global-cancel`）：先经 `GET /api/orders/global-cancel-token` 签发 120s 一次性全撤令牌，提交仅传请求体必填字段 `token`（**无 `confirm_token` 或 `confirmed` 字段**）。
  2. **去草稿化单源预检与防 TOCTOU 摘要锁（Stateless Preview & Digest Lock）**：表单、主图挂单线拖拽、本机固定语音与 AI 副驾统一收敛至 `order_ticket_unifier.py` 同一校验核；按场景签发不同 TTL 的 SHA-256 摘要锁——新单 `prv_*` 为 **180s**、改撤 `apv_*` 为 **60s**（`ACTION_PREVIEW_TTL_SEC`）、挂起等待券商回报动作超时为 **120s**（`PENDING_ACTION_MAX_SEC`），并支持 `client_nonce` 幂等防重；开关关闭或网关只读直接阻断，绝不落库幽灵草稿。
  3. **品种分级护栏与实时价刚性拦截（Asset Guardrails & Realtime Gate）**：正股开放 11 类订单，单腿期权仅开放 5 类受保护限价类型（物理禁用期权 `MKT/MOC/STP/TRAIL` 与 `outside_rth=True`）；实盘遇冻结（`md_type=2`）/延时（`3/4`）行情或现价偏离超 `trading.price_deviation_pct`（默认 `1.0%`）硬性拒单。
  4. **引擎单与 TWS 手工单双轨权限隔离（Engine vs `clientId=0` Boundary）**：主连接固定非零 `client_id=71`；AI 通道（`prepare_order_action_preview`）物理仅限引擎自建单，人工面板通道允许经一次性绑定令牌 + `OrderModal` 二次核对对 `clientId=0` 手工单执行单笔受控绑定撤单、改价与原地改量。
- **MECE 职责边界**：
  - 下单参数归一化、预设带入、条件/算法编译、`whatIf` 预检、摘要锁提交及活动委托改撤/全撤 → 归 **模块 3 交易**；
  - 盘前个股走势研判与 `Range Pricer` 候选测算（点击预览前）→ 归 **模块 2 机会**；
  - 活动/历史委托状态监控、保证金安全垫告警与 4 源变更时间线审计 → 归 **模块 4 跟踪**；
  - 既有持仓可平量扣减、保护覆盖率诊断与期权两步安全展期编排 → 归 **模块 5 调仓**（实盘发单仍经模块 3 唯一出口）。

### L3 · 核心能力（MECE 4 项）
- **`3.1` 全站单实例交易票据与多入口意图归一化能力**：维持全页唯一可编辑交易票据，把表单、主图拖拽、固定语音与 AI 副驾意图收敛至同一校验核。
- **`3.2` 全系条件单、括号联单与 IBKR 原生算法编译能力**：支持正股/期权分级订单类型、5 类有效期、IB 云端 5 类条件单、括号联单与 `PMA`/`Adaptive` 原生算法。
- **`3.3` 三态 `whatIf` 保证金预检、摘要锁与三重门禁提交能力**：提供分场景 TTL 摘要锁（新单 180s / 改撤 60s）、交易前/中/后三态保证金冲击对比、实时价/偏离拦截与唯一出口 1-RTT 直发。
- **`3.4` 活动委托受控改价/原地改量、手工单单笔绑定与全账户全撤能力**：按后端权威 `allowed_actions` 执行安全改撤与 0ms 状态同步，隔离 AI 与人工面板对 `clientId=0` 手工单的权限边界。

### L4 · WBS 功能拆解（`3.1.1`–`3.4.2`，经代码交叉核验）

| WBS 编号 | 所属能力 | 功能点 | 功能描述（仅定义做什么，不含操作步骤） | 现状与开发缺口（经代码交叉核验） |
|---|---|---|---|---|
| **3.1.1** | 票据与归一化 | 单实例滑出/内嵌票据与资产预设 | 全页唯一可编辑票据实例，支持正股/期权切换、按股数或目标金额换算、买卖双向「最多」整单 `whatIf` 测算、期权 Penny Pilot 步进与 `STK`/`OPT` 安全预设 | **已上线**（`order-hub.js` + `order-ticket.js` + `order-ticket-v7.js` + `order-ticket-form.js` + `order-ticket-opt.js` + `order_presets.py` + `trading/flatten_max.py`） |
| **3.1.2** | 票据与归一化 | 多模态与主图拖拽单源预检归一化 | 将表单、主图挂单线拖拽改价（不绕过确认）、本地固定句式语音与 AI 副驾预览统一收敛至单源预检与载荷归一化内核 | **已上线**（`ADR-0009` + `ADR-0022`，`order_ticket_unifier.py` + `desk-chart-trading.js` + `voice_local_intent.py` + `voice_slot_probing.py`） |
| **3.2.1** | 条件与算法 | 正股 11 类 / 期权 5 类订单、多有效期与括号联单 | 正股支持 `LMT/MKT/STP/STP LMT/LIT/MIT/TRAIL/TRAIL LIMIT/MOC/LOC/OCA`，单腿期权仅开放 5 类带保护类型；支持 `DAY/GTC/IOC/GTD/OPG` 及正股多空括号联单 | **已上线**（`order_ticket.py` + `order_policy.py` + `trading/bracket.py`） |
| **3.2.2** | 条件与算法 | IB 云端 5 类条件单与原生执行算法（`PMA` / `Adaptive`） | 支持价格、涨跌幅、成交量、时间、保证金缓冲 5 类服务器端 `OrderCondition`（`AND/OR` 及正股触价期权括号）与 IBKR `PMA`/`Adaptive`（耐心/正常/紧急）算法校验 | **已上线**（`ADR-0008` + `ADR-0016`，`trading/conditions.py` + `order_algo.py`） |
| **3.2.3** | 条件与算法 | YAML 策略规则触发待确认草稿 | 读取经 `owner_confirmed_at` 签字确认的 `order_rules.yaml` 生成带 TTL 待确认草稿卡，零自动发单，统一经 `OrderModal` 人工核对 | **已上线底座 · 待填参激活（`#18`）**：`signal/order_rules.py` + `draft_card.py` 已就绪；`config/order_rules.yaml` 已预置 `ANT` 真实 `con_id` 禁用模板（`enabled: false`，2026-12-17 已移除清仓标的 `CRWV`/`SNDK`），待操盘人按需填触发价激活 |
| **3.3.1** | 预检与提交 | 服务端 SHA-256 摘要锁与三态 `whatIf` 试算 | 签发 180s 一次性 `preview_id`（AI 发起附加 1s 冷静倒计时与来源高亮），展示交易前/变更/交易后保证金与佣金两位小数精度对比 | **已上线 · 待 `8788` 开盘复测**：`order_preview.py` + `ib/ibapi_whatif_contracts.py` + `order-modal.js` + `order-modal-views.js` 单测全绿，待 `4002` Paper Gateway 开盘复测 `whatIf` 两位小数实盘展示 |
| **3.3.2** | 预检与提交 | 唯一报单口三重安全锁、实时价与纸盘防呆 | 在 `trading/submit.py` 执行三重锁、实盘冻结/延时行情硬阻断、`1.0%` 价格偏离拦截、纸盘账号实名核验及拒单中文映射（保留英文原文） | **已上线**（`ADR-0002`，`trading/submit.py` + `trading/order_checks.py` + `trading/order_ack.py` + `trading/ib_error_zh.py`） |
| **3.4.1** | 委托改撤 | 引擎活动委托改价、原地改量与 0ms 状态同步 | 服从后端权威 `allowed_actions`，支持限价/触发价双改与原地改量、`risk_digest` 二阶段风险校验、穿盘口 Diff 提示及回执 0ms 状态同步 | **已上线 · 待 `8788` 开盘复测**：`ADR-0007` + `ADR-0017`（`order_action_preview.py` + `desk-inspector.js`）；待 `8788` 模拟盘接 `4002` 开盘复测 `#orders` 改价/撤单及操作列防遮挡 |
| **3.4.2** | 委托改撤 | TWS 手工单面板单笔受控绑定改撤与全账户全撤 | 人工面板通过一次性令牌对 `clientId=0` 手工单执行单笔绑定撤单/改价/改量（AI 接口物理拒绝），并提供 120s 令牌保护的 `reqGlobalCancel` 全账户全撤 | **已上线**（`ADR-0015`–`ADR-0017`，`trading/manual_amend.py` + `trading/flatten_max.py` + `web/routes_orders.py`） |

### L5 · 独立操作手册指针
- 三重报单安全锁、双环境隔离启动命令、4 道安全门流与统一交易票据/订单改撤步骤见：[合天操作手册 · 二、安全红线与双环境隔离 SOP](合天操作手册.md#二安全红线与双环境隔离-sop) 与 [5.4 统一交易总线与全生命周期订单工作台](合天操作手册.md#54-统一交易总线shiftt与全生命周期订单工作台orders)。

---

## 6. 模块 4 · 跟踪（持仓风控 / 保证金安全垫 / 实时新闻预警 / 委托全生命周期追溯）

> **行业标杆依据**：对标 **IBKR Risk Navigator**（实时净清算、超额流动性安全垫 Cushion 与组合 Greeks 敞口）、**Bloomberg Launchpad / StreetAccount**（分级突发新闻流、事件指纹冷却与情绪归因）及机构 **OMS Order Audit Trail**（多源不可篡改委托轨迹），承接 [ADR-0010](adr/0010-us-equity-23x5-and-api-contract-watchdog.md) · [ADR-0020](adr/0020-realtime-news-ladder-and-unified-neural-tts.md) · [ADR-0021](adr/0021-news-fulltext-chunked-tts-and-gemini-sentiment-attribution.md)。

### L1 · 业务目标（定稿）
> 作为贯穿盘前、盘中、盘后的**全天候横切风控雷达**，把 **「账户保证金安全垫与持仓 Greeks 敞口 → 活动/归档委托每一笔状态跃迁 → 持仓/关注突发新闻冲击」** 实时推到眼前并分级降噪预警，杜绝保证金静默逼近强平、外部终端改单失察与突发利空漏看。

### L2 · 核心原则与 MECE 边界（定稿）
- **四大 MECE 原则（只读观测 × 流主推定时兜底 × 分级降噪自愈 × 四源不可篡改轨迹）**：
  1. **纯只读观测与零自动平仓（Read-Only Risk Radar）**：所有持仓重估、保证金缓冲、新闻监控与委托对账均为纯只读状态采集与告警投递，绝不因跌破阈值或突发利空自动触发减仓、撤单或强平。
  2. **实时流主推与定时水位对账兜底（Stream First + Periodic Reconcile）**：账户净值/持仓/PnL 与期权模型帧 Greeks（`tick 13/83` 优先防覆盖）流式常驻，辅以 60s `reqAllOpenOrders + reqExecutions` 水位对账与 `reqCompletedOrders` 归档合流，确保外部 TWS/移动端手工操作零漏账。
  3. **分级降噪与自愈消警（Tiered Denoising & Auto-Retirement）**：保证金安全垫按黄 `5%` / 橙 `2.5%` / 红 `1.25%` 分级，IB `2148` 保证金缓冲提醒脱敏去重且不误标 `api_health` 降级；实时新闻按 `S/A/B` 与 15 分钟事件指纹冷却防刷屏；瞬态农场恢复后自动退役僵尸告警。
  4. **四源不可篡改委托轨迹（4-Source Immutable Order Trace）**：合流 `order_change_log`、`draft_transitions`、`submit_log` 与 `observed_executions`，精确区分本机提交与外部终端改撤。
- **MECE 职责边界**：
  - 实时持仓/Greeks 看板、保证金安全垫预警、订单三页签状态监控与 4 源追溯、实时新闻监控播报与消息中心 → 归 **模块 4 跟踪**；
  - 发起新单、改价改量或撤单提交 → 归 **模块 3 交易**；
  - 持仓保护缺口补挂、可平量扣减平仓、展期与批次回配 → 归 **模块 5 调仓**；
  - 跨日已实现盈亏分账、TWR 净值曲线与财务总账 → 归 **模块 6 报告**。

### L3 · 核心能力（MECE 4 项）
- **`4.1` 组合净值、持仓全时段估值与期权 Greeks 敞口监控能力**：实时呈现账户净清算、权重分布、持仓跨页共享行情/技术列及模型帧 Greeks 敞口。
- **`4.2` 保证金安全垫分级预警、临期提醒与统一消息中心投递能力**：按三色阈值监控保证金与期权临期，统一汇聚成交与告警消息并按需外推。
- **`4.3` 委托全生命周期状态看板（活动/归档/成交）与 4 源变更追溯能力**：覆盖活动委托多态筛选、历史归档分块查询及每笔委托完整变更时间线。
- **`4.4` 付费/免费自动降级实时新闻雷达、多空归因与神经女声播报能力**：常驻单写入者采集降噪，提供双语对照、Gemini 情绪归因与全文分块自然女声朗读。

### L4 · WBS 功能拆解（`4.1.1`–`4.4.2`，经代码交叉核验）

| WBS 编号 | 所属能力 | 功能点 | 功能描述（仅定义做什么，不含操作步骤） | 现状与开发缺口（经代码交叉核验） |
|---|---|---|---|---|
| **4.1.1** | 持仓与净值 | 投资组合概览、占比饼图与持仓 `DeskTable` 看板 | 实时展示 USD 净清算、今日/未实现/当日已实现盈亏、持仓市值、距强平与占比饼图；持仓表支持 25 基础列（融合跨页共享行情/技术列）、4 套预设（标准/技术分析/风控/Greeks）、按标的聚合、总额取整与默认隐藏未解禁赠股（`IBKR`） | **已上线**（`ib/ibapi_portfolio.py` + `quote_display.py` + `account_cards.py` + `desk-workbench.js` + `desk-books.js`） |
| **4.1.2** | 持仓与净值 | 持仓期权模型帧 Greeks（`tick 13/83`）同源跟踪 | 在 `greeks_max_subs`（默认 12 路）预算内以模型帧（`13/83`）优先维护持仓 `Delta/Gamma/Theta/Vega/IV`，防止非模型帧或 `None` 覆盖 | **已上线**（闭环 `#21`，`ib/ibapi_session.py` + `ib/ibapi_portfolio.py`） |
| **4.1.3** | 持仓与净值 | 主图本地价格预警线与成交/挂单浮层 | 在个股主图叠加去重历史成交标记、活动挂单胶囊/远端边缘浮标及本地自定义价格触达预警提示 | **已上线**（`desk-chart-trading.js`） |
| **4.2.1** | 安全垫与消息 | 保证金安全垫三色预警、临期提醒与 `2148` 治理 | 按 `超额流动性 ÷ 净清算价值` 执行黄 `5%` / 橙 `2.5%` / 红 `1.25%` 三级告警与 `option_expiry_alert_days`（3 天）临期提醒，纳管脱敏 IB `2148` 并与 `margin:*` 去重 | **已上线**（`ib/ibapi_errors_alarms.py` + `alarm_notices.py`） |
| **4.2.2** | 安全垫与消息 | 顶栏下方分级消息中心与可选 Webhook 冲刷 | 统一汇聚成交通知（按 `execId` 家族去重）与三级语义色条告警（分类筛选 + 标的直达）；保留可选 GrokBot HTTPS Webhook 重试冲刷（`#69` 拍板暂不接 Telegram） | **已上线**（PR `#24`，`fill_notices.py` + `alarm_notices.py` + `fill-notices.js` + `grokbot.py` + `notify.py`） |
| **4.3.1** | 委托追踪 | 全生命周期订单三页签看板与 7 态 OR 筛选 | 承载活动委托（17 列 `ORD_SCHEMA` + 3 套预设 + 7 态多选胶囊）、历史归档（合并 `reqCompletedOrders` 分块预取与 CSV 导出）及当日成交明细 | **已上线**（`ib/ibapi_orders_execs.py` + `order_archive_query.py` + `desk-books.js` + `desk-books-orders.js`） |
| **4.3.2** | 委托追踪 | 委托 4 源变更追溯时间线抽屉 | 聚合 `order_change_log`、`draft_transitions`、`submit_log` 与 `observed_executions`，还原改价计数、状态跃迁与外部 TWS/App 干预 | **已上线**（`order_history_store.py` + `store_executions.py` + `desk-books-orders.js`） |
| **4.4.1** | 实时新闻 | 付费/免费降级新闻监控与 `S/A/B` 15m 指纹降噪 | 常驻单写入者按 `IBKR 原生新闻流 / Finnhub → 公开 RSS / SEC 8-K` 自动降级拉取，独立持久化 `news_alerts_state.json` 零争抢 SQLite 锁，支持静默建水位、15 分钟事件指纹折叠、`A→S` 升级与双语对照 | **已上线**（`ADR-0020`，`ib/ibapi_news.py` + `news/monitor.py` + `news/fetch.py` + `news/translate.py` + `news.js`） |
| **4.4.2** | 实时新闻 | Gemini 多空情绪归因、盯盘弹窗与全文分块神经播报 | 按需提取完整正文并输出利好/利空/中性归因，支持重要突发新闻盯盘弹窗及跨标签原子认领的全文分块自然女声朗读（Gemini `Aoede` / `edge-tts` 晓晓回退） | **已上线**（`ADR-0020` + `ADR-0021`，`news/analyze.py` + `news/article.py` + `ai_tts.py` + `news-alerts.js` + `ai-tts.js`） |

### L5 · 独立操作手册指针
- 持仓列开关、消息中心、订单三页签追溯、实时新闻播报与保证金告警面板操作见：[合天操作手册 · 5.1 持仓](合天操作手册.md#51-持仓positions默认首页跟踪--调仓主阵地)、[5.4 订单工作台](合天操作手册.md#54-统一交易总线shiftt与全生命周期订单工作台orders) 与 [5.6 新闻与系统运维](合天操作手册.md#56-新闻news与系统运维risk--status--pacing)。

---

## 7. 模块 5 · 调仓（持仓保护 / 一键平仓 / OCA / 两步期权展期 / 批次回配）

> **行业标杆依据**：对标 **IBKR TWS Close Position & Option Rollover**（在途挂单扣减、OCA 一成一撤保护组、展期裸仓防控）与机构 **PMS Tax-Lot / Specific-Lot Accounting**（全局跨日 FIFO 默认核算 + 特定开仓批次原子指定 Specific Identification），承接 [ADR-0008](adr/0008-range-pricer-v2-and-underlying-triggered-bracket.md) · [ADR-0015](adr/0015-single-symbol-flatten-bind-cancel-and-ticket-v7.md) · [ADR-0024](adr/0024-reports-history-bookkeeping-3to2-consolidation.md)。

### L1 · 业务目标（定稿）
> 围绕既有持仓的风险收敛与仓位新陈代谢，实现 **「保护缺口与超额残腿一眼看清 → 平仓自动扣在途防反手裸卖 → 期权两步成交门控防双倍敞口 → 盘后开平仓批次可按真实意图原子回配」**。

### L2 · 核心原则与 MECE 边界（定稿）
- **四大 MECE 原则（防超额裸卖 × 协同先撤后平 × 展期两步串行锁 × 批次守恒可逆）**：
  1. **防超额反手裸卖硬约束（Zero Over-Closing & Over-Coverage Alert）**：计算可平与可保护数量时必须扣减同合约反向活动单占用（同一非空 `OCA` 组仅计 `max(remaining)` 一次）；部分平仓导致存量保护单大于剩余持仓（`over_covered_qty > 0`）时显式标红告警。
  2. **单标的独立平仓先撤后平可预期（Deterministic Flatten & Bind-Cancel）**：单标的一键独立平仓支持在同一受控流程中清理同标的冲突活动单（含经人工确认绑定代撤 `clientId=0` 手工单，`ADR-0015`），防止冲突挂单与平仓单撞车。
  3. **期权展期物理两步串行锁（Two-Step Sequential Roll Lock）**：单腿期权展期严禁并发双发；强制第 1 步先平旧腿，仅当旧腿真实累计成交回报 `> 0` 后按实际成交张数解锁第 2 步开新腿，物理杜绝双倍裸仓。
  4. **批次改配全局守恒与可逆恢复（Conservation-Guaranteed Lot Re-Pairing）**：跨日开平仓默认按整户全局 FIFO 自动配对；人工手动改配必须在单事务内通过数量守恒、开仓不晚于平仓与防超配全局校验，且支持无损一键恢复 FIFO。
- **MECE 职责边界**：
  - 既有持仓保护覆盖率诊断、可平量核算、单标的平仓/OCA 保护编排、期权两步展期门控及历史开平仓批次 FIFO/手动回配 → 归 **模块 5 调仓**；
  - 新开仓参数组装、底层 `OrderModal` 摘要锁与 `trading/submit.py` 唯一报单提交 → 归 **模块 3 交易**（模块 5 一切实盘调仓均经模块 3 提交）；
  - 批次改配重算后的多归属盈亏分账与总账呈现 → 归 **模块 6 报告**。

### L3 · 核心能力（MECE 4 项）
- **`5.1` 持仓保护覆盖率实时诊断与超额挂单排雷能力**：实时计算每笔持仓的止盈/止损覆盖状态与超额挂单风险。
- **`5.2` 在途扣减一键平仓与同标的冲突挂单协同清理能力**：精确核算可平数量，支持按比例平仓与同标的冲突在途单协同清理。
- **`5.3` 持仓单/双腿 `OCA` 止盈止损与正股触发期权保护能力**：对既有持仓灵活补挂单腿或双腿二选一保护，支持多头期权正股触价条件平仓。
- **`5.4` 单腿期权两步安全展期与跨日开平仓批次原子回配能力**：提供成交门控期权展期及盘后全历史 FIFO/手动特定批次原子改配。

### L4 · WBS 功能拆解（`5.1.1`–`5.4.2`，经代码交叉核验）

| WBS 编号 | 所属能力 | 功能点 | 功能描述（仅定义做什么，不含操作步骤） | 现状与开发缺口（经代码交叉核验） |
|---|---|---|---|---|
| **5.1.1** | 保护诊断 | 持仓 7 态保护覆盖率计算与超额排雷 | 按合约匹配反向活动平仓单，精准识别 `全保护 / 仅止损 / 仅止盈 / 部分保护 / 未保护 / 超额挂单 / 未知` 7 态，同 `OCA` 组防双计，超额挂单标红直引 `#orders` 排雷 | **已上线**（`position_protection.py` + `engine_snapshot.py` + `desk-books.js`） |
| **5.2.1** | 一键平仓 | 在途扣减可平量与单标的独立平仓协同代撤 | 自动扣减同合约反向活动单计算真实可平数量（`25% / 50% / 全平`），支持单标的独立平仓协同清理同标的冲突挂单（含人工确认绑定代撤 `clientId=0` 手工单） | **已上线**（`ADR-0015`，`engine_ticket_queries.py` + `trading/flatten_max.py` + `order-ticket.js`） |
| **5.3.1** | `OCA` 保护 | 持仓单/双腿 `OCA` 与多头期权正股触价保护 | 支持对既有持仓补挂单腿（仅止盈/仅止损）或双腿 `OCA` 保护组；多头期权持仓支持开启「正股触发」条件止盈/条件止损 `LMT` 规避期权盘口虚线误触 | **已上线**（`ADR-0008`，`order_ticket.py` + `trading/conditions.py` + `order-ticket-opt.js`） |
| **5.4.1** | 展期与回配 | 单腿期权两步成交门控安全展期 | 第 1 步先平旧期权合约，实时跟踪旧腿真实累计成交张数，仅在成交 `> 0` 后按已成张数解锁第 2 步新合约开仓预览，物理防双倍裸仓 | **已上线**（`order-ticket-opt.js` + `engine_order_ticket.py`） |
| **5.4.2** | 展期与回配 | 全历史跨日 FIFO 自动配对与原子手动批次回配 | 按 `(account_key, contract_key)` 执行全局跨日 FIFO 配对（反手单按 `close_qty / open_qty` 等比拆腿分佣），支持人工指定特定开仓批次（原子防超配校验）或一键恢复默认 FIFO | **已上线**（`lot_pairing.py` + `store_ledger_reports.py` + `web/routes_ledger.py`） |

### L5 · 独立操作手册指针
- 持仓保护徽章联动、行内快捷平仓/OCA/展期与成交明细手动批次回配操作见：[合天操作手册 · 5.1 持仓](合天操作手册.md#51-持仓positions默认首页跟踪--调仓主阵地)、[5.4 统一交易总线](合天操作手册.md#54-统一交易总线shiftt与全生命周期订单工作台orders) 与 [5.5 账本归因、FIFO/手工配对与报告](合天操作手册.md#55-账本归因fifo手工配对与报告returns--bookkeeping--reports)。

---

## 8. 模块 6 · 报告（多归属分账 / 6 页签收益账本 / 独立总账明细账 / 收盘日报）

> **行业标杆依据**：对标 **GIPS（全球投资业绩标准）时间加权收益率（TWR）**、**IBKR PortfolioAnalyst & Activity Flex v3** 官方清算对账体系与标准财务分类总账/明细账（General Ledger & Sub-Ledger），承接 [ADR-0019](adr/0019-desk-ui-kit-trades-time-analytics-and-bookkeeping.md) · [ADR-0024](adr/0024-reports-history-bookkeeping-3to2-consolidation.md)。

### L1 · 业务目标（定稿）
> 以券商清算数据为唯一真值底账，实现 **「整户总账分毫不差、多人合作分账恒等透明、标的/美东时段/波段策略盈亏归因清晰、场外分润费用统一入账」** 的投后复盘与合伙对账闭环。

### L2 · 核心原则与 MECE 边界（定稿）
- **四大 MECE 原则（整户恒等分账 × 美东 USD 单一口径 × 实时 Flex 双轨追平 × 三并二高密度收敛）**：
  1. **整户 FIFO 先行与分账总账恒等铁律（Whole-Account Conservation Invariant）**：永远先在整户层按 `(account_key, contract_key)` 完成全局跨日 FIFO 配对，再按归属汇总；切换或批量改归属（含已停用历史成员零毁坏保留）绝不改变整户真实已实现总账（`sum(owners) ≡ 100% 账户合计`）。
  2. **美东交易日与 USD 折算单一口径（Unified ET Trade-Date & USD Base）**：交易日优先取 Flex 官方 `tradeDate`，实时成交按美东时区推算（周末及美东 `20:00` 后夜盘顺延至下一美股工作日）；非 USD 成交按 Flex `fxRateToBase` 统一折算 USD，全精度核算仅在展示层舍入。
  3. **盘中实时采集与盘后 Flex 官方追平双轨合流（Realtime + Flex Reconciliation）**：盘中由 `ibapi` 实时记账，每日美东 `21:30` 自动（或手动）拉取 IBKR Activity Flex v3 追平历史净值、出入金、离线成交、做空借券费、股息分红与融资利息，同源驱动收益报告与财务总账。
  4. **报告/历史/记账「三并二」高密度收敛（3-to-2 IA & `DeskTable` Unification）**：原 `#trades` 并入 `#returns?tab=fills` 成交明细页签（保留旧路由自动重定向兼容），收敛为 `#returns` 6 页签与 `#bookkeeping` 总账/明细账双工作台，全量接入 `DeskTable` 且顶部统计筛选严控 `≤ 2` 紧凑行。
- **MECE 职责边界**：
  - 6 页签收益归因、TWR 净值曲线与盈亏日历、美东最佳交易时段、命名操作报告、多归属分账、财务总账/明细账、Flex 追平与收盘日报 → 归 **模块 6 报告**；
  - 盘中实时浮动持仓盯盘与保证金预警 → 归 **模块 4 跟踪**；
  - 开平仓批次配对关系的底层规则修改动作 → 归 **模块 5 调仓**（改配后实时驱动模块 6 重算）。

### L3 · 核心能力（MECE 4 项）
- **`6.1` 整户恒等多归属分账引擎与 `ADR-0024` 六页签收益归因能力**：保障多成员分账总账恒等，并在单一 6 页签工作台内完成多维收益钻取。
- **`6.2` TWR 净值绩效、美东最佳交易时段与自定义命名操作报告能力**：剔除出入金干扰衡量真实投资回报，定位高胜率时段并支持跨日波段独立复盘。
- **`6.3` 同源标准财务总账 / 明细账与合作分润结算台账能力**：在统一财务账本中合并股票盈亏、券商息费与场外收支/分润结算，零偏差对齐收益报表。
- **`6.4` Activity Flex 官方清算追平、防注入导出与本地收盘日报能力**：定时追平券商官方底账，提供本地 Markdown 复盘日报与全站防公式注入 CSV 导出。

### L4 · WBS 功能拆解（`6.1.1`–`6.4.2`，经代码交叉核验）

| WBS 编号 | 所属能力 | 功能点 | 功能描述（仅定义做什么，不含操作步骤） | 现状与开发缺口（经代码交叉核验） |
|---|---|---|---|---|
| **6.1.1** | 分账与归因 | 整户 FIFO 多归属恒等分账与成员零毁坏治理 | 支持 `我 / 合作 / p_*` 多归属成员管理（停用成员保留历史账目，`IBKR` 赠股默认归「我」）、借券费按空头持仓归属、融资利息归「我」单列及批量改归属，严格保证 `sum(owners) ≡ 100% 账户合计` | **已上线**（`ADR-0024` v11，`trader_reports.py` + `store_owner_ledger.py` + `web/routes_traders.py` + `owner-settings.js`） |
| **6.1.2** | 分账与归因 | `#returns` 六页签收益工作台与 `DeskTable` 大一统 | 统一承载 `已实现 / 按日 / 未实现 / 个股 / 成交明细 / 时段` 6 个页签（吸收原 `#trades` 挂单级可折叠成交历史并保留旧路由自动重定向），全量复用 `DeskUI` 两行顶栏与 `DeskTable` 统一表格 | **已上线**（`ADR-0019` + `ADR-0024`，`pnl_reports.py` + `ledger.py` + `ledger.js` + `ledger-detail.js` + `ledger-schemas.js` + `trades-history.js`） |
| **6.2.1** | 绩效与时段 | TWR 净值收益曲线、回撤/夏普与每日盈亏日历 | 基于本地每日净值与出入金计算时间加权收益率（TWR）、最大回撤与夏普比率，提供 SVG 净值曲线、每日盈亏日历与「日期 → 订单 → 成交」三层钻取 | **已上线**（`analytics.py` + `pnl_reports.py` + `ledger.js`） |
| **6.2.2** | 绩效与时段 | 美东时段盈亏归因与跨日命名策略「操作报告」 | 按美东交易钟点/盘段统计最佳与高亏时段分布；支持将跨日多笔关联成交归入自定义命名操作报告独立复盘波段（删除整份报告受二次确认保护） | **已上线**（`ADR-0019`，`trade_time_analytics.py` + `ledger-time.js` + `store_ledger_reports.py`） |
| **6.3.1** | 财务记账 | 统一财务总账与明细账（`#bookkeeping`） | 总账默认纯只读折叠汇总股票已实现/未实现盈亏、资金与借券成本、股息分红、费用/收入与已分配分润（与 `#returns` 同源零偏差）；明细账支持 `+ 记一笔`、分润登记与批量改归属 | **已上线**（`ADR-0024` v11，`bookkeeping.py` + `web/routes_bookkeeping.py` + `bookkeeping.js`） |
| **6.4.1** | 清算与导出 | Activity Flex v3 自动/手动追平与凭证入库 | 每日美东 `21:30` 自动（或人工触发）执行 `SendRequest → GetStatement` 拉取官方清算报表，幂等合并净值、出入金、离线成交、借券费、股息与利息凭证 | **已上线**（`flex.py` + `engine_flex.py` + `store_flex_vouchers.py`） |
| **6.4.2** | 清算与导出 | 本地收盘 Markdown 日报与防公式注入 CSV 导出 | 美东 `16:00` 后在本地生成当日复盘 Markdown 日报（`#reports` 只读查阅，不自动外发）；全站报告、归档与记账 CSV 导出经 `safe_csv_cell` 拦截 `=+-@` 公式注入 | **已上线**（`runtime.py` + `atomic_json.py` + `web/http_helpers.py`） |
| **6.4.3** | 清算与导出 | 每一笔买卖的固定编号与离线 HTML 报告 | 已实现按平仓挂单逐单成行，每一笔有固定编号，面板、详情页和导出同号；按当前日期、归属、代码把持仓、走势、按日、个股和每一笔买卖导出成一个离线 HTML | **已上线**（`ADR-0036`，`trader_reports.py` + `templates/report_export.html`） |

### L5 · 独立操作手册指针
- 6 页签切换、多归属视角、Flex 同步、操作报告归集与独立记账步骤见：[合天操作手册 · 5.5 账本归因、FIFO/手工配对与报告](合天操作手册.md#55-账本归因fifo手工配对与报告returns--bookkeeping--reports)。

---

## 9. 支撑域 7 · 基础配置（双环境隔离 / 密钥与鉴权 / 阈值策略与热覆写词库）

> **行业标杆依据**：对标 **12-Factor App Config & Secrets Separation**（配置与机密物理分离、环境变量最高优先）、**Fail-Closed 安全默认设计** 与 **OWASP 同源 CSRF / HMAC 防重放零信任门禁**。

### L1 · 业务目标（定稿）
> 用确定性配置门禁锁死 **「机密绝不入库、少配错配一律安全回落模拟盘与零报单、通过独立 `--data-dir` + 双 `live` 门禁 + `paper` 模式代码级硬禁 Flex 强制隔离实盘 `8787` 与模拟盘 `8788` 状态库/端口与外联对账、提示词与拒单翻译免重启热生效」**。

### L2 · 核心原则与 MECE 边界（定稿）
- **四大 MECE 原则（Fail-Closed 默认安全 × 双环境隔离与部署边界 × 零明文多层鉴权 × 按目录原子热覆写）**：
  1. **Fail-Closed 默认模拟与报单开关硬解耦（Fail-Closed Paper & Env-Only Switch）**：仅当 `engine.yaml` 与环境变量同时显式声明 `live` 时才连实盘 `4001`，缺一即回落 `paper`（`4002`）；以上是老安装的规则，新安装按 Gateway 登录的账户自动识别，认不出就拒绝下单、不记账（`ADR-0038`）；加载器强制忽略 YAML `trading.enabled`（唯一软件开关仅认环境变量 `IBKR_ENGINE_TRADING_ENABLED`；没写时老安装为关、新安装为开），且拒绝 `client_id / master_client_id = 0`。
  2. **双环境数据目录与外联代码级强制隔离（Dual-Environment Isolation）**：`8787` 实盘（`restart/engine/data/` + `4001` + `clientId=71`）与 `8788` 模拟盘（`~/.ibkr-engine-paper` + `4002` + `clientId=72`）在代码层通过 `--data-dir` 与双 `live` 校验强制隔离数据库和端口，并在 **`paper` 模式代码级硬禁用 Flex 与跳过 Keychain `flex-token` 解析**（`config.py` 在 `paper` 模式下不向 `os.environ` 水合 `flex-token` 且跳过 `resolve_secret(..., "flex-token")` 强制置空 `flex_token`/`flex_query_id`；`engine_flex.py` 全面拦截自动/手动同步、本地 `flex/last.xml` 回填及 `engine.db` 持久化 `flex.*` Query ID 读取；`web/routes_traders.py` 拒绝 `paper` 模式下写入非空 Flex Query ID）。`8788` 启动脚本（`scripts/run-paper.sh`）同时辅以 `IBKR_ENGINE_LOAD_DOTENV=0`、清空继承环境变量与禁用 GrokBot URL 做双保险。
  3. **零明文机密与多层鉴权守卫（Zero-Repo Secrets & Layered Auth）**：全部 Token / API Key 仅读环境变量或 macOS Keychain（`ibkr-engine.*`），全链路自动脱敏真实账户号（如 `U2***08`）；面板支持 `Tailscale` 身份头鉴权（禁开 Funnel）或本机 `token`；全站面板 HTTP 写路由统一经 `guard_panel_write`（默认 `strict_csrf=True`）执行同源 + 无条件 CSRF 令牌强校验（标准 API 仅认 `X-CSRF-Token` 请求头，仅 3 条 `navigator.sendBeacon` 离页路由开启 `allow_body_token=True`、`/actions/*` 原生表单路由开启 `allow_form_token=True`，均无条件校验令牌匹配，并由 AST + 裸请求 CI 门禁防回流）；外部 `/assistant/v1/*` 强制 Bearer + HMAC 300s 防重放与 `60/min` 限流。
  4. **运行时配置按 `data_dir` 原子热覆写（Atomic Runtime Overrides）**：选股阈值（`screening_config.json`）、列配置与提示词/拒单翻译（`prompts_override.json`）均存于各自 `data_dir`，基于原子替换与 `mtime_ns` 缓存实现零重启热生效，升级不丢失且不污染 Git。
- **MECE 职责边界**：
  - 静态/动态配置校验、双环境隔离、密钥与脱敏、Web/Assistant 鉴权与 CSRF、术语/提示词/拒单翻译热存储、5 套护眼色板与 `#help` 规程承载 → 归 **支撑域 7 基础配置**；
  - 运行期网关连接守护、WS/SSE 推送、限流调度、SQLite WAL 存储引擎与自动升级守护 → 归 **支撑域 8 数据与系统支撑**。

### L3 · 核心能力（MECE 3 项）
- **`7.1` 双环境 Fail-Closed 配置加载与密钥安全隔离能力**：强制实盘/模拟盘开关一致性与非零 `clientId` 校验，统一通过环境变量与 Keychain 加载机密并脱敏账号。
- **`7.2` Tailscale / CSRF / HMAC 分层访问控制与写接口防伪能力**：保护本机/内网面板写接口与外部助手 API，防范跨站伪造、重放攻击与公网误暴露。
- **`7.3` 术语真源、提示词/拒单翻译热覆写与多主题视觉个性化能力**：维护全局统一名词库、运行时零重启提示词/拒单翻译覆写与单一令牌多色板主题体系。

### L4 · WBS 功能拆解（`7.1.1`–`7.3.2`，经代码交叉核验）

| WBS 编号 | 所属能力 | 功能点 | 功能描述（仅定义做什么，不含操作步骤） | 现状与开发缺口（经代码交叉核验） |
|---|---|---|---|---|
| **7.1.1** | 配置与隔离 | Fail-Closed 双环境配置校验与非零 `clientId` 守门 | 合并 `engine.yaml` 与环境变量，强制校验双 `live` 一致性、`client_id/master_client_id != 0`、忽略 YAML `trading.enabled`、在 `paper` 模式代码级硬禁 Flex/跳过 Keychain `flex-token` 并通过 `--data-dir` 隔离实盘 `8787` 与模拟盘 `8788` 状态库 | **已上线**（`config.py` + `constants.py` + `ib/readonly.py` + `engine_flex.py` + `web/routes_traders.py`；已实现 `paper` 模式跳过 Keychain `flex-token` 解析并硬禁用 Flex 自动/手动拉取、本地 `last.xml` 回填与非空 Query ID 写入） |
| **7.1.2** | 配置与隔离 | macOS Keychain / `.env` 机密加载与全链路账号脱敏 | 通过 `secrets.py` 统一加载 Gemini/Flex/Finnhub/Assistant/GrokBot 密钥（严禁入 Git），快照、告警（如 `2148`）与未译收件箱全程脱敏券商账户号 | **已上线**（`secrets.py` + `prompts_store.py` + `ib/ibapi_errors_alarms.py`） |
| **7.1.3** | 配置与隔离 | 首次配置向导与账户自动识别 | 新安装首次打开时在网页上配置 Gateway、时区、功能、对账单、密钥与推送，每步可跳过；自动识别实盘或模拟盘并分开记账 | **已上线**（`ADR-0037` + `ADR-0038`，`setup_wizard.py` + `account_ledger.py` + `setup-wizard.js`） |
| **7.1.4** | 配置与隔离 | 可选功能按需开关 | 新闻、选股、分账、AI 助手、语音、网格可单独关；关掉后入口收起、后台不跑、接口拒绝，数据保留。核心功能没有开关，下单确认和风控不看开关 | **已上线**（`ADR-0039`，`features.py`） |
| **7.2.1** | 鉴权与防伪 | Tailscale 身份门禁、Funnel 告警与全站无条件 CSRF 校验 | 提供纯 ASGI 鉴权中间件、登录限速、Tailscale Funnel 风险探测告警，以及全站面板写路由统一的 `guard_panel_write`（默认 `strict_csrf=True`）无条件 CSRF 强保护（标准 API 强验 `X-CSRF-Token` 头，3 条 `sendBeacon` 离页路由强验头或 `body_token`，`/actions/*` 表单路由强验头或 `form_token`） | **已上线**（`web/app.py` + `web/auth.py` + `web/http_helpers.py` + `web/tailscale.py` + `order_preview.py`；全站写路由已完成 `strict_csrf=True` 全量收敛并接入 AST + 裸请求防漂移 CI 门禁） |
| **7.2.2** | 鉴权与防伪 | 外部助手 `/assistant/v1/*` Bearer + HMAC 防重放网关 | 对外部受控命令接口强制校验 Bearer Token、HMAC-SHA256 签名、`300s` 防重放 Nonce 与 `60/min` 速率限制 | **已上线**（`web/routes_assistant.py` + `web/auth.py` + `store_notices_events.py`） |
| **7.3.1** | 词库与热覆写 | 全局精简名词库、提示词热覆写与拒单翻译收件箱 | 提供 `glossary.py` 单一术语真源，支持在 `#status` 零重启热覆写全局提示词与最多 50 条自定义 IBKR 拒单中文规则（附带最多 30 条脱敏未译收件箱） | **已上线**（`glossary.py` + `prompts.py` + `prompts_store.py` + `web/routes_prompts.py` + `prompts-admin.js`） |
| **7.3.2** | 词库与热覆写 | 单一设计令牌、5 套护眼主题色板与 `#help` 收敛 | 基于 `desk-tokens.css` 单一令牌真源提供 5 套色板（夜间深色 / 暖纸护眼 / 柔雾灰蓝 / 豆沙浅绿 / 纯净浅白）持久化切换，并将业务口径说明统一收敛至 `data-tip` 与 `#help` | **已上线**（`ADR-0019` + `ADR-0024`，`theme.js` + `desk-ui.js` + `desk-tokens.css`） |

### L5 · 独立操作手册指针
- 双环境隔离启动命令、配置文件路径与 Keychain 密钥规范见：[合天操作手册 · 2.2 双环境硬隔离规范](合天操作手册.md#22-双环境硬隔离规范8787-实盘只读-vs-8788-模拟试单) 与 [6.2 配置文件与密钥安全规范](合天操作手册.md#62-配置文件与密钥安全规范)。

---

## 10. 支撑域 8 · 数据与系统支撑（网关防死锁 / 只读 WS 总线 / 双层限流 / 自动升级与持久化）

> **行业标杆依据**：对标券商网关高可用接入工程实践（**L7 应用层假死探针、双层令牌桶 Pacing、按视口引用计数租约、排空闸门热快进升级与冷启动崩溃自动回滚**），承接 [ADR-0001](adr/0001-local-engine-and-ib-gateway-runtime.md) · [ADR-0010](adr/0010-us-equity-23x5-and-api-contract-watchdog.md)–[ADR-0013](adr/0013-option-catalog-viewport-diff-stream-and-pacer-ledger.md) · [ADR-0018](adr/0018-auto-upgrade-drain-gate-and-rollback-guard.md) · [ADR-0023](adr/0023-ai-local-voice-wake-word.md) · [ADR-0025](adr/0025-declarative-ui-control-registry-and-drift-gates.md)。

### L1 · 业务目标（定稿）
> 在单台 Mac 本机常驻形态下，面对 **IB Gateway 断线/周末维护/L7 假死、多标签页高频切票与代码热更新** 时，始终做到 **「不超限被踢、不死锁假活、不丢成交底账、提交/预览或过渡态委托绝不中断重启、启动崩溃自动回滚」**。

### L2 · 核心原则与 MECE 边界（定稿）
- **四大 MECE 原则（只读会话防死锁 × 双层限流与租约账本 × 只读推送与 WAL 原子落盘 × 排空升级崩溃回滚）**：
  1. **只读会话白名单封死与防死锁四层加固（Read-Only Allowlist & Anti-Deadlock）**：常驻 `ibapi_session.py` 受 `allowlist.py` 物理封死 `placeOrder`；通过回调锁解耦、L7 握手假死探针熔断（`gateway_freeze.py`）、北美日切/周六维护窗退避（`maintenance.py`）与活跃时段 `0-Tick` 断流自愈（`api_health.py`）消除假活死锁。
  2. **双层出站限流与 95 线原子行情账本（Dual-Bucket Pacer & Line Ledger）**：严格卡住每秒 `40 条` 总出站硬顶（新开行情预留 5 条余量，上限 `35/s`）与每分钟 `360 条` 新开行情保险丝；退订与心跳**仅豁免每分钟新开行情预算**，仍受每秒 `40 条` 硬顶约束（高负载每秒耗尽时退订直接返回 `False` 交调用方重试，非节流核心请求短暂 `sleep ≤ 1s` 等待窗口恢复后复核）；多标签页按租约与视口差分订阅，离页自动释放零泄漏。
  3. **只读推送总线与 SQLite WAL 短事务持久化（Read-Only WS/SSE & WAL Persistence）**：面板采用 `/api/ws/panel` 只读 WebSocket 长连接主通道（防 Ping 饥饿 + SSE/快照兜底），物理不承载任何写交易；`engine.db` 启用 SQLite WAL 串行短事务与高频复合索引，所有 JSON 状态经 `atomic_json.py` `fsync + os.replace` 原子写盘。
  4. **交易排空闸门与冷启动崩溃自动回滚（Drain-Gated Upgrade & Crash Rollback）**：自动/手动快进升级前必须在离体临时工作树通过子进程 `import` 预检，并在 503 排空闸门下校验 4 项服务端交易空闲真值（① 无执行中草稿互斥锁 `has_inflight_draft_actions()`；② 无未关闭下单预览 `_order_previews.has_active()`；③ 无活跃改撤预览或挂起回报指令 `_order_action_previews.has_active_or_pending()`；④ 无处于 `PendingSubmit / PendingCancel / ApiPending` 三种过渡中间态的委托；普通已托管挂单如 `Submitted / PreSubmitted` 不阻断重启）；新进程冷启动若崩溃则自动 `git reset --keep` 回滚，绝不触碰 `data/*.db` 与 `.env`。
- **MECE 职责边界**：
  - `ibapi` 会话守护、24/7 时段与协议自愈、双层限流与行情线账本、WS/SSE 推送集线器、SQLite WAL、自动升级、本机 `launchd` 多守护与仓库防漂移门禁 → 归 **支撑域 8 数据与系统支撑**；
  - 静态配置、密钥、鉴权规则与主题词库 → 归 **支撑域 7 基础配置**；
  - 上层选股打分、K 线指标、期权定价与 FIFO 分账业务逻辑 → 归 **模块 1–6 对应业务域**。

### L3 · 核心能力（MECE 4 项）
- **`8.1` IB Gateway 防死锁会话守护、24/7 时段与 API 契约漂移自愈能力**：隔离非只读调用、探活熔断 L7 假死、统一美股 24/7 盘段（含周末，`ADR-0035`）并持续纳管/自愈 API 异常码。
- **`8.2` `40/s · 360/m` 双层令牌桶限流与多标签页视口行情租约治理能力**：严控出站节奏与 95 线并发配额，保障多标签切票与期权链视口差分流零泄漏。
- **`8.3` 只读 WebSocket/SSE 实时推送集线器与 SQLite WAL 原子持久化能力**：提供高吞吐只读增量推送、30 表 WAL 短事务存储与原子 JSON 持久化底座。
- **`8.4` 交易排空自动快进升级、版本单一真源与 `launchd` 多守护运维能力**：贯通 `VERSION` 版本真源、安全热升级自动回滚、本机多守护进程与工程防漂移门禁。

### L4 · WBS 功能拆解（`8.1.1`–`8.4.2`，经代码交叉核验）

| WBS 编号 | 所属能力 | 功能点 | 功能描述（仅定义做什么，不含操作步骤） | 现状与开发缺口（经代码交叉核验） |
|---|---|---|---|---|
| **8.1.1** | 网关与自愈 | `ibapi` 只读白名单会话、L7 假死熔断与维护窗退避 | 运行时 `allowlist.py` 硬拦截非只读调用，具备指数退避重连、北美日切/周六 2FA 维护窗识别及 TCP 通但 API 握手无响应的 L7 假死探针与无阻塞留证 | **已上线**（`ADR-0001` + `ADR-0011`，`ib/ibapi_session.py` + `ib/allowlist.py` + `ib/gateway_freeze.py` + `ib/maintenance.py`） |
| **8.1.2** | 网关与自愈 | 美股 `24/7` 时段、Form-T 异价过滤与 API 契约自愈 | 统一 `SMART` 单轨盘段计算（工作日 `23×5` 加周末 `24/7`，`ADR-0035`），过滤盘外 `FINRA/ADF` Form-T 偏离 NBBO 异价污染；实时嗅探 `serverVersion`、纳管良性/已知错误码（`165/2104-2119/2148/2150/2151/10326` 等，现网 `unknown_code_count: 0`）并自动退役恢复后的 `farm-down-*` 与过时断流告警 | **已上线**（`ADR-0010` + PR `#28`–`#29`/`#93`，`us_session.py` + `api_health.py` + `ib/ibapi_errors_alarms.py` + `web/routes_diagnostics.py`） |
| **8.2.1** | 限流与租约 | `40/s · 360/m` 双层令牌桶限流与错码退避 | 限制全局出站 `≤ 40/s`（新开行情上限 `35/s` 留余量）、新开行情订阅 `≤ 360/m`（退订与心跳仅豁免分钟预算，每秒满载时退订返 `False` 重试、非节流请求短暂等待 `≤ 1s`），对 `162`/`10190` 自动退避并在 `#pacing` 可视化 | **已上线**（`ADR-0011` + `ADR-0013` + PR `#29`，`ib/pacing.py` + `ib/detail_feed.py`） |
| **8.2.2** | 限流与租约 | 多标签页租约隔离、95 线原子账本与视口差分流 | 按标签页租约与 95 线并发配额管理选股、个股详情与两阶段期权链中心 16 档视口差分订阅，切页或 `pagehide` 自动释放防止僵尸流泄漏 | **已上线**（`ADR-0011` + `ADR-0013`，`ib/ibapi_options_pool.py` + `ib/option_catalog.py` + `engine_option_chain.py` + `page-lifecycle.js`） |
| **8.3.1** | 推送与存储 | 面板只读 WebSocket 主通道与 SSE 平滑兜底 | 通过 `/api/ws/panel` 增量推送快照、视口期权与状态事件，消除 Ping 饥饿与停机协程泄漏，断连平滑降级至 SSE/HTTP 快照 | **已上线**（`ADR-0012` + PR `#28`，`web/ws_panel.py` + `web/push.py` + `panel-live.js`） |
| **8.3.2** | 推送与存储 | SQLite WAL 34 表渐进迁移、复合索引与原子 JSON | 通过 `db.py` 管理 `engine.db` 34 张表渐进迁移（含 PR `#96` 4 组账本高频复合索引），全部本地 JSON 状态经 `atomic_json.py` 同目录临时文件 `fsync + os.replace` 原子写盘 | **已上线**（`db.py` + `state_machine.py` + `store_*.py` + `atomic_json.py`） |
| **8.4.1** | 升级与运维 | 单一版本真源与双时机排空快进升级/崩溃回滚 | 以根目录 `VERSION` 驱动 `/healthz`、`/api/version`、底栏徽标与 `#status` 更新日志；`auto_updater.py` 执行离体 `import` 预检、503 排空闸门与冷启动崩溃 `git reset --keep` 自动回滚 | **已上线**（`ADR-0018`，`version_info.py` + `auto_updater.py` + `scripts/release.py` + `auto-update.js`） |
| **8.4.2** | 升级与运维 | 本机 `launchd` 多守护与全仓防漂移工程门禁 | 提供主引擎 `com.fengge.ibkr-engine`（`8787`）、本机唤醒/ASR `com.fengge.ibkr-local-stt`（`18081`）常驻守护与 `18082` 按需意图服务；仓库内置 `code_index.py` 零漂移、零循环依赖、单向行数棘轮与 `audit_ai_ui_coverage.py --check/--e2e` 守门 | **已上线**（`ADR-0001` + `ADR-0017` + `ADR-0023` + `ADR-0025` + PR `#95`–`#99`） |
| **8.4.3** | 升级与运维 | Mac 安装包、页面升级与备份恢复 | 双击安装、自带 Python；页面上升级先备份再试运行，不行自动退回；每天自动备份，可手动备份、恢复和换电脑 | **已上线**（`ADR-0040`，`packaged/` + `scripts/build_mac_package.py`） |
| **8.4.4** | 升级与运维 | 面板内反馈 | 顶栏「反馈」把建议或问题带到 GitHub 新建 Issue 页，由本人登录提交；不存令牌，像账户号的内容会先拦下 | **已上线**（`feedback.js` + `templates/feedback_box.html`） |

### L5 · 独立操作手册指针
- 系统状态、出站节奏监控、`launchd` 启停重启命令与常见报错 FAQ 见：[合天操作手册 · 5.6 新闻与系统运维](合天操作手册.md#56-新闻news与系统运维risk--status--pacing) 与 [六、日常运维命令、密钥管理与故障排查](合天操作手册.md#六日常运维命令密钥管理与故障排查faq)。

---

## 11. 全模块代码交叉对账与查漏补缺结论（`v1.28.0` 核验，`v1.34.0` 增补）

> 2026-12-27 增补到 `v1.34.0`：新增 `6.4.3`、`7.1.3`、`7.1.4`、`8.4.3`、`8.4.4` 五个功能点，并改正报告页签数、时段和账户识别的说法。下面是 2026-12-13 那次逐条核验的原始记录，数字停在当时；最新规模数字看 `.agents/CODE_MAP.md`。

2026-12-13 对照 `v1.28.0` 现网代码库（**179 个 Python 业务模块、71 个前端静态 JS、167 条 HTTP/WS 路由、30 张 SQLite 表、`ADR-0001`–`ADR-0025`**）完成全系统 8 大模块 + AI 横切层逐条交叉核验，结论如下：

1. **全量规格与代码覆盖闭环**：8 大模块 + AI 横切层共 **35 项 L3 核心能力、72 项 L4 WBS 功能点** 均已在现网代码与测试中有唯一明确落点，未发现未登记的孤儿核心业务模块；原识别的 **`paper` 模式代码级 Flex 隔离缺口** 与 **`7.2.1` 写路由 `strict_csrf` 校验分层差异** 均已全量修复闭环，当前全模块已知代码差异项已清零。
2. **本次对账已同步校准的活文档漂移**：
   - **选股看板列数**：由旧口径 `34 列` / `43 列` 校准为 **`52 列`**（`desk-picks-data.js` 48 基础列含状态自适应技术分析 5 列 + `desk-workbench.js` 4 跨页持仓共享列）；
   - **持仓看板预设**：由旧口径 `3 套预设` 校准为 **`25 基础持仓列（融合跨页共享行情/技术列）+ 4 套预设`**（补齐「技术分析」预设）；
   - **SEC 结构化档案与报单/模拟盘手册口径**：在 `2.3.2` 补注 `stock_dossiers.json` 覆盖 **47 只**核心标的，并同步在 `合天操作手册.md` 校准 6 类报单写路径凭证分治与 `8788` 模拟盘 Flex 部署隔离边界。
3. **单一待办与搁置真源指针**：所有动态待开盘实测项（独立 `8788` 模拟盘接 `4002` Paper Gateway 复测 `#orders` 改撤与 `whatIf` 两位小数、MacBook 外放 Live 通话回声抽检）、待人工填参激活项（`3.2.3` / `#18` `order_rules.yaml` 禁用模板）及明确暂缓/搁置项（`ADR-0025` 三期、`#69`、`#32`、`#97`）统一以 [../TODO.md](../TODO.md) 为唯一追踪真源，本规格书不再重复维护第二份动态待办台账。
