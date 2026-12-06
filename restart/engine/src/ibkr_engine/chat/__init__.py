"""对话下单。只把一句话收成草稿数据，不引用报单入口。"""

from ibkr_engine.chat.service import handle_sentence

__all__ = ["handle_sentence"]
