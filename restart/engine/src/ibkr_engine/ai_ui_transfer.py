"""「导出、导入」的界面动作（ADR-0025）：只打开窗口。密码和文件由用户自己填、自己点，不经过 AI。"""

from __future__ import annotations

import re
from typing import Any

ACTION_ID = "transfer.open"

SPEC: dict[str, Any] = {
    "action_id": ACTION_ID,
    "scope": "global",
    "target_pages": ("all",),
    "safety_level": "pure_ui",
    "ui_side_effect": None,
    "doc_title": "打开导出或导入窗口，把合天的数据和密钥搬到另一台电脑（只打开，由用户自己设密码）",
    "highlight_target": "#transfer-link",
    "narration_tpl": "说「导出」会打开窗口，设好密码后文件存到桌面；新电脑上说「导入」，选文件、输密码就搬过去。",
    "params_schema": {"direction": {"type": "enum", "choices": ("export", "import"), "required": True}},
    "require_any": (),
}

SCHEMA_PROPS: dict[str, Any] = {
    "direction": {"type": "string", "enum": ["export", "import"], "description": "transfer.open：导出到桌面，还是从文件导入"},
}

TOOL_HINT = (
    "用户说导出、备份或导入合天的数据、设置、密钥，或说换电脑时用 transfer.open，direction 填 export 或 import；只打开窗口，"
    "密码由用户自己在窗口里输，不要问密码，也不能说已经导出或导入。用户说导出表格、CSV 时不用它。"
)

_WHAT = r"(?:一下)?(?:我的|合天的?|所有|全部)*(?:数据|设置|账本|资料|备份|备份文件)?"
_SAY = {
    "export": re.compile(rf"^(?:请|帮我|我要|我想)*(?:打开)?(?:导出|备份){_WHAT}$"),
    "import": re.compile(rf"^(?:请|帮我|我要|我想)*(?:打开)?(?:导入|恢复备份|恢复数据){_WHAT}$"),
}


def match_spoken(text: str) -> tuple[str, dict[str, Any], str] | None:
    for direction, pattern in _SAY.items():
        if pattern.match(text):
            return (ACTION_ID, {"direction": direction}, "打开" + ("导出" if direction == "export" else "导入"))
    return None
