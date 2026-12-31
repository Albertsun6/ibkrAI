"""合天（后台英文名 ibkr-engine）：没有本人逐单确认就不向 IBKR 报单。

只有交易开关打开（老安装要写 IBKR_ENGINE_TRADING_ENABLED，新安装默认打开，见 ADR-0038）、本次确认已武装、且 Gateway 非只读时，
trading/submit.py 才会调用原来的 placeOrder。
"""

from __future__ import annotations

__version__ = "1.37.0"

# 导入即安装 ibapi.placeOrder 补丁（若 ibapi 已安装）。
from ibkr_engine.ib.safe_client import install_ibapi_guard

install_ibapi_guard()
