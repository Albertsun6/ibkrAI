# 早期需求状态总表（2026-12-06 迁仓前历史归档快照）

> **历史归档与现行真源提示（2026-12-13 · `v1.28.0` 核验）**：
> - 现仓 `Albertsun6/ibkrAI` GitHub Open Issues 当前已全部清零（`0` Open）；下文 44 条为 `2026-12-06 12:46 HKT` 迁仓前旧库 Issues 快照留档（原 `#12`–`#127` 编号系迁仓前旧号，**请勿与现仓 PR 编号混淆**）。
> - 原表「开发中（16）」等功能需求已随 `v1.0.0`–`v1.28.0`（`ADR-0001`–`ADR-0025`）全部交付闭环或归档销账；现行唯一待办、待激活模板（`#18`）与明确搁置项（`#32` / `#50` / `#69` / `#97` / `ADR-0025` 三期）统一以根目录 **[../TODO.md](../TODO.md)** 及 **[../docs/合天功能规格_WBS.md](../docs/合天功能规格_WBS.md)** 为唯一真相源。
> - 实时 GitHub Issues 入口：https://github.com/Albertsun6/ibkrAI/issues?q=is%3Aissue%20label%3A%E9%9C%80%E6%B1%82

---

## 附：2026-12-06 迁仓前原始快照汇总（历史留档，勿作现行待办）

| 状态 | 条数 |
|---|---|
| 待讨论 | 3 |
| 开发中 | 16 |
| 已完成 | 10 |
| 搁置 | 1 |
| 未标状态 | 14 |
| **合计** | **44** |

## 待讨论（3）

