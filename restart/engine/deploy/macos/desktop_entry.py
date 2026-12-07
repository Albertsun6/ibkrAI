"""macOS 双击入口与打包后独立的 MCP 标准输入输出入口。"""

import sys


if __name__ == "__main__":
    if sys.argv[1:] == ["--mcp-helper"]:
        from ibkr_engine.mcp_readonly import main
    else:
        from ibkr_engine.desktop_app import main

    main()
