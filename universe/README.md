# 候选池与合约 ID

- `contracts.json`：大盘 ETF、板块 ETF、VIX 系列指数的 IBKR 合约 ID（search_contracts 一次查好，运行时直接用）。
- `core.csv`：选股候选池，单次筛选 ≤ 60 个标的。列：symbol, group, note。持仓标的运行时从账户读取，不写在这里。