| # | 标题 | 优先级 | 模块 | Issue 开/关 |
|---|---|---|---|---|
| [#19](https://github.com/Albertsun6/ibkrAI/issues/19) | 自动换班：具体含义待峰哥说明 | 中 | 下单 | 关 |
| [#23](https://github.com/Albertsun6/ibkrAI/issues/23) | 旧巡检 9/16 起停了，原因待查 | 中 | - | 关 |
| [#38](https://github.com/Albertsun6/ibkrAI/issues/38) | 持仓页：数量只显示整数，小数悬停气泡显示 | 中 | 面板 | 关 |

## 开发中（16）

| # | 标题 | 优先级 | 模块 | Issue 开/关 |
|---|---|---|---|---|
| [#35](https://github.com/Albertsun6/ibkrAI/issues/35) | 持仓页：删掉顶部提示文字，改放到消息里 | 中 | 面板 | 关 |
| [#93](https://github.com/Albertsun6/ibkrAI/issues/93) | 个股详情页布局：行情横条置顶+走势图全宽加高+行情可收起 | - | 面板 | 关 |
| [#96](https://github.com/Albertsun6/ibkrAI/issues/96) | 走势图四时段：盘前+盘中+盘后+夜盘同图显示（含 IBKR OVERNIGHT 数据） | - | 面板 | 关 |
| [#102](https://github.com/Albertsun6/ibkrAI/issues/102) | [重启版] 全站日间模式：所有页面共用一套浅色配色（不逐页实现） | - | 面板 | 关 |
| [#103](https://github.com/Albertsun6/ibkrAI/issues/103) | 「配置列」弹框列名看不见（全局 input/label 样式误伤勾选框） | 高 | 面板 | 关 |
| [#105](https://github.com/Albertsun6/ibkrAI/issues/105) | 持仓页现价变动时整行闪一下（涨淡绿／跌淡红，约 1.2 秒，可关） | 中 | 面板、持仓 | 关 |
| [#108](https://github.com/Albertsun6/ibkrAI/issues/108) | 期权持仓显示改进：可读合约名、按标的区分期权行、均价按每股、离到期天数 | 中 | 面板、持仓 | 关 |
| [#109](https://github.com/Albertsun6/ibkrAI/issues/109) | 应用显示名改为「合天」（替换「炒股助手」） | 中 | 面板 | 关 |
| [#110](https://github.com/Albertsun6/ibkrAI/issues/110) | 合天 logo 设计（阴阳鱼，人和天合作） | 中 | 面板 | 关 |
| [#111](https://github.com/Albertsun6/ibkrAI/issues/111) | 期权页合并进持仓页（正股期权同屏，按标的分组） | 中 | 面板、持仓 | 关 |
| [#112](https://github.com/Albertsun6/ibkrAI/issues/112) | 持仓页去掉「闪烁」开关，闪烁一直开启 | 中 | 面板、持仓 | 关 |
| [#118](https://github.com/Albertsun6/ibkrAI/issues/118) | 持仓页：Greeks 汇总挪进工具栏 + 改名 + 期权名改 OCC 简写（合并一个 PR） | 中 | 面板、持仓 | 关 |
| [#120](https://github.com/Albertsun6/ibkrAI/issues/120) | 合天 logo 放大（顶栏、登录页） | 中 | 面板 | 关 |
| [#122](https://github.com/Albertsun6/ibkrAI/issues/122) | 持仓页：无实时行情时的显示（8 条定案） | 高 | 面板、持仓 | 关 |
| [#123](https://github.com/Albertsun6/ibkrAI/issues/123) | 下单页 + AI 草稿页（替换持仓弹窗方案） | 高 | 面板、下单 | 关 |
| [#127](https://github.com/Albertsun6/ibkrAI/issues/127) | 挂单草稿页：紧凑一行一条列表（进共用下单页） | 高 | 面板 | 关 |

## 已完成（10）

| # | 标题 | 优先级 | 模块 | Issue 开/关 |
|---|---|---|---|---|
| [#12](https://github.com/Albertsun6/ibkrAI/issues/12) | 面板 22 条只读功能（A01 A06 A07 B01 B02 B07 B10 C02 C03 C05 C08 D01 D03 E01 E02 E05 F02 F03 F04 G03 G09 H04） | 高 | 面板、引擎 | 关 |
| [#13](https://github.com/Albertsun6/ibkrAI/issues/13) | 持仓现价、市值、未实现盈亏全是 0 的修复（含期权行补到期日/行权价/看涨看跌） | 高 | 面板、引擎 | 关 |
| [#14](https://github.com/Albertsun6/ibkrAI/issues/14) | 面板显示当天盈利和历史盈利（金额 + 百分比） | 高 | 面板 | 关 |
| [#15](https://github.com/Albertsun6/ibkrAI/issues/15) | H01：Flex 报表自动拉取并接入历史净值 | 中 | 引擎、Flex | 关 |
| [#16](https://github.com/Albertsun6/ibkrAI/issues/16) | 面板分页：像 IBKR 网站一样一页一页翻，不滚动 | 中 | 面板 | 关 |
| [#17](https://github.com/Albertsun6/ibkrAI/issues/17) | 面板改服务端推送（WebSocket / SSE） | 中 | 面板、引擎 | 关 |
| [#20](https://github.com/Albertsun6/ibkrAI/issues/20) | IBKR 挂单规则清单和 API 可用性核对 | 中 | 下单 | 关 |
| [#22](https://github.com/Albertsun6/ibkrAI/issues/22) | 找三十只股票 | 低 | 选股 | 关 |
| [#24](https://github.com/Albertsun6/ibkrAI/issues/24) | 需求 bot：Issues + Projects 需求看板 | 高 | - | 关 |
| [#37](https://github.com/Albertsun6/ibkrAI/issues/37) | 持仓页改动 | 中 | 面板 | 关 |

## 搁置（1）

| # | 标题 | 优先级 | 模块 | Issue 开/关 |
|---|---|---|---|---|
| [#97](https://github.com/Albertsun6/ibkrAI/issues/97) | [重启版] 多屏监控：多块外接屏各开一只股票详情（多屏窗口摆放 + 同步设置） | 低 | 面板 | 开 |

## 未标状态（14）

| # | 标题 | 优先级 | 模块 | Issue 开/关 |
|---|---|---|---|---|
| [#18](https://github.com/Albertsun6/ibkrAI/issues/18) | 自动挂单第一阶段：按确认规则出挂单草稿 + 提醒（不自动提交） | 中 | 引擎、下单 | 开 |
| [#21](https://github.com/Albertsun6/ibkrAI/issues/21) | 期权 Greeks 开盘后复查 | 低 | 面板、持仓 | 开 |
| [#25](https://github.com/Albertsun6/ibkrAI/issues/25) | 保证金缓冲报警阈值核实（默认 10% / 5% / 2.5%） | 中 | 面板、引擎、持仓 | 关 |
| [#27](https://github.com/Albertsun6/ibkrAI/issues/27) | 助手代下单：逐笔报峰哥确认后执行 | 高 | 下单 | 开 |
| [#32](https://github.com/Albertsun6/ibkrAI/issues/32) | 网格交易（以后做，当前不实现） | 低 | 下单 | 开 |
| [#46](https://github.com/Albertsun6/ibkrAI/issues/46) | 待峰哥补充需求 | - | - | 关 |
| [#49](https://github.com/Albertsun6/ibkrAI/issues/49) | 列表页：已持仓的股票加绿色标记 | - | 面板、选股 | 关 |
| [#50](https://github.com/Albertsun6/ibkrAI/issues/50) | 选股策略审查：补充 AI 相关股票 | - | 选股 | 开 |
| [#52](https://github.com/Albertsun6/ibkrAI/issues/52) | 个股详情页 | - | 面板、选股 | 关 |
| [#69](https://github.com/Albertsun6/ibkrAI/issues/69) | [重启版] 引擎常驻服务 + 健康检查 + 断连自动重连（含 Gateway 守护） | - | 引擎 | 开 |
| [#70](https://github.com/Albertsun6/ibkrAI/issues/70) | [重启版] 括号单草稿的订单号被子单覆盖，按记录撤单只撤掉止损单 | - | 引擎、下单 | 关 |
| [#72](https://github.com/Albertsun6/ibkrAI/issues/72) | [重启版] 挂单交互重设计：一张卡片展示主单、止盈、止损三条腿，显示股数、金额和最多可能亏损 | - | 面板、下单 | 关 |
| [#80](https://github.com/Albertsun6/ibkrAI/issues/80) | 账户概览页对照 IBKR 官方：内容清单与差异（调研） | - | 面板 | 关 |
| [#91](https://github.com/Albertsun6/ibkrAI/issues/91) | [重启版] 告警改进：可手动关掉，统一进右上角消息，不再用横幅占页面 | - | 面板 | 关 |
