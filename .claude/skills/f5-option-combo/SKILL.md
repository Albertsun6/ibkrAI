---
name: f5-option-combo
description: 多腿期权组合分析与起草（F5）。给一个美股标的、方向观点、期限和可接受最大亏损，用 IBKR 实时链生成 3 到 4 个具体候选（垂直价差、跨式、宽跨、蝶式、铁鹰、日历），每个给出净权利金、最大盈亏、盈亏平衡、各腿真实 bid/ask 与 IV；用户选定后起草 OPT–OPT 组合指令进 IBKR 待审批，并回读票据核对。触发："做个价差" / "TSLA 想做个组合" / "帮我看看铁鹰" / "起草一个期权组合" / "/f5-option-combo XXX"。仅随问面使用，routine 不得调用。
---

# F5 多腿期权组合分析与起草

## 适用与边界

- **只在随问面用**（人在场）。routine 的结构门已把 `create_order_instruction` 与 `get_combo_identifier` 之外的写工具移除；本 skill 的起草步骤必须有人当场确认。
- 只做**同标的、2 到 4 条期权腿、美股 OPT**。`get_combo_identifier` 明确不支持 FOP、FUT、STK 腿与混合类型。
- **不给推荐**。列候选、列数字、列风险，由用户选。可以说"这个结构在什么条件下赚什么条件下亏"，不能说"建议选哪个"。
- 保证金：connector 没有 what-if 接口，**任何保证金数字都只能标「估算」或「未知」**。定义风险的结构可以用最大亏损近似占用；未定义风险的结构（卖跨、卖宽跨、裸腿）**必须写「保证金未知，需在 TWS 自行确认」**。

## 输入

问清四件事再动手，缺一不可：

| 项 | 说明 | 缺失时 |
|---|---|---|
| 标的 | 美股 ticker | 必问 |
| 观点 | 看涨 / 看跌 / 中性盘整 / 波动率上升 / 波动率下降 | 必问 |
| 期限 | 目标 DTE 或到期日 | 默认取最近的两个 regular 月度 |
| 可接受最大亏损 | 美元金额 | 必问。用来定张数与行权价宽度 |

另外自动查：账户里该标的已有的股票与期权持仓（影响是否构成备兑、是否会叠成裸腿）。

## 步骤

### 1. 账户与标的
1. `get_account_summary`（净值、可用资金、超额流动性）。
2. `get_account_positions`，筛出该标的的股票与期权持仓，按仓库 CLAUDE.md 的规则解析期权描述串。
3. `search_contracts(query=ticker)`，取 symbol 精确匹配、sections 含 OPT 的美国主上市行的 `underlying_contract_id`。
4. `get_price_snapshot`，字段 `["last","bid_ask","top_status","implied_vol_underlying","implied_volatility_percentile","historical_vol","volume","underlying_today_option_volume"]`。

**行情状态不是 REALTIME 时，在输出顶部写明，并说明报价可能不可成交。**

### 2. 选到期
`get_option_parameters(underlying_contract_id)`，按目标 DTE 选 1 到 2 个到期：
- 优先 `regular: true` 的月度；
- 同一日期有多个 `trading_class` 时选标准的（如 `TSLA` 而非 `2TSLA`）；
- DTE < 3 的一律不选，除非用户明确要求。

### 3. 取链与腿报价
1. `get_option_data(expiration_id, min_strike, max_strike)`，范围 = 现价 ×(1 ± 10%)。
2. 只在 5 美元网格上取腿（链里有 2.5 的中间档时跳过），候选结构围绕现价上下各 3 到 4 档。
3. 对**实际要用到的每一条腿**调 `get_price_snapshot`，字段 `["bid_ask","last","implied_vol","option_open_interest","option_volume"]`。
4. **调用量上限 30 次快照**。超了就缩窄行权价范围或减少候选数量，并在输出里写明缩减了什么。

### 4. 生成候选

按观点选结构，一次给 **3 到 4 个**，不要给十几个：

