---
trigger: always_on
---

# 代码快速定位与省 Token 规范（L0 路由）

1. **先查坐标，禁盲目扫盘**：定位路由、SQLite 表、类/函数、前端模块或业务功能时，优先执行：
   `python3 scripts/code_index.py locate "<路由/表名/符号/关键词>"`
   仅在需要查看业务全景或安全红线时按需查阅 `.agents/CODE_MAP.md`。
2. **大文件只读行号切片**：任何 `> 500` 行的 `.py` / `.js` 文件，先执行：
   `python3 scripts/code_index.py outline <相对路径>`
   拿到精确行号后用 `read_file(StartLine, EndLine)` 局部读取，禁止整文件吞入。
3. **最小影响面快测**：修改模块后先运行 `python3 scripts/code_index.py impact <相对路径>` 获取上游调用方与最小 `pytest` 子集快速验证，收尾前再跑全量门禁。
4. **索引零漂移**：凡增删或重命名源码 `.py`/`.js`、HTTP/WS 路由、SQLite 表或编号 ADR，提交前必跑：
   `python3 scripts/code_index.py sync --write`
5. **受保护边界**：严禁修改 `CLAUDE.md`，严禁提交 `.mcp.json`，报单写入口物理唯一限制在 `restart/engine/src/ibkr_engine/trading/submit.py`。
