"""真实持仓只读通道（独立包、独立进程）。

硬性规则：
- 只读：只用 IBKR Flex Web Service（报表接口，本身不能下单）或峰哥手动录入的 CSV；
- 不 import fengge 的任何模块（尤其是下单相关的 orders / guard / ibkr_client / paper_only），
  也不 import ib_async；下单代码也不 import 本包；
- 唯一产出是一份持仓快照文件 data/holdings/snapshot.json，供简报（持仓体检、期权到期提醒）读取；
- 快照里不保存账户号码。
tests/test_isolation.py 用静态检查保证以上几点。
"""

__all__ = ["flex", "manual", "snapshot", "cli"]
