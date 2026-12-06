"""只读新闻聚合。不报单，不发 webhook。

例程若要引用结论，读数据目录里的 ``news_push.json``（助手命令 ``news`` 返回的就是这份），
或调用 ``format_news_push``。把短文交给 Grok Bot 不在这个包里做。
"""

from ibkr_engine.news.push import format_news_push
from ibkr_engine.news.service import NewsService

__all__ = ["NewsService", "format_news_push"]