| 观点 | 候选结构 |
|---|---|
| 看涨 | 牛市看涨价差（借记）、牛市看跌价差（贷记） |
| 看跌 | 熊市看跌价差（借记）、熊市看涨价差（贷记） |
| 中性盘整 | 铁鹰、蝶式、卖跨（未定义风险） |
| 波动率上升 | 买跨、买宽跨、日历 |
| 波动率下降 | 铁鹰、卖宽跨（未定义风险） |

**张数由可接受最大亏损反推**：张数 = floor(可接受最大亏损 ÷ 单组最大亏损)。算出 0 就说明这个结构在这个亏损上限下做不了，如实说明并给更窄的行权价宽度重算。

### 5. 定价与盈亏公式（逐字照用，不要心算）

报价约定：**自然成交价**（最保守）= 买腿用 ask，卖腿用 bid；**中值参考价** = 各腿 (bid+ask)/2 的净值。两个都给，起草时默认用中值，由用户确认最终限价。乘数一律 100，非标合约先核实。

设乘数 M = 100。

**牛市看涨价差**（买 K1 call、卖 K2 call，K1 < K2）
- 净借记 D = ask(C,K1) − bid(C,K2)
- 最大盈利 = (K2 − K1)×M − D×M
- 最大亏损 = D×M
- 盈亏平衡 = K1 + D

**熊市看涨价差**（卖 K1 call、买 K2 call，K1 < K2）
- 净贷记 C = bid(C,K1) − ask(C,K2)
- 最大盈利 = C×M
- 最大亏损 = (K2 − K1)×M − C×M
- 盈亏平衡 = K1 + C

**牛市看跌价差**（卖 K2 put、买 K1 put，K1 < K2）
- 净贷记 C = bid(P,K2) − ask(P,K1)
- 最大盈利 = C×M
- 最大亏损 = (K2 − K1)×M − C×M
- 盈亏平衡 = K2 − C

**熊市看跌价差**（买 K2 put、卖 K1 put，K1 < K2）
- 净借记 D = ask(P,K2) − bid(P,K1)
- 最大盈利 = (K2 − K1)×M − D×M
- 最大亏损 = D×M
- 盈亏平衡 = K2 − D

**买跨**（同一 K 买 call 与 put）
- 净借记 D = ask(C,K) + ask(P,K)
- 最大亏损 = D×M（标的恰好收在 K）
- 上行盈利无上限；下行最大盈利 = (K − D)×M
- 盈亏平衡 = K + D 与 K − D

**买宽跨**（买 call K2、买 put K1，K1 < K2）
- 净借记 D = ask(C,K2) + ask(P,K1)
- 最大亏损 = D×M
- 盈亏平衡 = K2 + D 与 K1 − D

**卖跨 / 卖宽跨**（方向相反，收净贷记）
- 最大盈利 = C×M
- **最大亏损：上行无上限，下行至标的归零。必须原样写出「未定义风险」，并写明保证金未知。**
- 盈亏平衡同上，符号相反

**铁鹰**（卖 put K2、买 put K1、卖 call K3、买 call K4，K1<K2<K3<K4）
- 净贷记 C = [bid(P,K2) − ask(P,K1)] + [bid(C,K3) − ask(C,K4)]
- 最大盈利 = C×M
- 最大亏损 = max(K2−K1, K4−K3)×M − C×M
- 盈亏平衡 = K2 − C 与 K3 + C

**多头蝶式**（买 K1、卖 2×K2、买 K3，等距，同为 call 或同为 put）
- 净借记 D = ask(K1) − 2×bid(K2) + ask(K3)
- 最大盈利 = (K2 − K1)×M − D×M
- 最大亏损 = D×M
- 盈亏平衡 = K1 + D 与 K3 − D

**日历**（同行权价，近月卖、远月买）
- 净借记 D = ask(远月) − bid(近月)
- 最大亏损 = D×M
- **最大盈利没有封闭公式**（取决于近月到期时远月的隐含波动率）。只给净借记、两腿 IV 与 IV 差，明确写「最大盈利不可用公式计算」。

### 6. 自检（必做，不通过不许输出）

对每个定义风险的候选逐条验算，任一条不成立就回到第 5 步重算：

