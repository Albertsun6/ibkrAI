"""面板页面目录。kind 只有 list / summary / chart / doc 四种。"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class PanelPage:
    page_id: str
    title: str
    kind: str


# 顺序就是导航顺序。名称对照并进说明页，腾出「状态」。
PANEL_PAGES: tuple[PanelPage, ...] = (
    PanelPage("overview", "账户概览", "summary"),
    PanelPage("positions", "持仓", "list"),
    PanelPage("orders", "挂单", "list"),
    PanelPage("fills", "成交", "list"),
    PanelPage("drafts", "挂单草稿", "list"),
    PanelPage("ai-drafts", "AI 草稿", "list"),
    PanelPage("risk", "保证金提醒", "summary"),
    PanelPage("pacing", "出站节奏", "summary"),
    PanelPage("returns", "收益曲线", "chart"),
    PanelPage("reports", "日报", "doc"),
    PanelPage("news", "新闻", "list"),
    PanelPage("picks", "选股", "list"),
    PanelPage("follow", "关注", "list"),
    PanelPage("status", "状态", "summary"),
    PanelPage("help", "说明", "doc"),
)


def page_by_id(page_id: str) -> PanelPage | None:
    for page in PANEL_PAGES:
        if page.page_id == page_id:
            return page
    return None


def pages_of_kind(kind: str) -> tuple[PanelPage, ...]:
    return tuple(page for page in PANEL_PAGES if page.kind == kind)
