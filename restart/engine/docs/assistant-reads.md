# 助手只读：新闻、关注、日 K

给云端例程用。鉴权与其它 `/assistant/v1` 读命令相同（Bearer 或 HMAC）。不下单，不改两份关注存储，不发 Grok Bot。

| 命令 | 路径 | 读什么 |
|---|---|---|
| `news` | `POST /assistant/v1/command`，body `{"cmd":"news"}`；或 `GET /assistant/v1/news` | 数据目录 `news_push.json` |
| `watchlist` | `{"cmd":"watchlist"}`；或 `GET /assistant/v1/watchlist` | `watchlist_panel.json` 与 `stock_picks.json` 的顶层 `watchlist` |
| `hist` | `{"cmd":"hist","symbol":"AAPL","start":"2026-09-01","end":"2026-10-02"}`；或 `GET /assistant/v1/hist?symbol=AAPL&start=2026-09-01&end=2026-10-02` | `market_cache/<代码>.json` 的日 K |

`refresh` 被忽略。这三条都不为了应答去访问 Finnhub、SEC、RSS、Yahoo 或 IB 历史数据。

## 新闻

返回的是 `format_news_push` 已经写入的短文：`event`、`fetched_at`、`text`、`count`、`items`。另外带 `cmd`、`source`（`news_push.json`）、`cached`、`refreshed`（恒为 false）、`note`。

文件不存在：`ok` true，`cached` false，`count` 0，`items` []。这表示面板还没生成过短文，不是本次拉取失败。

文件损坏：`ok` false。

## 关注合并

去重键是 `symbol` + `sec_type`（响应字段名 `sec_type`，也就是 secType）。

- 代码用和面板相同的规范化：大写，IB 的空格写成点。`BRK.B` 与 `BRK B` 是同一键。
- 没有 `sec_type` / `secType` 时视为 `STK`。正股和期权不会并成一行。
- `sources`：`follow` 是面板 `#follow`（`watchlist_panel.json`）；`watch` 是选股页 `#watch` 峰哥关注（`stock_picks.json` 顶层 `watchlist`）。选股主表 `stocks` 不并入。
- 同一键只留一行。两处都有时 `sources` 为 `["follow", "watch"]`。`con_id`、`long_name`、`primary_exchange`、`added_at`、`order` 用面板那条。`name`、`name_zh`、`watch_note`、`in_main_list` 用峰哥关注栏；`name` 仍空时用面板 `long_name`。
- 顺序：面板手工序在前，只出现在峰哥关注的行按文件顺序接在后面。
- 不删除、不改写这两份文件。面板文件里非 STK 的行仍由面板名单丢弃。

`follow_ok` / `watch_ok` 分开报。一边读不了时，另一边仍然出现在 `items` 里。错误文字不带本机路径。

## 日 K 与 Yahoo

`hist` 只读详情页已经落下的日 K：缓存文件里的 `bars`，周期是 1 day、长度 1 Y、`TRADES`。不返回 `extras` 里的分时或分钟线。不调用 `reqHistoricalData`，不创建缓存目录。

`cached` 为 true 且 `count` > 0：用返回的 `bars`。`fallback` 为空。

下面三种情况 `fallback` 为 `yahoo`。区间日报把 **Yahoo 日 K** 当作指定源，不要写成引擎故障后的临时替代，也不要在引擎里再写一套 Yahoo 拉取：

- `market_cache` 里没有这只代码
- 文件在，但日 K 为空
- 文件在，但 `start` / `end` 落在缓存 `span` 外面，筛完 `count` 为 0

`start`、`end` 可省略。要写就用 `YYYY-MM-DD`，含首尾。代码无法识别，或日期写反、写错，`ok` 为 false。

缓存文件名与详情页相同：`AAPL.json`，`BRK.B` 为 `BRK_B.json`。