1. **恒等式**：垂直价差与蝶式满足 `最大盈利 + 最大亏损 = 行权价宽度 × M`；铁鹰满足 `最大盈利 + 最大亏损 = 较宽一侧的宽度 × M`。
2. **符号**：借记结构的净权利金为正且等于最大亏损除以 M；贷记结构的净权利金为正且等于最大盈利除以 M。
3. **盈亏平衡在两个行权价之间**（价差与蝶式），或在外侧短腿之外（铁鹰）。
4. **每条腿的 bid < ask**，且 bid > 0；出现 bid = 0 的腿，标注「无买盘，成交与平仓都可能困难」。
5. **张数 × 单组最大亏损 ≤ 用户给的可接受最大亏损**。

### 7. 输出

```
# 期权组合候选 · TICKER · YYYY-MM-DD HH:MM ET
数据时间 | 行情状态 | 观点 | 目标 DTE | 可接受最大亏损 | 失败调用

## 标的
现价 / bid-ask / 当日% / IV / HV / IV 百分位 52w / 今日期权成交量

## 本账户该标的持仓
（无则写"无"。有则列出，并说明本次候选是否与其叠加、是否构成备兑或裸腿）

## 候选
### 候选 1 · <结构名> · <到期> · DTE n
| 腿 | 方向 | 行权 | C/P | bid | ask | IV | OI |
净借记/贷记：自然 x.xx / 中值 x.xx
最大盈利 / 最大亏损 / 盈亏平衡 / 张数 / 本组合计最大亏损
保证金：估算 xxx（定义风险）或「未知，需在 TWS 确认」
赚在哪：<条件句>　亏在哪：<条件句>

### 候选 2 …

## 自检
第 6 节五条逐条的验算结果（数值，不是"通过"两个字）

## 说明
调用量、缩减了什么、DELAYED 或无买盘的腿、非标乘数
```

**不写"建议选哪个"。** 用户问的话，只能把各候选在同一维度上并排比较（如同样最大亏损下的最大盈利、盈亏平衡距现价多远），让差异自己说话。

### 8. 起草（只在用户明确选定后）

1. 用户说出选哪个候选、几张、限价多少。**限价必须由用户说出具体数字**，不能用"就按你给的中值"。
2. `get_combo_identifier(legs)`：每条腿 `contract_id_ex` 取自 `get_option_data` 的 `call_contract_id_ex` / `put_contract_id_ex`，**原样传**；`size` 正数为买、负数为卖，比例照结构（蝶式中间腿是 ∓2）。
3. **核对返回**：把返回的 `description` 与 `strategy_name` 原样念给用户，确认与他选的结构一致。不一致就停下，不要起草。
4. `create_order_instruction`：`contract_id_ex` 用组合返回的那个，`order_type: "LIMIT"`，`limit_price` 用户给的数字，`quantity` 张数，`side` 与 `time_in_force` 向用户确认后填。
   - 组合的 BUY / SELL 与限价符号约定不可臆断。把即将提交的完整参数原样列给用户看，确认后再调。
5. **回读票据**：起草后立即 `get_order_instructions`，把新建那条的 `symbol`、`side`、`quantity`、`order_type`、`limit_price`、`tif`、`expiration` 原样列出，与用户的意图逐字段对照。**不一致就当场说明，并提示用户在 IBKR 里 Reject。**
6. 提醒三句：草稿不是订单，要在 IBKR 的 AI Instructions 页人工提交；草稿 7 天后过期；超过 24 小时没处理的草稿按仓库规矩一律 Reject。

## 已知数据行为

- 期权链只给结构，价格要逐合约取快照；盘前盘后 `last.is_close=true`、`option-volume` 为 0，但 bid/ask 仍有。
- 同一行权价的 call 与 put 返回**相同**的 `implied-vol`（连接器按行权价给 IV），OI 分列在 `callInterest` / `putInterest`。
- `get_combo_identifier` 只接受 OPT 腿；返回的 `contract_id_ex` 直接传给 `create_order_instruction`。
- connector 无保证金 what-if，也无逐腿希腊字母。
