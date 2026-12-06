# IB Gateway 下单接口清单（TWS API 为主，Client Portal Web API 为辅）

> 更新时间：2026-10-04 17:10（香港时间 HKT）
> 范围：通过 IB Gateway 下单的全部方式。合天在 `Albertsun6/ibkrAI restart/engine/`，用 ib_insync / ib_async，client_id 71，目前**只读**。
> 来源规则：**只用 IBKR 官方文档**（interactivebrokers.com/docs、interactivebrokers.com(.hk) 官网、interactivebrokers.github.io 旧版 TWS API 文档）。每行附官方链接；官方没写的统一标「未在官方文档找到」。
> 本次只做调研，**没有下单、没有预览、没有改单，也没有动过任何 IBKR 账户**。
> 徽章含义：【原生支持】= IBKR 服务器或 TWS/Gateway 端自带；【需自行实现】= 要由合天拼装或监听；【不支持】= 官方明确不行；【未在官方文档找到】= 官方文档没写。

## 目录

1. 组合单与条件单能力（峰哥最关心）
2. 支持的订单类型及参数
3. 下单调用流程：preview（whatIf）/ place / modify / cancel
4. 错误与警告的返回方式（含常见错误码表）
5. 账户类型限制
6. 和我们 9 条挂单规则的对应
7. 需要峰哥拍板的问题
8. Client Portal Web API 接口的差异
9. 成交回报时效性
10. 实时行情推送

---

## 1. 组合单与条件单能力（峰哥最关心）

**一句话**：OCO、括号单、条件单、BAG 多腿单在 TWS API 里都是 IBKR 原生能力，不用我们自己拼。只有「**指定某一张单**成交后再下另一张单」这种精确联动，官方没有通用的原生机制，要靠合天监听 execDetails / orderStatus 自己实现。另外有个关键限制：**Smart 路由的组合单不支持 whatIf 预览**，和我们「每单先预览」的规则冲突。

### 1.1 OCO（官方称 OCA，One-Cancels-All）

