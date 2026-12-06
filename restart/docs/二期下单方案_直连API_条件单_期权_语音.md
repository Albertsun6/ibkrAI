# 合天下单系统二期方案（直连 API · 全系条件单 · 单腿期权与正股触发 · 语音下单）

> 状态：已按拍板结论落地实现（Phase 1 + Phase 2）
> 底层通道：本机 IB Gateway + 内置 `ibapi-10.50.02`

## 1. 行业标杆调研结论

- **IBKR（TWS API `ibapi 10.50`）**：坚持作为唯一底层执行引擎（不切 Client Portal Web API，因后者缺失 `OrderCondition` 与 `ocaType`）。原生支持 5 类服务器端 `OrderCondition`（断网/休眠照常触发）、`LIT/MIT`、`TRAIL LIMIT`、`OCA (ocaType=1)`、`Bracket` 与 `reqSecDefOptParams`。
  - 修正旧调研偏差：纯美股期权 2–4 腿组合走 `SMART` 默认为 Guaranteed（进入交易所原生复杂订单簿）；仅股票+期权混合单走 `SMART` 强制 `NonGuaranteed=1` 且不支持 `whatIf`（错误 360）。本阶段已拍板先不做多腿 `BAG` 与正股+期权混合单。
- **富途牛牛 / moomoo**：借鉴场景化条件单命名（反弹买入 `LIT`、回落卖出 `TRAIL LIMIT`、持仓止盈止损 `OCA`、正股价格触发期权条件单），屏蔽底层 `ibapi` 原始字段复杂度。
- **长桥证券（Longbridge）**：沿用右侧紧凑下单面板与单/多腿物理隔离设计。
- **Tastytrade**：借鉴期权链 T 型布局（Call | Strike | Put）、默认锚定 `Mid`（买一/Mid/对手价快捷填价）与宽价差警示。

## 2. 已拍板架构与核心能力

1. **极简本地核对窗 → 1-RTT 直发 IB API**
   - 面板手填与语音下单确认后，不再串行阻塞跑 `whatIf + cancelOrder`，经 `SubmitPermit` 直接 1-RTT 调用 `EClient.placeOrder`。
   - 核对窗内提供异步旁路按钮「试算保证金」（`POST /api/order-ticket/whatif`），按需查保证金变化与警告，不阻塞正式下单。
   - AI 草稿与自动策略仍严格走 `PENDING_CONFIRM` 审批队列。
2. **全系订单类型、云端条件单、持仓 OCA 与一键全撤**
   - 正股支持：`LMT`、`MKT`、`STP LMT`、`LIT`、`MIT`、`TRAIL LIMIT`（`trailingPercent` 与 `auxPrice`、`lmtPriceOffset` 与 `lmtPrice` 严格使用 `UNSET_DOUBLE` 互斥编码）、`MOC`、`LOC`、`OCA`。
   - 已有持仓独立止盈止损 `OCA`：同 `ocaGroup`、`ocaType=1`（Cancel with block）防超额成交。
   - IB 云端 5 类条件（`PriceCondition` / `PercentChangeCondition` / `VolumeCondition` / `TimeCondition` / `MarginCondition`），支持 `AND`/`OR` 与满足撤单，前置校验 IB 错误 148（`STP LMT` 禁止叠加条件）。
   - 一键全撤 `reqGlobalCancel`：仅限 `channel="panel"` 本人二次确认 + 一次性令牌触发（`GET /api/orders/global-cancel-token` → `POST /api/orders/global-cancel`），`SafeBroker` 默认调用、AI、例程、语音均保持封死。
3. **单腿期权 + 32 路受控期权链池 + 正股触发期权**
   - 只读白名单放行 `reqSecDefOptParams`、`reqMarketRule`。
   - `GET /api/options/chain` 按 ATM ±8 档切片（≤32 路流式行情 + tick 13 模型 Greeks），切换立即退订旧切片，60 秒无访问自动 GC 回收，杜绝 Error 101。
   - 单腿期权禁 `MKT/MIT/MOC/LOC`、禁盘前盘后；自动按 `marketRule` / Penny Pilot 对齐 `minTick`；买卖价差 > 15% 在核对窗高亮提示。
   - 正股价格触发期权：自动将正股 `conId` 编译为 `PriceCondition` 挂到单腿期权 `LMT` 单上，在 IB 云端运行。
4. **语音下单（`voice_order/`）**
   - 前端麦克风（`SpeechRecognition / webkitSpeechRecognition`）实时转写 + 可选服务端转写兜底（`POST /api/voice-order/transcribe`）。
   - `POST /api/voice-order/parse` 完成中文数字/金额/日期规范化与全系指令解析（含正股、条件单、持仓 OCA、单腿期权、正股触发期权），自动回填面板并弹出同一个「极简本地核对窗」，绝不跳过确认。
