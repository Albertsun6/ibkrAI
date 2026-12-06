"""面板页面类型。列表页走统一表格，其它类型只登记，不在这里重写。"""

from ibkr_engine.web.pages.catalog import PANEL_PAGES, page_by_id, pages_of_kind

__all__ = ["PANEL_PAGES", "page_by_id", "pages_of_kind"]