| 项目 | 结论 | 官方说明（摘要） | 官方链接 |
|---|---|---|---|
| OCO / OCA 本身 | 【原生支持】 | 同一组订单设置相同的 `ocaGroup` 字符串，其中一张成交后，组内其他订单按 `ocaType` 处理。不用我们用 orderRef 自己拼。 | [One-Cancels-All](https://www.interactivebrokers.com/docs/general/order-types/complex-orders/one-cancels-all.md) |
| ocaType = 1 | 【原生支持】 | Cancel all remaining orders **with block**：撤掉其余订单，带超额成交保护（组内同一时间只把一张单送到交易所）。 | [OCA Types](https://www.interactivebrokers.com/docs/general/order-types/complex-orders/oca-types.md) / [Order 字段](https://www.interactivebrokers.com/docs/tws-api/ref/order.md) |
| ocaType = 2 | 【原生支持】 | Remaining orders are proportionately reduced in size **with block**：其余订单按比例减量，带保护。 | [OCA Types](https://www.interactivebrokers.com/docs/general/order-types/complex-orders/oca-types.md) |
| ocaType = 3 | 【原生支持】 | Remaining orders are proportionately reduced in size **with no block**：按比例减量，不带保护，可能超额成交。 | [OCA Types](https://www.interactivebrokers.com/docs/general/order-types/complex-orders/oca-types.md) |
| 在哪一端执行 | 【原生支持】 | 由 IBKR 系统自动处理；官方原话是自动流程，**不保证**撤单或改单一定先于成交到达交易所。部分成交时会重新平衡组内数量。一个组内不能混用多种 ocaType。 | [OCA 订单页](https://www.interactivebrokers.com/en/trading/orders/oca.php) |
| 平台 | 【原生支持】 | 官网标「TWS Only」。TWS API 的规则是：TWS 有的功能 API 才有，API 走的就是 TWS/Gateway 的能力。 | [OCA 订单页](https://www.interactivebrokers.com/en/trading/orders/oca.php) / [TWS API 限制](https://www.interactivebrokers.com/docs/tws-api/doc/notes-limitations/tws-api-limitations.md) |
| OCA 组下单后能否改组 | 【不支持】 | 错误 10324–10327：OCA 组相关错误，下单后不允许修改 OCA 组。 | [错误码](https://www.interactivebrokers.com/docs/tws-api/doc/error-handling/error-codes.md) |
| Smart 组合单加入 OCA | 【不支持】 | 错误 356：smart-combo 不支持 OCA；错误 359：组合单只支持「按成交减量、不带保护」的 OCA（即 type 3）。 | [错误码](https://www.interactivebrokers.com/docs/tws-api/doc/error-handling/error-codes.md) |

### 1.2 括号单（Bracket）

| 项目 | 结论 | 官方说明（摘要） | 官方链接 |
|---|---|---|---|
| 括号单本身 | 【原生支持】 | 一张主单加两张子单（止盈和止损），子单的 `parentId` 设为主单的 orderId。 | [Bracket Orders](https://www.interactivebrokers.com/docs/general/order-types/complex-orders/bracket-orders.md) |
| transmit 顺序 | 【原生支持】 | 主单和止盈单设 `transmit=False`，最后一张（止损）设 `transmit=True`，一次性把整组发出去；这样可以避免先发的单在整组到位前就成交。 | [Bracket Orders](https://www.interactivebrokers.com/docs/general/order-types/complex-orders/bracket-orders.md) / [Order.transmit](https://www.interactivebrokers.com/docs/tws-api/ref/order.md) |
| 子单什么时候生效 | 【原生支持】 | 官网示例：主单成交后，"Your two Sell orders now enter the market"，也就是两张子单此时才进入市场。 | [Bracket 订单页](https://www.interactivebrokers.com/en/trading/orders/bracket.php) |
| 两张子单互撤 | 【原生支持】 | 官网示例：一张子单成交后，另一张被撤销（两张子单之间是 OCA 关系）。 | [Bracket 订单页](https://www.interactivebrokers.com/en/trading/orders/bracket.php) |
| 子单数量 | 【原生支持】 | "order quantity for the high and low side bracket orders matches the original order quantity"：子单数量等于主单数量。 | [Bracket 订单页](https://www.interactivebrokers.com/en/trading/orders/bracket.php) |
| 主单部分成交时子单的数量联动 | 【未在官方文档找到】 | 官方只写了子单数量等于主单数量，主单部分成交时子单怎么处理没有明文。需要先在 paper 账户实测。 | [Bracket 订单页](https://www.interactivebrokers.com/en/trading/orders/bracket.php) |
| 止损腿能否用 STP LMT | 【未在官方文档找到】（明文） | 官方 API 示例的止损腿用的是 `STP`。文档没有禁止 STP LMT，但也没有给出 STP LMT 止损腿的示例。建议 paper 实测。另一个相关点：错误 328 说追踪止损只能附加在 LMT 或 STP LMT 上。 | [Bracket Orders](https://www.interactivebrokers.com/docs/general/order-types/complex-orders/bracket-orders.md) / [错误码](https://www.interactivebrokers.com/docs/tws-api/doc/error-handling/error-codes.md) |
| 子单缺主单 | 提示 | 错误 10006：找不到主单。官方建议发子单前暂停不超过 50 ms。 | [错误码](https://www.interactivebrokers.com/docs/tws-api/doc/error-handling/error-codes.md) |
| parentId 能否改单时修改 | 【不支持】 | 错误 10341：Parent order id cannot be modified。 | [错误码](https://www.interactivebrokers.com/docs/tws-api/doc/error-handling/error-codes.md) |
| 撤子单是否连带撤主单 | 【原生支持】（可选） | `autoCancelParent`：子单被撤时撤销主单。 | [Order 字段](https://www.interactivebrokers.com/docs/tws-api/ref/order.md) |
| 用预设模板附加止盈止损 | 【原生支持】 | `ptOrderType="PRESET"` / `slOrderType="PRESET"`，按 TWS 预设自动附加。 | [Adding a Profit Taker and Stop Loss](https://www.interactivebrokers.com/docs/tws-api/doc/orders/place-order/adding-a-profit-taker-and-stop-loss.md) |

### 1.3 Contingent / 序列单（A 成交后再挂 B）

| 场景 | 结论 | 官方说明（摘要） | 官方链接 |
|---|---|---|---|
| 附加单（parentId）：主单成交后子单才提交 | 【原生支持】 | `parentId` 用于括号单和自动追踪止损。旧版文档的 Hedging 页写明 "child order is submitted only on execution of the parent"，即主单成交后才提交子单。 | [Order.parentId](https://www.interactivebrokers.com/docs/tws-api/ref/order.md) / [Hedging（旧版）](https://interactivebrokers.github.io/tws-api/hedging.html) |
| 附加单是否支持任意合约、任意方向的「A→B」 | 【未在官方文档找到】 | 官方只覆盖括号单、追踪止损、对冲（Hedge）这几种附加单场景，没说任意组合都可以。 | [Hedging（旧版）](https://interactivebrokers.github.io/tws-api/hedging.html) |
| Execution Condition：账户里「另一张单成交」时触发 | 【原生支持】（粒度粗） | "triggers an order whenever another order on your account has executed"。只能按 symbol / exchange / secType 过滤，**不能指定某一张 orderId**。按 orderId 不行这一点是我们根据字段推断的，官方没有明说。 | [Execution Conditions](https://www.interactivebrokers.com/docs/general/order-types/order-conditioning/execution-conditions.md) |
| 精确的「订单 A 成交后自动下订单 B」 | 【需自行实现】 | 合天监听 `execDetails` / `orderStatus(filled)` 再自己下单；也可以改用括号单或附加单实现。 | [Placing Orders（回调）](https://www.interactivebrokers.com/docs/tws-api/doc/quick-start/placing-orders.md) |
| Deactivate：订单保存在 IBKR 但先不提交 | 【原生支持】 | `deactivate`：订单存在 IBKR 但不提交（和 transmit=False 不同，后者退出登录就消失）。 | [Order 字段](https://www.interactivebrokers.com/docs/tws-api/ref/order.md) |

### 1.4 条件单（Order Conditions）

| 项目 | 结论 | 官方说明（摘要） | 官方链接 |
|---|---|---|---|
| 6 种条件 | 【原生支持】 | Price、Time、Margin、Execution、Volume、PercentChange，可以用 AND/OR（conjunctionConnection）组合。 | [Order Conditioning](https://www.interactivebrokers.com/docs/general/order-types/order-conditioning/introduction.md) / [条件字段参考](https://www.interactivebrokers.com/docs/tws-api/ref/order.md) |
| 满足条件时撤单 | 【原生支持】 | `conditionsCancelOrder=true`："The active order will be cancelled if conditioning criteria is met"。 | [Order Conditions（旧版）](https://interactivebrokers.github.io/tws-api/order_conditions.html) |
| 条件在常规时段外是否生效 | 【原生支持】 | `conditionsIgnoreRth`。价格条件的触发方式由 `triggerMethod` 决定；美股期权默认用 double bid/ask。 | [Order 字段](https://www.interactivebrokers.com/docs/tws-api/ref/order.md) / [Conditional 订单页](https://www.interactivebrokers.com/en/trading/orders/conditional.php) |
| 哪些订单类型可以加条件 | 限制 | 错误 148：条件**提交**只支持 Limit、Market、MidPrice、Relative、Snap；条件**撤单**只支持 Limit、MidPrice。**STP LMT 不在列表里。** | [错误码](https://www.interactivebrokers.com/docs/tws-api/doc/error-handling/error-codes.md) |
| 合约不允许加条件 | 限制 | 错误 402：该合约不允许条件。 | [错误码](https://www.interactivebrokers.com/docs/tws-api/doc/error-handling/error-codes.md) |
| 执行方式 | 说明 | IBKR 模拟执行（simulated）。GTC 条件单在后续交易日需要重新触发。平台标「TWS and IBKR Mobile」。 | [Conditional 订单页](https://www.interactivebrokers.com/en/trading/orders/conditional.php) |

### 1.5 BAG 多腿单（组合 / 价差）

| 项目 | 结论 | 官方说明（摘要） | 官方链接 |
|---|---|---|---|
| BAG 合约 | 【原生支持】 | `secType="BAG"`，`comboLegs` 里放 `ComboLeg(conId, ratio, action, exchange)`；每条腿的数量是 ratio × totalQuantity。 | [Spreads in the TWS API](https://www.interactivebrokers.com/docs/general/contracts/spread-contracts/twsapi-spreads/spreads-in-the-tws-api.md) |
| Guaranteed（保证同时成交） | 【原生支持】 | 直接路由到交易所的组合单 "executed as a single transaction"，作为一笔交易成交。 | [Combo Limit](https://www.interactivebrokers.com/docs/general/order-types/basic-orders/combo-limit.md) |
| Non-guaranteed（各腿可能分开成交） | 【原生支持】 | Smart 路由的组合单，"each leg may be executed separately"；要设 `smartComboRoutingParams` 里的 `NonGuaranteed=1`。 | [Combo Limit](https://www.interactivebrokers.com/docs/general/order-types/basic-orders/combo-limit.md) / [Spread Contracts（旧版）](https://interactivebrokers.github.io/tws-api/spread_contracts.html) |
| 按腿定价（price per leg） | 限制 | 只有 **2 条腿且 NonGuaranteed** 时可以按腿定价（OrderComboLeg.price）；超过 2 条腿必须给总价，而且不能用 NonGuaranteed。 | [Combo Orders](https://www.interactivebrokers.com/docs/tws-api/doc/orders/place-order/combo-orders.md) |
| 组合单可用的订单类型 | 【原生支持】 | Combo Limit、Combo Market、Combo Limit with price per leg、Relative Limit Combo、Relative Market Combo。LMT+MKT 组合类型只用于 non-guaranteed。 | [Combo Limit](https://www.interactivebrokers.com/docs/general/order-types/basic-orders/combo-limit.md) / [Order Types](https://www.interactivebrokers.com/en/trading/ordertypes.php) |
| 股票腿的路由 | 限制 | 错误 312–315：组合单相关错误，股票组合腿必须走 SMART。 | [错误码](https://www.interactivebrokers.com/docs/tws-api/doc/error-handling/error-codes.md) |
| **Smart 组合单 whatIf 预览** | 【不支持】 | 错误 360：smart combo 不支持 whatIf。**这和规则 6「每单先预览」冲突。** | [错误码](https://www.interactivebrokers.com/docs/tws-api/doc/error-handling/error-codes.md) / [What-If](https://www.interactivebrokers.com/docs/tws-api/doc/orders/test-order-impact-what-if.md) |
| Smart 组合单的子单 | 【不支持】 | 错误 358：smart combo 不支持子单（不能做括号单子单）。 | [错误码](https://www.interactivebrokers.com/docs/tws-api/doc/error-handling/error-codes.md) |
| Scale 订单 | 【原生支持】 | "only available via TWS and the TWSAPI"，用 scaleInitLevelSize 等字段。 | [Scale Orders](https://www.interactivebrokers.com/docs/general/order-types/complex-orders/scale-orders.md) |
| Adjustable Stops（可调止损） | 【原生支持】 | 对 STP / STP LMT / TRAIL / TRAIL LIMIT 做一次性调整：价格触到 `triggerPrice` 后，主单改成 `adjustedOrderType`，并使用 adjustedStopPrice / adjustedStopLimitPrice 等字段。 | [Adjustable Stops](https://www.interactivebrokers.com/docs/general/order-types/complex-orders/adjustable-stops/introduction.md) / [Order 字段](https://www.interactivebrokers.com/docs/tws-api/ref/order.md) |

### 1.6 香港账户（IB HK 托管）的限制

| 项目 | 结论 | 说明 | 官方链接 |
|---|---|---|---|
| 组合单 / 条件单 / OCA 对 IB HK 账户的特殊限制 | 【未在官方文档找到】 | 官方订单类型页和 IB HK 账户配置页都没有写 HK 账户专门的限制。 | [Order Types](https://www.interactivebrokers.com/en/trading/ordertypes.php) / [IB HK 账户配置](https://www.interactivebrokers.com.hk/en/accounts/configuring-your-account.php) |
| 期权组合在保证金账户 | 说明 | IB HK 账户配置页：保证金账户卖期权和其他策略组合，需要覆盖保证金和佣金；买期权要付全额权利金。 | [IB HK 账户配置](https://www.interactivebrokers.com.hk/en/accounts/configuring-your-account.php) |
| 期权在现金账户 | 说明 | 买入 call 和 put 要全额付款；允许备兑 call（标的股票会被锁定）；允许卖 put，但资金要到位，同样会被锁定。 | [IB HK 账户配置](https://www.interactivebrokers.com.hk/en/accounts/configuring-your-account.php) |
| 期权交易权限等级对组合单的限制 | 【未在官方文档找到】 | 本次没有在官方文档里找到权限等级与可下组合类型的对照。 | — |
| Canada 限制 | 不适用 | 官方只写了加拿大居民不能程序化交易加拿大产品。 | [TWS API 限制](https://www.interactivebrokers.com/docs/tws-api/doc/notes-limitations/tws-api-limitations.md) |

---

## 2. 支持的订单类型及参数

### 2.1 订单类型（TWS API 的 orderType 字符串）

适用列中：「美股/ETF」= US STK；「期权」= OPT；「LSE（VWRA）」只看官方 Products 列有没有 STK，**伦敦交易所 LSE 是否支持官方没有单独写**，统一标「未单列」。

| 类型 | orderType / 关键字段 | 官方 Products | 美股/ETF | 期权 | LSE（VWRA） | 官方链接 |
|---|---|---|---|---|---|---|
| 限价 LMT | `"LMT"`，lmtPrice | BOND, CASH, CFD, CMDTY, FUT, FOP, OPT, STK, WAR | 可 | 可 | STK 可，LSE 未单列 | [Limit](https://www.interactivebrokers.com/docs/general/order-types/basic-orders/limit-orders/limit-order.md) |
| 市价 MKT | `"MKT"` | BOND, CFD, EFP, CASH, FUND, FUT, FOP, OPT, STK, WAR | 可 | 可 | 未单列 | [Market](https://www.interactivebrokers.com/docs/general/order-types/market-orders/market-order.md) |
| 止损 STP | `"STP"`，auxPrice = 触发价 | CFD, BAG, CASH, FUT, FOP, OPT, STK, WAR | 可 | 可 | 未单列 | [Stop](https://www.interactivebrokers.com/docs/general/order-types/stop.md) |
| 止损限价 STP LMT | `"STP LMT"`，auxPrice = 触发价，lmtPrice = 限价 | CFD, CASH, FUT, FOP, OPT, STK, WAR | 可 | 可 | 未单列 | [Stop Limit](https://www.interactivebrokers.com/docs/general/order-types/stop-limit.md) |
| 触价市价 MIT | `"MIT"`，auxPrice | BOND, CFD, CASH, FUT, FOP, OPT, STK, WAR | 可 | 可 | 未单列 | [MIT](https://www.interactivebrokers.com/docs/general/order-types/market-orders/market-if-touched.md) |
| 触价限价 LIT | `"LIT"`，lmtPrice + auxPrice | BOND, CASH, CFD, CMDTY, FUT, FOP, OPT, STK, WAR | 可 | 可 | 未单列 | [LIT](https://www.interactivebrokers.com/docs/general/order-types/basic-orders/limit-orders/limit-if-touched.md) |
| 追踪止损 TRAIL | `"TRAIL"`，auxPrice（金额）或 trailingPercent（真实百分比，两者二选一），可设 trailStopPrice | 见页面 | 可 | 可 | 未单列 | [Trailing Stop（TWS API）](https://www.interactivebrokers.com/docs/general/order-types/trailing-stop/tws-api-trailing-stop.md) |
| 追踪止损限价 TRAIL LIMIT | `"TRAIL LIMIT"`，trailStopPrice + lmtPriceOffset + auxPrice/trailingPercent；lmtPrice 和 lmtPriceOffset 不能同时设 | BOND, CFD, CASH, FUT, FOP, OPT, STK, WAR | 可 | 可 | 未单列 | [Trailing Stop Limit](https://www.interactivebrokers.com/docs/general/order-types/trailing-stop-limit.md) |
| 收盘市价 MOC | `"MOC"`（必须 DAY，错误 113） | CFD, FUT, STK, WAR | 可 | 否 | 未单列 | [MOC](https://www.interactivebrokers.com/docs/general/order-types/market-orders/market-on-close.md) |
| 收盘限价 LOC | `"LOC"` | CFD, FUT, STK, WAR | 可 | 否 | 未单列 | [LOC](https://www.interactivebrokers.com/docs/general/order-types/basic-orders/limit-orders/limit-on-close.md) |
| 开盘市价 MOO | `"MKT"` + tif `"OPG"` | CFD, FUT, STK, WAR | 可 | 否 | 未单列 | [MOO](https://www.interactivebrokers.com/docs/general/order-types/market-orders/market-on-open.md) |
| 开盘限价 LOO | `"LMT"` + tif `"OPG"` | CFD, STK, OPT, WAR | 可 | 可 | 未单列 | [LOO](https://www.interactivebrokers.com/docs/general/order-types/basic-orders/limit-orders/limit-on-open.md) |
| 相对 REL | `"REL"`，auxPrice = 偏移，lmtPrice = 价格上限；paper 账户不支持 | CFD, STK, OPT, FUT | 可 | 可 | 未单列 | [Relative](https://www.interactivebrokers.com/docs/general/order-types/peg-orders/pegged-to-primary-relative.md) |
| 盯市 PEG MKT | `"PEG MKT"`，auxPrice | STK | 可 | 否 | 未单列 | [Pegged to Market](https://www.interactivebrokers.com/docs/general/order-types/peg-orders/pegged-to-market.md) |
| MIDPRICE | `"MIDPRICE"`，lmtPrice 可选（价格上限） | 仅美股，仅 SMART | 可 | 否 | 否 | [MidPrice](https://www.interactivebrokers.com/docs/general/order-types/algorithmic-orders/ib-algorithms/midprice.md) |
| Adaptive 算法 | algoStrategy `"Adaptive"`，adaptivePriority = Urgent / Normal / Patient | 见页面 | 可 | 见页面 | 未单列 | [Adaptive](https://www.interactivebrokers.com/docs/general/order-types/algorithmic-orders/ib-algorithms/adaptive-algo.md) |
| VWAP 算法 | algoStrategy `"Vwap"`，maxPctVol、startTime、endTime 等 | "available for all US equities" | 可 | 否 | 否 | [VWAP](https://www.interactivebrokers.com/docs/general/order-types/algorithmic-orders/ib-algorithms/vwap.md) |
| 组合限价 | BAG + `"LMT"`（见 §1.5） | OPT, STK, FUT | 可 | 可 | 未单列 | [Combo Limit](https://www.interactivebrokers.com/docs/general/order-types/basic-orders/combo-limit.md) |

补充：IB 算法单不支持 GTC。FOK 只适用于美股期权。不是所有订单类型在 TWS API 和 Web API 里都同时提供（官方说明：Python 示例 = TWS API，curl 示例 = Web API）。来源：[Order Types 官网页](https://www.interactivebrokers.com/en/trading/ordertypes.php)、[Order Type by API](https://www.interactivebrokers.com/docs/general/order-types/notes-limitations/order-type-by-api.md)。

### 2.2 关键参数（TWS API `Order` 对象）

| 字段 | 含义（官方） | 官方链接 |
|---|---|---|
| action | BUY / SELL（SSHORT、SLONG 只限机构） | [Order](https://www.interactivebrokers.com/docs/tws-api/ref/order.md) |
| totalQuantity | 数量 | [Order](https://www.interactivebrokers.com/docs/tws-api/ref/order.md) |
| orderType | 订单类型字符串（见 §2.1） | [Order](https://www.interactivebrokers.com/docs/tws-api/ref/order.md) |
| lmtPrice / auxPrice | 限价 / 辅助价（STP 和 STP LMT 的触发价、追踪金额等） | [Order](https://www.interactivebrokers.com/docs/tws-api/ref/order.md) |
| tif | DAY、GTC（满足条件时会自动撤销）、GTD（用 goodTillDate 或 duration，二选一）、OPG、IOC；不兼容时报错 111 | [Order](https://www.interactivebrokers.com/docs/tws-api/ref/order.md) / [错误码](https://www.interactivebrokers.com/docs/tws-api/doc/error-handling/error-codes.md) |
| outsideRth | "allows orders to also trigger or fill outside RTH"；对某些订单类型或交易所会被忽略，并返回警告 2109 | [Order](https://www.interactivebrokers.com/docs/tws-api/ref/order.md) / [错误码](https://www.interactivebrokers.com/docs/tws-api/doc/error-handling/error-codes.md) |
| includeOvernight | 默认 False；SMART + True = 隔夜加日盘 | [Overnight](https://www.interactivebrokers.com/docs/tws-api/doc/orders/place-order/trading-the-overnight-session.md) |
| transmit | False = 只在 TWS 里创建、不发送，退出登录就消失 | [Order](https://www.interactivebrokers.com/docs/tws-api/ref/order.md) |
| whatIf | True = 只做保证金和佣金检查，不下单 | [What-If](https://www.interactivebrokers.com/docs/tws-api/doc/orders/test-order-impact-what-if.md) |
| parentId / ocaGroup / ocaType | 括号单、附加单 / OCA（见 §1） | [Order](https://www.interactivebrokers.com/docs/tws-api/ref/order.md) |
| conditions / conditionsCancelOrder / conditionsIgnoreRth | 条件单（见 §1.4） | [Order](https://www.interactivebrokers.com/docs/tws-api/ref/order.md) |
| orderRef | 订单备注（可用于审计标记） | [Order](https://www.interactivebrokers.com/docs/tws-api/ref/order.md) |
| account | 账户号；多账户时要指定，否则报错 435 | [Order](https://www.interactivebrokers.com/docs/tws-api/ref/order.md) |
| cashQty | 按金额下单；**按金额或碎股的单不能通过 API 下或改**（错误 10241–10243） | [Order](https://www.interactivebrokers.com/docs/tws-api/ref/order.md) / [错误码](https://www.interactivebrokers.com/docs/tws-api/doc/error-handling/error-codes.md) |
| allOrNone / displaySize / goodAfterTime | 全部成交或不成交 / 冰山单显示量 / 指定生效时间 | [Order](https://www.interactivebrokers.com/docs/tws-api/ref/order.md) |
| overridePercentageConstraints | "Overrides TWS constraints"，**绕过百分比预警**（我们禁用） | [Order](https://www.interactivebrokers.com/docs/tws-api/ref/order.md) |
| advancedErrorOverride | 用 advancedOrderRejectJson 里给的参数覆盖拒单（我们禁用） | [Order](https://www.interactivebrokers.com/docs/tws-api/ref/order.md) |
| 合约的最小跳动价 | `contractDetails.minTick` 是各交易所里最小的那个；按价格分档的跳动价要用 marketRuleIds 配合 `reqMarketRule` 查 | [Min Price Increment](https://www.interactivebrokers.com/docs/tws-api/doc/orders/minimum-price-increment/introduction.md) / [reqMarketRule](https://www.interactivebrokers.com/docs/tws-api/doc/orders/minimum-price-increment/request-market-rule.md) |

---

## 3. 下单调用流程（TWS API）

前置：IB Gateway 实盘端口 4001，模拟盘端口 4002（[Placing Orders](https://www.interactivebrokers.com/docs/tws-api/doc/quick-start/placing-orders.md)）。orderId 必须大于此前所有 ID：启动时请求一次 nextValidId，之后在本地递增（[Next Valid ID](https://www.interactivebrokers.com/docs/tws-api/doc/next-valid-id/introduction.md)）。

| 步骤 | 调用 | 返回值 / 回调 | 注意 | 官方链接 |
|---|---|---|---|---|
| ① 预览 whatIf | `placeOrder(id, contract, order)`，其中 `order.whatIf=True` | 不送交易所，**通过 `openOrder` 回调返回 `OrderState`**：initMarginBefore/Change/After、maintMargin*、equityWithLoan*（以及各自的 OutsideRTH 版本）、commissionAndFees、min/maxCommissionAndFees、commissionAndFeesCurrency、marginCurrency、**warningText**、rejectReason、suggestedSize | 相当于 TWS 里的 Preview → Margin Impact。官方建议：下单和 whatIf 的比例约 10:1、**每分钟最多 1 次 whatIf**、看完后撤掉 whatIf。transmit 必须为 True，否则报错 413。Smart 组合单不支持 whatIf（错误 360） | [What-If](https://www.interactivebrokers.com/docs/tws-api/doc/orders/test-order-impact-what-if.md) / [OrderState](https://www.interactivebrokers.com/docs/tws-api/ref/order-state.md) |
| ② 下单 place | `placeOrder(id, contract, order)`（ib_insync 里返回 `Trade` 对象） | `openOrder`（订单和 OrderState）、`orderStatus`（orderId、status、filled、remaining、avgFillPrice、permId、parentId、lastFillPrice、clientId、whyHeld、mktCapPrice）、成交时有 `execDetails` 和 `commissionAndFeesReport`；出错走 `error` 回调 | orderStatus 消息经常重复，属正常现象。价格被封顶时，警告文字在 openOrder 里，mktCapPrice 在 orderStatus 里 | [Placing Orders](https://www.interactivebrokers.com/docs/tws-api/doc/quick-start/placing-orders.md) / [Commission Report](https://www.interactivebrokers.com/docs/tws-api/doc/order-management/commission-and-fees-report.md) / [订单提交（旧版）](https://interactivebrokers.github.io/tws-api/order_submission.html) |
| ③ 改单 modify | 用**同一个 orderId**、同一个用户名、同一个 clientId 再调一次 `placeOrder` | 同 ②：openOrder 和 orderStatus 更新；失败时报错 104（已成交不能改）、105（和原单不一致）、329（不能改订单类型）、10341（不能改 parentId）、2102（还在处理中，不能改） | 官方只建议改价格、数量、tif（DAY→IOC），其他字段要改请撤单重下。TWS 手工下的单要用 clientId 0 绑定，绑定会撤单重下，可能失去排队位置 | [Modifying Orders](https://www.interactivebrokers.com/docs/tws-api/doc/orders/modifying-orders.md) |
| ④ 撤单 cancel | `cancelOrder(orderId, OrderCancel())` | orderStatus 变成 PendingCancel → Cancelled；失败时报错 135、136、161、10147（找不到）、10148（已成交，不能撤） | **只能撤同一个 clientId 下的单** | [Cancel Individual](https://www.interactivebrokers.com/docs/tws-api/doc/orders/cancelling-an-order/cancel-individual-order.md) |
| ④' 全部撤单 | `reqGlobalCancel(OrderCancel())` | 撤销**所有**挂单，包括在 TWS 里手工下的单 | 可以作为紧急刹车 | [Cancel All](https://www.interactivebrokers.com/docs/tws-api/doc/orders/cancelling-an-order/cancel-all-open-orders.md) |

**订单状态**（[Order Status](https://www.interactivebrokers.com/docs/tws-api/doc/order-management/order-status/understanding-order-status-message.md)）：

| 状态 | 含义 |
|---|---|
| PendingSubmit | 已发出，尚未被确认 |
| PreSubmitted | 已被系统（模拟单）或交易所（原生单）接受，但还没被触发（elected） |
| Submitted | 已在交易所生效 |
| Filled | 已全部成交 |
| PendingCancel / PreCancelled | 撤单中，**仍然可能成交** |
| Cancelled | 已撤销；交易所拒单时也会出现这个状态 |
| Inactive | 订单无效或出错（会伴随错误码）、卖空正在找券、或被预警设置拦下 |
| WarnState | 警告状态 |

---

## 4. 错误与警告的返回方式

| 渠道 | 内容 | 官方链接 |
|---|---|---|
| `error` 回调 | `error(reqId, errorTime, errorCode, errorString, advancedOrderRejectJson)`，其中 errorTime 需要 API 10.33 及以上。reqId 对下单类错误就是 orderId | [Receiving Error Messages](https://www.interactivebrokers.com/docs/tws-api/doc/error-handling/receiving-error-messages.md) |
| `OrderState.warningText` | whatIf 和 openOrder 里的警告文字（规则 6 要原样上报的就是它） | [OrderState](https://www.interactivebrokers.com/docs/tws-api/ref/order-state.md) |
| `OrderState.rejectReason` | 拒单原因 | [OrderState](https://www.interactivebrokers.com/docs/tws-api/ref/order-state.md) |
| orderStatus = Cancelled + 错误 202 | 例如限价偏离市场太远："…limit price … too far through the market…" | [Order Placement Considerations](https://www.interactivebrokers.com/docs/tws-api/doc/orders/place-order/order-placement-considerations.md) |
| 数量过大被拒 | 错误 201 | [Order Placement Considerations](https://www.interactivebrokers.com/docs/tws-api/doc/orders/place-order/order-placement-considerations.md) |
| 预警（Precautions） | 设置位置：TWS/Gateway 的 Global Configuration → API → Precautions，以及 Presets 里的百分比、跳动、数量上限（设为 0 表示关闭）。默认情况下客户要在 TWS 里手动确认才发送；开了 "Bypass Order Precautions for API orders" 就会**不提示直接发** | [Order Precautions](https://www.interactivebrokers.com/docs/tws-api/doc/tws-settings/order-precautions.md) / [Understanding Precautions](https://www.interactivebrokers.com/docs/tws-api/doc/orders/place-order/understanding-order-precautions.md) / [Precautions Config](https://www.interactivebrokers.com/docs/tws-api/protobuf/api-precautions-config.md) |

### 4.1 常见错误码表（全部来自 [官方错误码页](https://www.interactivebrokers.com/docs/tws-api/doc/error-handling/error-codes.md)）

| 码 | 含义 | 和我们的关系 |
|---|---|---|
| 103 | 订单 ID 重复 | orderId 管理 |
| 104 | 不能修改已成交订单 | 改单 |
| 105 | 修改后的订单和原单不一致 | 改单 |
| 109 | 价格超出 Percentage 预警 | 规则 7 |
| 110 | 价格不符合最小跳动价 | 规则 2 |
| 111 | TIF 和订单类型不兼容 | 规则 3 |
| 113 | MOC/LOC 必须是 DAY | — |
| 135 | 找不到订单 | 撤单 / 改单 |
| 136 | 订单不能撤 | 撤单 |
| 148 | 条件单只支持特定订单类型 | 条件单 |
| 154 | 证券停牌 | — |
| 161 | 当前状态不可撤 | 撤单 |
| 163 | 价格违反百分比约束 | 规则 7 |
| 164 | 没有行情，无法检查价格百分比 | 行情订阅 |
| 200 | 找不到合约定义，或合约有歧义 | 合约解析 |
| 201 | Order rejected – 带原因文字 | 通用拒单（保证金不足、权限等多半走这里，官方没有单列） |
| 202 | Order cancelled – 带原因文字 | 通用 |
| 203 | 证券不可交易，或本账户不允许交易 | 权限 |
| 312–315 | 组合单错误；股票腿必须走 SMART | BAG |
| 328 | 追踪止损只能附加在 LMT 或 STP LMT 上 | 括号单 |
| 329 | 改单时不能改订单类型 | 改单 |
| 351 | RTH-only 标志无效 | 规则 4 |
| 354 | 没有订阅行情 | — |
| 355 | 数量不符合市场规则 | 规则 2 |
| 356 / 358 / 359 / 360 | Smart 组合单：不支持 OCA / 不支持子单 / 只支持 type 3 的 OCA / 不支持 whatIf | BAG |
| 382 / 383 | 跳动 / 数量预警约束 | 规则 7 |
| 387 | 该交易所或证券类型不支持此订单类型 | 订单类型 |
| 392 | 合约已到期 | 期权 |
| 399 | Order message error（订单消息，常见于提示） | 规则 6 |
| 402 | 该合约不允许条件 | 条件单 |
| 403 | 止损价无效 | 规则 8 |
| 404 | 无券可卖空，订单被挂起 | — |
| 411 | 该订单的 outside-RTH 标志无效 | 规则 4 |
| 413 | whatIf 订单必须 transmit=True | 规则 6 |
| 426 | 没有账户有足够股票（现金账户不能卖空） | 账户 |
| 435 | 必须指定账户 | — |
| 481 | 订单数量被缩减 | — |
| 502 / 504 | 连不上 / 未连接 | 连接 |
| 2102 | 处理中，不能改单 | 改单 |
| 2109 | "Attribute Outside Regular Trading Hours is ignored…"，盘外标志被忽略 | 规则 4 |
| 2137 | Cross Side Warning（对敲方向警告） | 规则 6 |
| 10006 | 找不到主单 | 括号单 |
| 10015 | Trading is not allowed in the API | API 设置（是否等同 Read-Only 的报错，官方没有明说） |
| 10147 / 10148 | 要撤的订单找不到 / 已成交不能撤 | 撤单 |
| 10241–10243 | 按金额或碎股的订单不能通过 API 下或改 | — |
| 10311 / 10329 | 直接路由警告 | — |
| 10324–10327 | OCA 组错误，或不允许修改 OCA 组 | OCA |
| 10331 | 止损单警告 | 规则 8 |
| 10341 | parentId 不能修改 | 括号单 |
| 10347 | 流动性有限 | — |
| Read-Only 拒单的具体错误码 | 【未在官方文档找到】 | — |
| PDT 拒单码 | 【未在官方文档找到】 | — |
| 保证金不足专用码 | 【未在官方文档找到】（用 201 加原因文字） | — |
| 期权权限不足专用码 | 【未在官方文档找到】（相近的是 201、203） | — |
| 463 | 【未在官方文档找到】（官方列表里没有） | — |

---

## 5. 账户类型限制

| 项目 | 官方说明 | 结论 | 官方链接 |
|---|---|---|---|
| Read-Only API | 旧版文档："By default, 'Read Only' is enabled… TWS will not accept API orders"；Protobuf 配置里 `readOnlyApi=true` 表示不能通过 API 做修改。合天目前就是只读 | 要下单必须先关掉 Read-Only；被拦截时返回的错误码【未在官方文档找到】 | [Initial Setup（旧版）](https://interactivebrokers.github.io/tws-api/initial_setup.html) / [API Settings Config](https://www.interactivebrokers.com/docs/tws-api/protobuf/api-settings-config.md) |
| PDT（日内交易规则） | IB HK 账户配置页："During the PDT rule phase-out period, accounts that remain subject to existing Pattern Day Trading regulations must maintain a minimum of USD 25,000…" | **IB HK 账户是否适用 PDT：【未在官方文档找到】**（官方只写了「仍受 PDT 约束的账户」） | [IB HK 账户配置](https://www.interactivebrokers.com.hk/en/accounts/configuring-your-account.php) |
| 保证金账户 | 实时计算保证金，跌破维持保证金会立即强平；卖期权和组合要覆盖保证金 | — | [IB HK 账户配置](https://www.interactivebrokers.com.hk/en/accounts/configuring-your-account.php) |
| 现金账户 | 股票要有足够现金；不能卖空（错误 426）；卖出股票的资金 3 个工作日后可用，卖出期权的资金 T+1 可用；下市价单、相对单、VWAP 单要留 5% 现金缓冲 | — | [IB HK 账户配置](https://www.interactivebrokers.com.hk/en/accounts/configuring-your-account.php) |
| 现金账户转保证金账户 | 现金账户可以升级为保证金账户；保证金账户**不能**降回现金账户（该页其他地区一节写明） | — | [IB HK 账户配置](https://www.interactivebrokers.com.hk/en/accounts/configuring-your-account.php) |
| 复杂杠杆产品 | 杠杆、反向 ETP、ETN 等可能需要 CLP 权限 | VWRA 不属于这类 | [IB HK 账户配置](https://www.interactivebrokers.com.hk/en/accounts/configuring-your-account.php) |
| 机构专用字段 | SSHORT / SLONG 只限机构 | 不用 | [Order](https://www.interactivebrokers.com/docs/tws-api/ref/order.md) |
| Paper 和实盘的差异 | 模拟环境不完全等同实盘（例如 REL 订单 paper 不支持） | 实测结论要注明环境 | [TWS API 限制](https://www.interactivebrokers.com/docs/tws-api/doc/notes-limitations/tws-api-limitations.md) / [Relative](https://www.interactivebrokers.com/docs/general/order-types/peg-orders/pegged-to-primary-relative.md) |

---

## 6. 和我们 9 条挂单规则的对应

| # | 规则 | TWS API 落地方式 | 官方依据 | 风险 / 缺口 |
|---|---|---|---|---|
| 1 | 只用 LMT | 合天白名单只放 `orderType="LMT"`（止损按规则 8 只放 `"STP LMT"`） | [Limit](https://www.interactivebrokers.com/docs/general/order-types/basic-orders/limit-orders/limit-order.md) | 括号单和 OCA 的腿也要过这道白名单；组合单用 BAG+LMT |
| 2 | 期权一律限价，价格按 min tick 取整 | 先查 `reqContractDetails` 的 minTick 和 marketRuleIds，再用 `reqMarketRule` 拿分档跳动价，然后取整 | [Min Price Increment](https://www.interactivebrokers.com/docs/tws-api/doc/orders/minimum-price-increment/introduction.md) | 不合规会报 110 |
| 3 | 默认 DAY；用 GTC 要提醒会被自动撤销 | `tif="DAY"`；GTC 走提醒流程 | [Order.tif](https://www.interactivebrokers.com/docs/tws-api/ref/order.md) | TIF 和订单类型冲突会报 111 |
| 4 | 默认不开 outsideRth；开的话只能是 LMT 或 STP LMT | `outsideRth=False`；开启时校验订单类型 | [Order.outsideRth](https://www.interactivebrokers.com/docs/tws-api/ref/order.md) | 盘外标志可能被**静默忽略**，只返回警告 2109，要把它当警告上报；无效时报 411 |
| 5 | 隔夜单只在峰哥点名时下，用 LMT + Overnight | 只做隔夜：`exchange="OVERNIGHT"`；隔夜加日盘：SMART + `includeOvernight=True` | [Overnight](https://www.interactivebrokers.com/docs/tws-api/doc/orders/place-order/trading-the-overnight-session.md) | 要定用哪种方式（见 §7） |
| 6 | 每单先预览，警告原文上报 | `whatIf=True`，然后原样上报 `OrderState.warningText`、`error` 回调里的 errorString、advancedOrderRejectJson | [What-If](https://www.interactivebrokers.com/docs/tws-api/doc/orders/test-order-impact-what-if.md) | **Smart 组合单不能预览（错误 360）**；官方建议 whatIf 每分钟不超过 1 次；whatIf 用完要撤 |
| 7 | 预警放行，但每笔先经峰哥确认 | Gateway 里**勾上** "Bypass Order Precautions for API orders"，Presets 的百分比、跳动、数量上限都设为 0（关闭），API 单不再弹人工确认窗；合天代码仍不设 `overridePercentageConstraints`、`advancedErrorOverride`（预警已关，用不到）；CP 端不调用 suppress 接口。每笔仍须峰哥本人确认（面板点「确认下单」或亲口说「可以」）后才发单 | [Order](https://www.interactivebrokers.com/docs/tws-api/ref/order.md) / [Precautions](https://www.interactivebrokers.com/docs/tws-api/doc/tws-settings/order-precautions.md) | 2026-10-04 峰哥定（见第 7 节第 10 题），风险由峰哥在资金层管理。IBKR 服务器端的硬性拒单（保证金、权限、价格限制等）不受 Bypass 影响，合天照常识别并上报 |
| 8 | 止损用 STP LMT | `orderType="STP LMT"`，auxPrice = 触发价，lmtPrice = 限价 | [Stop Limit](https://www.interactivebrokers.com/docs/general/order-types/stop-limit.md) | 括号单里用 STP LMT 做止损腿，官方没有示例（要 paper 实测）；STP LMT 不能做条件单（错误 148） |
| 9 | VWRA 只在 LSE 交易时段下限价单 | `exchange="LSE"`、`currency="USD"`、LMT、DAY、outsideRth=False；交易时段用 contractDetails 的 tradingHours 判断 | [Limit](https://www.interactivebrokers.com/docs/general/order-types/basic-orders/limit-orders/limit-order.md) | LSE 的跳动价和交易时段【未在官方文档找到】统一说明，要按合约查询 |

---

## 7. 需要峰哥拍板的问题

1. **括号单**：**已定（2026-10-04）：允许用**（止损腿是否必须 STP LMT、主单部分成交时子单的处理待峰哥补充）。原题：允不允许用？止损腿是否必须用 STP LMT？（官方示例是 STP，STP LMT 要先在 paper 验证。）主单部分成交时子单的处理方式官方没写，能接受吗？
2. **OCA**：**已定（2026-10-04）：OCA 允许，用 ocaType 1**（撤其余，带超额成交保护）。
3. **条件单**：**已定（2026-10-04，同日修正）：不用官方 ExecutionCondition（它只按标的、交易所、品种认单，不认具体哪一单，同一只票任何成交包括手工单都可能触发 B）。① 价格条件、时间条件开放；STP LMT 止损限价单不加条件。② 同一合约的止盈止损用服务器端括号单，跟 A 一起预览。③ 跨合约、要按当时价格定价的 B 单由合天监听成交回报（execDetails）自己实现：触发时价格偏离超过 1% 就拒绝；预览排不上就通知峰哥，不跳过预览。**原题：允不允许用价格、时间条件？注意 STP LMT 不能加条件。「A 成交后下 B」是用官方的 ExecutionCondition（只能按标的过滤，粒度粗），还是由合天监听 execDetails 自己实现？
4. **期权多腿 BAG**：**已定（2026-10-04）：允许多腿 BAG 单，但只做 guaranteed（直接路由、几条腿保证一起成交）；non-guaranteed 的 Smart 组合单直接禁用，不放宽规则 6，每笔照样先预览。**原题：允不允许？只做 guaranteed（直接路由），还是也允许 non-guaranteed（Smart 路由，各腿可能分开成交）？Smart 组合单**无法预览**，要不要为它破例放宽规则 6，还是直接禁用？
5. **TRAIL / TRAIL LIMIT、Adjustable Stops、Scale 订单**：**已定（2026-10-04）：TRAIL LIMIT 开放、Scale 订单开放；TRAIL 关闭、Adjustable Stops 关闭。**原题：要不要开放？
6. **MOC / LOC / MOO / LOO、IB 算法单（Adaptive、VWAP、MIDPRICE）**：**已定（2026-10-04）：MOC、LOC、MOO、LOO、Adaptive、VWAP、MIDPRICE 全部开放，不按规则 1 默认不开。**原题：要不要开放？（按规则 1 默认不开。）
7. **GTD / IOC**：**已定（2026-10-04）：GTD 和 IOC 都开放，默认仍用 DAY**。原题：要不要开放？
8. **隔夜单**：**已定（2026-10-04）：选 SMART + includeOvernight（隔夜加日盘）**；仍按默认规则，隔夜交易只在峰哥点名时做。原题：用 OVERNIGHT（只做隔夜）还是 SMART + includeOvernight（隔夜加日盘）？
9. **Read-Only**：**已定（2026-10-04）：Read-Only 已关闭（峰哥本人亲手取消勾选）；API 已单独开交易用户名，和人工登录分开（峰哥已开好）。**原题：什么时候关？要不要给 API 单独开一个交易用户名，和人工登录分开？
10. **预警参数**：**已定（2026-10-04）：① Gateway 里勾上 "Bypass Order Precautions for API orders"，允许绕过预警提示，API 单不再弹人工确认窗；② Presets 里的百分比、跳动、数量上限全部不设（设为 0 即关闭），风险由峰哥在资金层管理，不依赖这些预警参数。每笔仍须峰哥本人确认（面板点「确认下单」或亲口说「可以」）这条不变。第 6 节规则 7 已按本决定同步修改（2026-10-04）。**原题：（Presets 里的百分比、跳动、数量上限）设多少？"Bypass Order Precautions" 确认保持**不勾**？
11. **紧急刹车**：**已定（2026-10-04）：要，用 reqGlobalCancel 做一键撤单，接受它会撤掉所有挂单（包括 TWS 手工单）的副作用；一键撤单由峰哥本人触发。**原题：`reqGlobalCancel` 会撤掉**所有**挂单，包括 TWS 手工下的单。要不要作为一键撤单？
12. **whatIf 频率**：**已定（2026-10-04）：不采用官方每分钟最多 1 次的建议，不设频率上限，按正常需求发送 whatIf 预览试算；服务器返回超时或拒绝时再临时调整。**原题：官方建议每分钟最多 1 次，我们的流程能不能接受这个节奏？
13. **PDT**：**已定（2026-10-04）：不问 IBKR 客服，不追问 PDT 是否适用 IB HK 账户（峰哥经常交易，这项不管）；真遇到相关拒单，合天照常上报。**原题：官方没写 IB HK 账户是否适用，要不要直接问 IBKR 客服确认？

> **新需求记录（2026-10-04 峰哥提出）：网格交易**。先记下，以后再做，当前不实现。

---

## 8. Client Portal Web API 接口的差异

| 能力 | TWS API（IB Gateway） | CP Web API | CP 官方链接 |
|---|---|---|---|
| 下单 | `placeOrder` | `POST /iserver/account/{accountId}/orders`，body 是 orders 数组（conid、orderType、price、auxPrice、side、tif、quantity、outsideRTH、cOID、parentId、isSingleGroup……）；上一单确认之前不要下下一单 | [Place Order](https://www.interactivebrokers.com/docs/web-api/v1/endpoints/orders/place-order.md) |
| 下单返回 | 回调 | 成功：`[{order_id, order_status, encrypt_message}]`；需要确认：`[{id, message[], isSuppressed, messageIds:["o163"]}]`；拒单：**HTTP 200** 加 `{"error": "..."}` | [Place Order](https://www.interactivebrokers.com/docs/web-api/v1/endpoints/orders/place-order.md) |
| 提示确认 | 预警在 TWS 里弹窗（不 Bypass 的话） | `POST /iserver/reply/{replyId}`，body `{"confirmed":true}`；可能连续出现多个提示；中间插入其他请求会让订单失效（503） | [Reply Confirmation](https://www.interactivebrokers.com/docs/web-api/v1/endpoints/orders/place-order-reply-confirmation.md) |
| 预览 | `whatIf=True` 后从 openOrder 拿结果 | `POST /iserver/account/{accountId}/orders/whatif`，返回 amount、equity、initial、maintenance、position（current/change/after）、**warn**、error；要先查过 /iserver/marketdata/snapshot；支持括号单 | [WhatIf](https://www.interactivebrokers.com/docs/web-api/v1/endpoints/orders/preview-order-what-if-order.md) |
| 改单 | 同 orderId 再 placeOrder | `POST /iserver/account/{accountId}/order/{orderId}`，body 照抄原单再改字段；先调 /iserver/accounts | [Modify Order](https://www.interactivebrokers.com/docs/web-api/v1/endpoints/orders/modify-order.md) |
| 撤单 | `cancelOrder` / `reqGlobalCancel` | `DELETE /iserver/account/{accountId}/order/{orderId}`（orderId 填 -1 是全撤），返回 `{msg:"Request was submitted", order_id, conid, account}` | [Cancel Order](https://www.interactivebrokers.com/docs/web-api/v1/endpoints/orders/cancel-order.md) |
| 括号单 / OCA | parentId + transmit、ocaGroup + ocaType | 子单的 parentId 填主单的 cOID；OCA 是每张单都加 `"isSingleGroup": true`；只有 OCA 和括号单可以批量提交 | [Bracket & OCA](https://www.interactivebrokers.com/docs/web-api/v1/endpoints/orders/bracket-orders-oca-groups.md) |
| ocaType 选择 | 1 / 2 / 3 | 【未在官方文档找到】（CP 没有 ocaType 字段） | [Place Order](https://www.interactivebrokers.com/docs/web-api/v1/endpoints/orders/place-order.md) |
| 条件单 / Scale / Adjustable Stops | 【原生支持】 | 【未在官方文档找到】（CP 下单字段里没有） | [Place Order](https://www.interactivebrokers.com/docs/web-api/v1/endpoints/orders/place-order.md) |
| 组合单 | BAG + comboLegs | conidex 格式 `'{spread_conid};;;{leg1}/{ratio},{leg2}/{ratio}'`；USD 的 spread_conid 是 28812380；ratio 正数 = 买、负数 = 卖 | [Combo Orders](https://www.interactivebrokers.com/docs/web-api/v1/endpoints/orders/combo-spread-orders.md) |
| 隔夜 | `exchange=OVERNIGHT` / `includeOvernight` | tif 用 `"OVT"`（只做隔夜）或 `"OND"`（隔夜加日盘） | [Overnight](https://www.interactivebrokers.com/docs/web-api/v1/endpoints/orders/overnight-order-submission.md) |
| 警告 ID | 数字错误码 | o163（价格百分比）、o354（无行情）、o382 / o383（跳动 / 数量）、o403（会立即触发成交）、o451（总金额）、o2137、o10151 / o10152（市价 / 止损风险）、o10153、o10331、o10336、p6、p12 等 | [Suppressible IDs](https://www.interactivebrokers.com/docs/web-api/v1/endpoints/orders/suppressible-message-ids.md) |
| 抑制提示 | Bypass 设置（我们不开） | `/iserver/questions/suppress`（**我们禁用**）、reset 接口 | [Suppress](https://www.interactivebrokers.com/docs/web-api/v1/endpoints/orders/suppress-messages.md) / [Reset](https://www.interactivebrokers.com/docs/web-api/v1/endpoints/orders/reset-suppressed-messages.md) |
| 订单状态 | 见 §3 | 状态值相同，查询时有对应的过滤值 | [Order Status Value](https://www.interactivebrokers.com/docs/web-api/v1/endpoints/order-monitoring/order-status-value.md) |

---

## 9. 成交回报时效性（「A 成交后下 B」能不能靠合天监听）

> **一句话结论**：从 A 成交到合天收到回报，再到 B 送到美国交易所，用香港本地直连大约 **0.3–0.8 秒**（估算）；现在经过 Clash 代理，可能到 **1–3 秒以上**，而且抖动大。美股大盘股正常时段 1 秒内的价格波动通常只有 **1–2 个基点（0.01%–0.02%）**，比我们 1% 的偏离上限小两个数量级。所以**网络延迟本身风险不大**。真正的瓶颈有三个：① 官方建议 whatIf **每分钟最多 1 次**，B 很可能要排队等预览；② MacBook、代理或 Gateway 掉线，B 就根本发不出去；③ IB 每日维护期间成交回报会延迟。保护性的 B（止盈、止损）优先用**服务器端的括号单或附加单**；只有跨合约这类业务逻辑才由合天监听。

### 9.1 从成交到 API 收到回报的延迟

| 项目 | 数字 / 结论 | 来源性质 | 链接 |
|---|---|---|---|
| execDetails / orderStatus 的官方延迟数字 | 【未在官方文档找到】IBKR 没有公布成交回报的毫秒级延迟 | 官方（缺失） | [Executions（旧版）](https://interactivebrokers.github.io/tws-api/executions_commissions.html) / [Order Status](https://www.interactivebrokers.com/docs/tws-api/doc/order-management/order-status/understanding-order-status-message.md) |
| 哪个回调先到 | 官方：**不保证顺序**。立即成交的市价单"commonly will not be any corresponding orderStatus callbacks"，所以官方建议**同时监听 execDetails**；orderStatus 经常重复 | 官方 | [订单提交（旧版）](https://interactivebrokers.github.io/tws-api/order_submission.html) |
| IBKR Campus 教学视频的描述 | execDetails 和 orderStatus "more or less simultaneously"，几乎同时到 | 官方（教学） | [Placing Orders using TWS Python API](https://www.interactivebrokers.com/campus/trading-lessons/python-placing-orders/) |
| 社区实测 1：QuantConnect，2025-07-17，账户在亚洲服务器，客户端在 AWS 美东 | placeOrder → PreSubmitted 约 **626 ms**；PreSubmitted → execDetails 约 **47 ms**；**execDetails 比 orderStatus=Filled 早约 42 ms**（SPY）。QQQ 一单 execDetails 比 Filled 早约 4 ms | 社区实测 | [QuantConnect 论坛](https://www.quantconnect.com/forum/discussion/19382/significant-delays-in-interactive-brokers-live-trading-when-placing-multiple-orders-sequentially/) |
| 社区实测 2：Elite Trader，2021 | 服务器靠近 IB 时，"TWS or gateway submitting is < 90ms (1000+ live trades)"；另有用户称约 1 秒才收到 Submitted 属正常；GME 行情期间离群值到**分钟级** | 社区实测 | [Elite Trader](https://www.elitetrader.com/et/threads/ib-tws-api-delayed-order-submission.355672/) |
| 社区实测 3：StackOverflow 日志 | 发单后约 600 ms 收到 orderStatus，再过约 50 ms 收到 execDetails，随后又是 orderStatus，最后是 commissionReport | 社区实测 | [StackOverflow](https://stackoverflow.com/questions/67357264/how-can-i-detect-when-an-order-fills-using-the-interactive-brokers-java-api) |
| QuantConnect 官方文档的说法 | 券商下单往返 100 ms – 5 s | 第三方平台 | 同上 QuantConnect 论坛帖里的引用 |
| Execution.time 的精度 | Execution 的 time 字段是 IB 服务器时间，**格式只到秒**，不能用它精确测量毫秒级延迟 | 官方 | [Execution 类（旧版）](https://interactivebrokers.github.io/tws-api/classIBApi_1_1Execution.html) |
| **结论：先到先用** | 两个回调都要监听，用 execId / permId 去重。社区日志里 execDetails 常常略早于 Filled | 综合 | — |

### 9.2 影响延迟的环节（峰哥在香港办公室用 MacBook 跑 IB Gateway，账户由 IB 香港托管）

**IBKR 服务器位置（官方）**：每个账户预先分配一台服务器，亚洲是 hdc1.ibllc.com（香港）；美东是 ndc1，美中是 cdc1。**模拟盘账户一律连美国服务器，不能改。**官方说明 "the connection between IB server and Exchange goes through a dedicated line"（IB 服务器到交易所走专线），建议客户端选**离自己近**的 IB 服务器。来源：[Connected IB Server Location](https://www.interactivebrokers.com/docs/third-party-integrations/tws-settings/best-practice-configure-tws-ib-gateway/connected-ib-server-location-in-tws.md)、[IB Host and Ports（PDF）](https://www.interactivebrokers.com/download/IB-Host-and-Ports.pdf)。

**MacBook 实测（2026-10-04 17:07 HKT，由上级 agent 转来）**：

| 实测项 | 结果 | 解读 |
|---|---|---|
| jts.ini | `Peer=hdc1.ibllc.com:4001`，`Region=us`；jts 目录里也出现过 ndc1.ibllc.com | 实盘大概率连香港 hdc1。ndc1 可能来自模拟盘登录（官方：模拟盘固定连美国服务器）或历史登录，**待确认**。`Region=us` 是什么意思：【未在官方文档找到】 |
| Clash Verge | TUN fake-IP 模式，hdc1 和 ndc1 都解析成 198.18.x 假地址，Gateway 流量**全部经过 Clash**。规则里 interactivebrokers.com 走「🚀 节点选择」；ibllc.com 没有单独规则，落到 MATCH「🐟 漏网之鱼」，实际走哪个节点未查明 | 交易连接被代理绕路 |
| 到 ndcdyn.interactivebrokers.com | TCP 连接约 5 ms（只是连到本地假地址）；TLS 握手 0.73 / 0.94 / 2.6 s；首字节 1.4 / 1.5 / 3.2 s | 真实路径要绕代理，往返估计几百毫秒，**抖动大**（同一测试最大值是最小值的 3–4 倍） |

**延迟链路估算**（美股成交 → 合天收到 → B 到交易所）：

| 环节 | 直连估算 | 经过 Clash（现状） | 依据 |
|---|---|---|---|
| ① 美国交易所 → IB 美国系统 | 毫秒级 | 同左 | 【未在官方文档找到】具体数字 |
| ② IB 美国 → 香港 hdc1（IB 专线） | 单程约 70–120 ms | 同左 | 估算：香港到纽约大圆距离约 1.3 万公里，光纤单程物理下限约 65 ms。官方只说有专线，没给数字 |
| ③ hdc1 → MacBook 上的 Gateway | 香港本地宽带单程约 2–10 ms | **数百毫秒到 1 秒以上，抖动大**（取决于代理节点在哪里） | 估算，加上面的实测 |
| ④ Gateway → 合天（本机 socket） | < 1 ms | 同左 | 本机 |
| ⑤ 合天决策 + **whatIf 往返**（③ 和 ② 的部分再走一遍） | 约 0.1–0.3 s | 约 0.5–3 s | 估算；whatIf 结果从 openOrder 回来 |
| ⑥ B 下单：合天 → hdc1 → 美国交易所 | 约 0.1–0.3 s | 约 0.5–2 s | 估算；对照社区实测 626 ms（客户端在美东、服务器在亚洲，方向和我们相反） |
| **合计：A 成交 → B 到交易所** | **约 0.3–0.8 s** | **约 1–3 s 以上，偶尔更久** | 估算 |
| **IB 每日维护（APAC）** | 第一次 04:45–06:05 HKT，第二次 20:15–21:15 HKT（美国夏令时期间；冬令时各晚 1 小时）。维护期间 "execution reports and simulated orders will be delayed until the reset is complete"。**第一次维护和美股盘后（夏令时 04:00–08:00 HKT）重叠** | 同左 | 官方：[System Status（IB HK）](https://www.interactivebrokers.com.hk/en/software/systemStatus.php?ib_entity=hk) / [Message Codes（旧版）](https://interactivebrokers.github.io/tws-api/message_codes.html) |

**本地环境建议（只给建议，没有改 Clash 配置）**：

**2026-10-04 17:10 HKT 实测（已回滚）**：在峰哥 MacBook 的 Clash Verge 给 `interactivebrokers.com`、`ibllc.com` 设了 DIRECT，结果 TLS 握手一开始就被断开（SSL_ERROR_SYSCALL），Gateway 报 1100 断线，已回滚恢复。**峰哥的网络直连不了 IBKR，必须走代理**，下面第 1 条作废。回滚后实测 ndcdyn.interactivebrokers.com：TLS 握手 0.71–1.24 s，首字节 1.29–2.13 s。

1. **首选（改）：给 IBKR 单独选一条更近、更稳的代理节点**（比如香港节点；现在走日本 Linode），用规则把 `ibllc.com`、`interactivebrokers.com` 指到这个专用节点组，别的规则不动。
1. ~~原建议：给 IBKR 域名设直连规则~~（实测不可行），原文：给 IBKR 域名设直连规则，放在所有代理规则和 MATCH 之前：`DOMAIN-SUFFIX,ibllc.com,DIRECT`、`DOMAIN-SUFFIX,interactivebrokers.com,DIRECT`，可以顺带加 `interactivebrokers.com.hk`、`ibkr.com`。TUN fake-IP 模式下还要把这些域名加进 **fake-ip-filter**，让 Gateway 拿到真实 IP，避免断线重连时走假地址。
2. **或者**：把 Gateway 和合天放到**不经过代理**的机器上。仓库 README 写的是「常驻在办公室 Mac mini」，可以把那台设成直连。
3. 不管哪种做法，都在 Gateway 里点 **Data / 连接信息**，确认实盘 Primary server 是 hdc1。如果出现 ndc1，要弄清楚是不是模拟盘。

**改之前和改之后各测一遍（全部只读，不下单）**：

| 测什么 | 怎么测 | 看什么 |
|---|---|---|
| DNS 是否还是假地址 | `dscacheutil -q host -a name hdc1.ibllc.com` | 改后应该是真实公网 IP，不再是 198.18.x |
| 到 hdc1 的 TCP 往返和抖动 | `nc -vz hdc1.ibllc.com 4001` 测连接时间；`mtr -T -P 4001 hdc1.ibllc.com` 或 `tcping` 测 100 次 | p50、p95、最大值、丢包；直连预期是个位到十几毫秒 |
| HTTPS 时延 | `curl -w '%{time_connect} %{time_appconnect} %{time_starttransfer}'` 打 ndcdyn.interactivebrokers.com 20 次 | TLS 握手和首字节的 p50 / p95，对比现在的 0.73–2.6 s 和 1.4–3.2 s |
| Gateway 心跳往返 | 合天已有的 `reqCurrentTime` 心跳，记录发出到回调的时间，连续 30 分钟 | p50、p95；**放在美股开盘前后各测一次** |
| 断线事件 | Gateway 日志和合天事件里 1100 / 1101 / 1102 / 2110 / 2103 的次数 | 改后应该明显减少 |
| 行情时效 | 订一只股票的 L1，比较 tick 45（Last Timestamp，交易所时间）和本地收到的时间（先用 `sntp` 校时） | 估算行情到达延迟；注意官方采样间隔是 250 ms |
| Clash 连接日志 | 在 Clash 连接面板筛选 ibllc.com | 改后应显示 DIRECT |
| （以后，需要峰哥批准）成交回报实测 | 实盘最小股数的可成交限价单，记录 placeOrder → PreSubmitted → execDetails 的本地时间戳 | **模拟盘连的是美国服务器，测出来不代表我们香港实盘的路径** |

### 9.3 价格变动风险和规则缓解

**价格变动参考**（1σ 按年化波动率折算：σ × √(Δt / 交易年秒数)，交易年秒数 = 252 × 6.5 × 3600。属于估算，不是官方数据）：

| 情景 | 年化波动 | 1 秒 | 2 秒 | 5 秒 | 60 秒 | 依据 |
|---|---|---|---|---|---|---|
| 平静（VIX≈15） | 15% | 0.6 bp | 0.9 bp | 1.4 bp | 4.8 bp | VIX 是 S&P 500 未来 30 天年化波动的预期：[Cboe VIX](https://www.cboe.com/tradable_products/vix/vix_historical_data) |
| 正常（VIX≈20） | 20% | 0.8 bp | 1.2 bp | 1.8 bp | 6.4 bp | 同上 |
| 高波动个股（如年化 50%） | 50% | 2.1 bp | 2.9 bp | 4.6 bp | 16 bp | 估算 |
| 极端行情（VIX 历史最高收盘 82.69，2020-03-16） | 82.69% | 3.4 bp | 4.8 bp | 7.6 bp | 26 bp | [Cboe VIX 历史数据](https://www.cboe.com/tradable_products/vix/vix_historical_data) |

**监管层面的极端幅度**：LULD（涨跌停熔断）规则下，Tier 1 股票（S&P 500、Russell 1000 成分股和部分 ETP，价格高于 3 美元）的价格带是**参考价（前 5 分钟成交均价）±5%**；开盘 9:30–9:45 和收盘 3:35–4:00（美东）**加倍到 ±10%**。超出价格带就不能成交，并会触发暂停。来源：[FINRA Regulatory Notice 13-12](https://www.finra.org/rules-guidance/notices/13-12)、[SEC LULD 计划（Amendment 10）](https://www.sec.gov/files/rules/sro/nms/2015/34-75917-exa.pdf)。

**解读**：正常行情下，1–3 秒的网络延迟只对应个位数基点，远小于 1% 的上限。快速行情时，几秒内也很少超过 0.1%；但开盘、收盘或者突发消息时，5 分钟内可以走到 5–10%。所以「偏离超过 1% 就拒绝」能挡住极端情况，但**挡住之后 B 就没下**，要有通知和人工兜底。

**我们的规则怎么缓解**：

| 规则 | 作用 | 注意 |
|---|---|---|
| B 只用 LMT | 最坏成交价封顶，不会追价 | 行情跑开时 B 可能不成交，这是用价格换确定性 |
| 偏离超过 1% 就拒绝 | 防止拿陈旧价格下单 | 参考价要用**发 B 那一刻**的最新 L1（官方采样 250 ms），所以必须有实时行情订阅（见 §10） |
| 先做 whatIf | 发现保证金、权限、预警问题 | 一次 whatIf 要多走一个往返，直连约 0.1–0.3 s，经过代理约 0.5–3 s |
| **官方建议 whatIf ≤1 次/分钟** | — | **影响最大**：A 刚预览完，B 的 whatIf 如果严格按每分钟 1 次，最多要等 **60 秒**。60 秒在正常行情下是 5–16 bp，极端行情下约 26 bp（1σ）。这是官方「建议」，超过之后会怎样：【未在官方文档找到】 |

### 9.4 官方条件单和附加单在哪一端触发

| 问题 | 结论 | 官方依据 |
|---|---|---|
| 条件单（含 ExecutionCondition、PriceCondition）在哪里触发 | **IB 服务器端（模拟单）**。官方："The broker simulates certain order types (for example, stop or conditional orders)" | [Order Types（官网）](https://www.interactivebrokers.com/en/trading/ordertypes.php) |
| Gateway 断线或关机还会触发吗 | **会**。IBKR 在 Campus 回答条件单问题时说："you do not need to keep TWS running… Active orders will remain active upon exiting Trader Workstation" | [Conditional Orders（IBKR Campus）](https://www.interactivebrokers.com/campus/trading-lessons/conditional-orders/) |
| 例外 | 用 `transmit=False` 只建在本地、没发出去的单，退出就消失，不会触发 | [订单提交（旧版）](https://interactivebrokers.github.io/tws-api/order_submission.html) |
| IB 维护期间 | 模拟单（包括条件单）和成交回报**都会延迟**；原生单照常运行 | [System Status（IB HK）](https://www.interactivebrokers.com.hk/en/software/systemStatus.php?ib_entity=hk) |
| 模拟单用谁的行情 | IB 自己的行情，有过滤：可能忽略买卖价之外的成交价，受停牌、错误数据影响 | [Order Types（官网）](https://www.interactivebrokers.com/en/trading/ordertypes.php) |
| 括号单和 OCA 的子单是否在 IB 服务器端激活 | 官网写的是：主单成交后两张子单 "now enter the market"；OCA 是 "automated process"。逐字写「在服务器端激活」的：【未在官方文档找到】。但官方说已发出的订单在退出 TWS 后仍然有效，可以推断由 IB 端处理 | [Bracket](https://www.interactivebrokers.com/en/trading/orders/bracket.php) / [OCA](https://www.interactivebrokers.com/en/trading/orders/oca.php) / [Campus 回复](https://www.interactivebrokers.com/campus/trading-lessons/conditional-orders/) |
| 服务器端触发比合天监听快多少 | 具体数字：【未在官方文档找到】。估算：省掉 hdc1 ↔ MacBook 一个往返（直连约 5–20 ms；**经过代理是数百毫秒到数秒**）、合天处理，以及 **whatIf 排队（最多 60 s）**。模拟引擎放在美国还是香港：【未在官方文档找到】 | 估算 |
| 合天现在已经监听成交 | `restart/engine/src/ibkr_engine/ib/ibapi_session.py:231-248` 里定义了 orderStatus / execDetails 回调，用来观察峰哥亲手下的单；第 1031–1042 行的 reconcile() 按 `DEFAULT_RECONCILE_SEC`（300 秒，`constants.py:177`）用 reqAllOpenOrders + reqExecutions 对账一次 | 仓库代码（main @ 8c4ac98） |

**对第 3 题的建议**：
1. **保护性的 B**（同一合约的止盈或止损）一律用**括号单或附加单**（parentId）：在 IB 端激活，MacBook 断线也照常工作，A 下单时就**一起预览一次**。前提是止损腿用 STP LMT 要先在 paper 验证（见 §1.2）。
2. **业务逻辑型的 B**（跨合约、要看当时行情再定价）才用合天监听 execDetails。做法：**在 A 预览时就把 B 一起预览**（whatIf 不设频率上限，按需要发送；服务器超时或拒绝时再临时调整，见第 7 节第 12 题）。A 成交后，用实时 L1 重新算 B 的限价，偏离超过 1% 就拒绝并通知峰哥。如果 whatIf 节奏卡住，B **排队并通知**，不能跳过预览。
3. 不用 ExecutionCondition（它只能按 symbol / 交易所 / secType 过滤，不认具体哪一单，粒度太粗）。「A 成交后下 B」采用合天方案：同一合约用括号单，跨合约由合天监听成交回报实现（见第 7 节第 3 题，2026-10-04 峰哥定）。
4. **先给 IBKR 换更近的代理节点（实测直连不可行），或者把 Gateway 移到网络更好的机器上**，再谈时效。
5. 避开 IB 维护时段：04:45–06:05 HKT 和 20:15–21:15 HKT（夏令时期间）。

---

## 10. 实时行情推送

### 10.1 Gateway 会不会主动推送：各接口是推送还是拉取

| 接口 | 推送还是拉取 | 频率 / 内容 | 主要限制 | 官方链接 |
|---|---|---|---|---|
| `reqMktData(snapshot=False)` 流式 L1 | **推送**（订阅后持续回调 tickPrice / tickSize / tickString / tickOptionComputation） | **采样数据**：美股、期货、债券、指数 **250 ms**；美国期权 **100 ms**；外汇 5 ms；欧洲、亚洲所有产品 250 ms（**核实属实**） | 占行情线；需要 L1 订阅 | [Update Frequency](https://www.interactivebrokers.com/docs/tws-api/doc/market-data-live/top-of-book-l-1/market-data-update-frequency.md) |
| `reqMktData(snapshot=True)` 快照 | **一次性拉取**：返回当前数据，约 11 秒后发 tickSnapshotEnd | 只能取默认 tick，不能带 generic tick（否则报错 414） | 需要对应交易所的订阅 | [Streaming Data Snapshots](https://www.interactivebrokers.com/docs/tws-api/doc/market-data-live/top-of-book-l-1/streaming-data-snapshots.md) |
| `reqMktData(regulatorySnapshot=True)` 监管快照 | 一次性拉取，美股 NBBO | 每次 0.01 美元；需要 US Securities Snapshot Bundle | 计费 | [Regulatory Snapshots](https://www.interactivebrokers.com/docs/tws-api/doc/market-data-live/top-of-book-l-1/regulatory-snapshots.md) / [行情价格（IB HK）](https://www.interactivebrokers.com.hk/en/pricing/market-data-pricing.php) |
| `reqMarketDataType(1/2/3/4)` | 设置类型：1 实时、2 冻结、3 延迟、4 延迟冻结；设成 3 或 4 时**有实时用实时，没有才回落到延迟** | 延迟行情一般 10–20 分钟（OPRA 和 LSE 都是 15 分钟）；延迟 tick 编号是 66–76、80–83 | 延迟行情官方说只作参考，不宜交易 | [Market Data Type Behavior](https://www.interactivebrokers.com/docs/tws-api/doc/market-data-delayed/market-data-type-behavior.md) / [延迟时长](https://www.interactivebrokers.com.hk/en/pricing/market-data-pricing.php) |
| `reqTickByTickData` | **推送**，逐笔：Last、AllLast、BidAsk、MidPoint（大小写敏感） | 对应 TWS 的 Time & Sales | 同时订阅数不超过行情线的 **5%**（100 条线就是 5 个）；**期权没有实时逐笔**；组合单不支持；同一品种 15 秒内只能请求 1 次；需要 L1 订阅 | [Tick By Tick](https://www.interactivebrokers.com/docs/tws-api/doc/market-data-live/tick-by-tick-data/introduction.md) |
| `reqMktDepth` L2 | **推送**；官方："sent without sampling or filtering"，不采样、不过滤（但不保证每个价位都显示，不含碎股） | 收到错误 317 要清空本地订单簿 | 不同品种同时最多 3 个（错误 309）；HK 页的说法是每 100 条线 1 个、最少 3 个、最多 60 个；需要 L2 订阅；组合单不支持 | [Market Depth](https://www.interactivebrokers.com/docs/tws-api/doc/market-data-live/market-depth-l-2/introduction.md) / [错误码](https://www.interactivebrokers.com/docs/tws-api/doc/error-handling/error-codes.md) |
| `reqRealTimeBars` | **推送**，每 **5 秒**一根 OHLC | 只支持 5 秒周期 | 占行情线 | [5 Second Bars](https://www.interactivebrokers.com/docs/tws-api/doc/market-data-live/5-second-bars/introduction.md) |
| `reqHistoricalData(keepUpToDate=True)` | 先拉历史，之后**推送更新**，"approximately every 4-6 seconds" | 只支持 Trades、Midpoint、Bid、Ask | 15 分钟内的数据需要实时订阅（错误 2188） | [Keep Up To Date](https://www.interactivebrokers.com/docs/tws-api/doc/market-data-historical/historical-bars/keep-up-to-date.md) |

### 10.2 常用 tick type（reqMktData 默认返回，不用 generic tick）

| Tick ID | 名称 | 回调 |
|---|---|---|
| 0 / 3 | 买量 / 卖量 | tickSize |
| 1 / 2 | 买价 / 卖价 | tickPrice |
| 4 / 5 | 最新价 / 最新成交量 | tickPrice / tickSize |
| 6 / 7 / 9 / 14 | 当日最高 / 最低 / 昨收 / 今开 | tickPrice |
| 8 | 当日成交量（美股按整手显示） | tickSize |
| 10 / 11 / 12 / 13 | 期权 Greeks 和隐含波动率（分别按买价、卖价、最新价、模型价计算；13 和 TWS 显示的一致） | tickOptionComputation |
| 45 | 最后成交时间（Unix 时间） | tickString |
| 49 | 停牌标志 | tickGeneric |
| 48（generic 233） | RT Volume（Time & Sales 摘要） | tickString |
| 66–76 / 80–83 | 延迟行情的各个对应字段 | 同上 |

来源：[Available Tick Types](https://www.interactivebrokers.com/docs/tws-api/doc/market-data-live/available-tick-types/introduction.md)。另外，不同 tick 的更新频率不同，有些 tick 可能不提供（[Live Data Limitations](https://www.interactivebrokers.com/docs/tws-api/doc/market-data-live/live-data-limitations.md)）。

### 10.3 要订哪些行情、多少钱（IB HK 官网价格页，每月费用）

| 订阅 | 非专业 | 专业 | 说明 | 链接 |
|---|---|---|---|---|
| 账户自带：US Real-Time Non Consolidated Streaming Quotes（Cboe One + IEX） | 免费 | 免费 | **非合并行情，不是 NBBO**。通过 API 能不能拿到这路免费行情：【未在官方文档找到】明确说明 | [行情价格（IB HK）](https://www.interactivebrokers.com.hk/en/pricing/market-data-pricing.php) |
| US Securities Snapshot and Futures Value Bundle（专业版叫 Professional US Securities Snapshot Bundle） | USD 10.00，佣金达到 **USD 30** 可免；每次快照另收 0.01 | USD 10.00（同样的抵扣规则） | 含 Tape A/B/C 的快照 NBBO | 同上 |
| US Equity and Options Add-On Streaming Bundle | **USD 4.50** | **USD 125.00** | 必须先订上面的 Snapshot Bundle。官方示例：Snapshot Bundle + Add-On = 美股 NBBO 流式行情。抵扣门槛：页面脚注编号对不上（脚注写 USD 15），**待在 Client Portal 核实** | 同上 |
| 或者逐个订 Network A（NYSE）/ B（AMEX、ARCA 等）/ C（NASDAQ）L1 | 各 USD 1.50 | USD 45 / 25 / 25 | 三个合起来覆盖美股 L1 | 同上 |
| OPRA（美国期权 L1） | **USD 1.50**，佣金达到 **USD 20** 可免 | USD 32.75 | 期权 Greeks（tick 10–13）还需要**标的股票**的行情，否则报错 10090 | 同上 / [错误码](https://www.interactivebrokers.com/docs/tws-api/doc/error-handling/error-codes.md) |
| NASDAQ TotalView-OpenView（L2） | USD 16.50 | USD 90.00 | 深度行情 | [行情价格（IB HK）](https://www.interactivebrokers.com.hk/en/pricing/market-data-pricing.php) |
| NYSE OpenBook（L2） | USD 25.00 | USD 64.50 | 深度行情 | 同上 |
| NYSE ArcaBook（L1、L2） | USD 11.00 | USD 65.00 | — | 同上 |
| LSE UK（L1） | GBP 1.00 | GBP 56.00 | VWRA 具体要订 LSE UK 还是 LSE International（GBP 1 / GBP 31）：【未在官方文档找到】，用 TWS 的 Market Data Assistant 确认 | 同上 |
| LSE UK / International（L2） | GBP 7 / GBP 6 | 不提供 | — | 同上 |
| 快照计费 | 美股每次 0.01 美元，其他每次 0.03 美元；每月免 1 美元；当月快照费累计到等于流式价时自动升级为流式 | — | — | 同上 |
| 订阅门槛 | 个人账户最低净值 **USD 500**，外加订阅费 | — | 费用不按天折算，月中订阅按整月收 | 同上 |
| 佣金抵扣 | 按服务分别计算、**不累加**；从门槛最高的服务开始抵扣 | — | — | 同上 |
| 专业身份怎么判定 | 公司、LLC、合伙等**机构账户**，或者用于商业用途、持牌、在金融机构任职的个人，都算专业 | — | **峰哥的账户如果是公司户，就要按专业价收费**，需要确认 | 同上 |

### 10.4 订阅规则、错误码和会话冲突

| 项目 | 官方说明 | 链接 |
|---|---|---|
| 必须订阅 | 大多数证券通过 API 取行情都要 L1 订阅（外汇和加密货币除外） | [Market Data Subscriptions](https://www.interactivebrokers.com/docs/general/market-data-subscriptions/introduction.md) |
| 行情线 | 起步 **100 条**，之后取以下三者中最大的：月佣金 ÷ 8、净值 × 100 ÷ 100 万、100；可以买 Quote Booster，每包 USD 30 加 100 条，最多 10 包。**TWS 和 API 共用这个额度**（超出报错 101） | [行情价格（IB HK）](https://www.interactivebrokers.com.hk/en/pricing/market-data-pricing.php) / [错误码 101](https://www.interactivebrokers.com/docs/tws-api/doc/error-handling/error-codes.md) |
| 订阅归属 | 订阅按**用户名**，不按账户；每个实盘用户名单独订阅；模拟盘可以共享实盘用户的订阅 | [Logging into multiple applications](https://www.interactivebrokers.com/docs/tws-api/doc/connectivity/logging-into-multiple-applications.md) / [Market Data（旧版）](https://interactivebrokers.github.io/tws-api/market_data.html) |
| 会话冲突 | 同一个用户名不能同时登录多个交易程序。如果 Gateway 用的用户名又登录了 Client Portal，Gateway 在下次断线（比如每日维护）后**不能自动重连**。模拟盘和实盘同时取实时行情时，实盘优先，模拟盘报错 10197 | 同上 / [错误码](https://www.interactivebrokers.com/docs/tws-api/doc/error-handling/error-codes.md) |
| TWS 能看不等于 API 能拿 | 有些订阅只能在 TWS 里显示，API 拿不到（错误 10089 / 10091） | [10089 说明](https://www.interactivebrokers.com/docs/tws-api/doc/error-handling/common-error-resolution/requested-market-data-requires-additional-subscription-for-api-see-link-in-market-data-connections-dialog-for-more-details-delayed-market-data-is-available.md) |
| 错误 354 | 没有订阅所请求的行情 | [错误码](https://www.interactivebrokers.com/docs/tws-api/doc/error-handling/error-codes.md) |
| 错误 10089 / 10091 | 所订的行情不支持 API 使用 / 部分 tick 需要额外的 API 订阅 | 同上 |
| 错误 10090 | 部分行情未订阅（例如有期权行情但没有标的行情，算不出 Greeks） | 同上 |
| 错误 10186 | 没有订阅，而且没有开延迟行情 | 同上 |
| 错误 10167 | 【未在官方文档找到】（官方错误码列表里没有这个码） | 同上 |
| 错误 101 / 456 / 309 / 2188 | 行情线超限 / 实时请求数超限 / 深度行情超过 3 个 / 15 分钟内的历史数据需要订阅 | 同上 |
| 1101 和 1102 | 断线后恢复：1101 表示行情订阅**丢失，需要重新订阅**；1102 表示订阅保留 | [Message Codes（旧版）](https://interactivebrokers.github.io/tws-api/message_codes.html) |

### 10.5 合天现在有没有订行情（只读检查 Albertsun6/ibkrAI main @ 8c4ac98，2026-10-04 16:24 HKT 提交）

**结论：已经订了 L1 流式行情。** 订阅范围是策略 universe 里的标的，外加持仓期权的 Greeks（最多 12 路）。没有用逐笔、深度、5 秒 K 线或历史数据。另外注意：**合天用的是官方 `ibapi`（EClient / EWrapper），不是 ib_insync / ib_async。**

| 内容 | 文件:行号（restart/engine/src/ibkr_engine/…） |
|---|---|
| EClient 方法允许名单，只有 reqMarketDataType、reqMktData、cancelMktData、reqPositions、reqAccountSummary、reqPnL、reqAllOpenOrders、reqExecutions、reqAccountUpdates 等，**没有** reqTickByTickData、reqMktDepth、reqRealTimeBars、reqHistoricalData | `constants.py:199-220` |
| 连上后先设 `reqMarketDataType(1)`（实时） | `ib/ibapi_session.py:330-331` |
| 收到 354 或 10186 时**只切一次**到延迟行情 `reqMarketDataType(3)` | `constants.py:140-150`；`ib/ibapi_session.py:384-385, 404-410` |
| 按策略 universe 逐个 `reqMktData(..., snapshot=False)` 订流式 L1 | `ib/ibapi_session.py:995-1017`；调用方是 `runtime.py:113/188/251/262`（`self.strategy.universe()`） |
| 持仓里的期权额外 `reqMktData` 取 Greeks，上限 `greeks_max_subs` 默认 12 | `ib/ibapi_session.py:704-734`；`constants.py:189` |
| tickPrice / tickOptionComputation 回调 | `ib/ibapi_session.py:210-211, 288-302`（回调），`_on_tick` 在 :562 |
| 收到 1101（连接恢复但数据丢失）后重新订阅并强制对账 | `ib/ibapi_session.py:367-370, 481-488` |
| 没有处理 10089 / 10090 / 10091 | 只读检查的观察 |

### 10.6 实时价格能不能拿来做条件单的价格触发

| 对比项 | 做法一：合天监听价格再下单 | 做法二：官方 PriceCondition（条件单） |
|---|---|---|
| 在哪里触发 | MacBook 上的合天 | **IB 服务器端**，作为模拟单处理（[Order Types](https://www.interactivebrokers.com/en/trading/ordertypes.php)） |
| Gateway 或 MacBook 掉线时 | 不触发 | **照常触发**（[Campus 回复](https://www.interactivebrokers.com/campus/trading-lessons/conditional-orders/)） |
| 触发依据 | 合天拿到的 L1（采样 250 ms，期权 100 ms），加上网络和代理延迟 | IB 自己的行情加 `triggerMethod`：0 默认（STK 默认看最新价，美国期权默认 double bid/ask）、1 double bid/ask、2 最新价、3 double last、4 bid/ask、7 last 或 bid/ask、8 中间价。triggerMethod 和 secType 不兼容时**可能永远不触发** |
| 是否需要我们自己订行情 | **需要**（还占行情线） | 官方没有写要求用户自己有该合约的行情订阅：【未在官方文档找到】。只能确认是由 IB 端用 IB 自己的行情判断。**需要实测或问客服** |
| 订单类型限制 | 不受条件单限制（但我们规则只放 LMT 和 STP LMT） | 错误 148：条件提交只支持 LMT、MKT、MidPrice、REL、Snap；**STP LMT 不能加条件** |
| 规则 6 先预览、偏离 1% 拒绝 | 可以在触发那一刻按实时价重新定价、做 whatIf、校验 1% | 限价在**下单时就定死**，触发时不会重新校验 1%。在建单时做 whatIf（条件单能否 whatIf：【未在官方文档找到】） |
| 时效 | 多一个服务器 ↔ 客户端往返，加上合天处理和 whatIf 排队 | 省掉客户端往返。具体快多少：【未在官方文档找到】 |
| 维护时段 | 断线期间不工作 | 模拟单**延迟到维护结束** |
| 数据质量 | 自己掌控（可以加过滤） | IB 会过滤数据（例如忽略买卖价之外的成交价），受停牌、错误数据影响 |
| GTC | 合天自己管理 | GTC 条件单在后续交易日要重新触发（[Conditional](https://www.interactivebrokers.com/en/trading/orders/conditional.php)） |

**建议**：简单的「价格到 X 就下限价单」用 **PriceCondition + LMT**，可靠性高、不依赖本地环境。需要按当时行情重新定价、或者要遵守「偏离 1% 拒绝」这类动态规则的，用**合天触发**，但前提是 L1 实时订阅、Gateway 网络稳定（实测直连不可行，走就近代理节点），并给 whatIf 节奏留出余量。

---

*本文件只做调研整理，未推送 GitHub，没有执行任何下单、预览、改单操作。*
