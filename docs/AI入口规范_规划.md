# AI 入口规范：盘点与规划

状态：**用户 2026-12-27 四条都按推荐拍板**。步骤 1–4 已实施，待合并；试走时 Codex 和 Claude 都从入口读到了组件库规范，方案里的控件全用 `window.DeskUI`。盘点以 `093fee17` 为准，第一节写的是实施前的情况。

目标：不管哪个 AI 进来，都从同一个文件开始，按任务找到该读的规范；漏读会造成的问题，尽量由测试拦住。

## 一、现在的问题

**根因：规矩写了，但写在别的 AI 读不到的地方。** 「业务页必须 100% 用 `window.DeskUI`」写在 `.agents/rules/` 和 ADR-0019 里。`.agents/` 只有 Antigravity 会自动读规则，Claude Code 只读 `CLAUDE.md`，而 `CLAUDE.md` 没提这件事。

### 各工具自动读什么

| 工具 | 自动读 | 在本仓库实际读到 | 依据 |
|---|---|---|---|
| Claude Code | `CLAUDE.md`、`.claude/rules/`、`.claude/skills/`；有 `CLAUDE.md` 时不读 `AGENTS.md`，除非里面写了 `@AGENTS.md` | 只有巡检铁律和 F2–F7 技能，没有开发规范 | [记忆](https://code.claude.com/docs/en/memory)、[技能](https://code.claude.com/docs/en/skills) |
| Codex | 从仓库根到当前目录的 `AGENTS.md`（合计上限 32 KiB）、`.agents/skills/` | 仓库没有 `AGENTS.md`，**一条规矩都读不到**，只有 2 个技能 | [AGENTS.md](https://learn.chatgpt.com/docs/agent-configuration/agents-md)、[技能](https://learn.chatgpt.com/docs/build-skills) |
| Antigravity | 根目录 `AGENTS.md`、`GEMINI.md`，`.agents/rules/`、`.agents/skills/` | 3 份规则里只有 2 份生效（见下） | [规则](https://antigravity.google/docs/rules-workflows)、[技能](https://antigravity.google/docs/skills) |
| Gemini CLI | `GEMINI.md`；`.agents/skills/`。官方文档自称已被 Antigravity CLI 取代 | 仓库没有 `GEMINI.md`，读不到规矩 | [文档](https://geminicli.com/docs/cli/gemini-md/) |
| Cursor | 根目录 `AGENTS.md`、`CLAUDE.md`、`.cursor/rules/`、几处技能目录 | 应能读到 `CLAUDE.md` | **未核实**：官方页打不开，只有搜索摘要 |

### 读不到、矛盾、过期

1. `.agents/rules/frontend-interaction-stability.md` 缺文件头 `trigger`。按 Antigravity 文档，这种规则会被静默丢弃。现有测试只查文件在不在、关键词有没有。
2. `.agents/rules/` 的常驻规则指向仓库外的 `~/.agents/skills/…`、`~/.gemini/…`，换个工具或电脑就读不到；里面还混着 Antigravity 专用的操作。
3. 「严禁修改 `CLAUDE.md`」在 `CODE_MAP`、两份规则、`project-optimize`、`self-evolve`、引擎 README 都有。结果是没人能在 Claude Code 的入口里补上开发规范。
4. DeskUI 没有完整说明。《架构与前端统一设计准则》只有一句提到，文件头停在 `v1.28.0`；ADR-0019 列的组件少于 `desk-ui.js` 现在导出的。
5. 「业务页不放说明文字」散在 7 份文档，写法不一。`restart/engine/docs-pages.md` 还描述旧版页面。
6. 改数据库没有成文规范，只在 ADR-0019 的后果段提到「`SCHEMA` 和 `_migrate` 要同时写」。
7. 云端巡检的说法不一致：`PROJECT.md` 和《现行架构》说 2026-12-19 已停用，`claude/reports` 已删并禁止重建；`prompts/README.md`、《仓库说明》仍按在跑来写。本账号的定时任务列表里没有这三条，但只能看到本账号。

### 哪些有自动检查

| 已有测试拦 | 只写在文字里 |
|---|---|
| 报单代码只在 `trading/submit.py` | `.mcp.json` 永不进仓库 |
| 密钥、账号、个人路径 | 业务页必须用 DeskUI：只查 3 个页面 |
| 颜色字号只来自 `desk-tokens.css`、大文件行数上限 | 说明文字、过长的输入框提示：同样只查 3 个页面 |
| ADR 登记、代码索引、主干链路图不过期 | 入口文件、技能、规则是否互相连通 |
| 说明文档与代码一致 | 改数据库要同时写两处 |

现状数字：页面代码里手写的按钮、输入框、下拉、表格约 650 处（不含组件库自身），`auto_trade.html` 里用到 DeskUI 的是 0 处。CI 只跑 `restart/engine/tests` 和 gateway 的测试，根目录 `tests/` 不在 CI 里。

## 二、借鉴了谁

| 参考 | 借鉴 | 不照搬 |
|---|---|---|
| [AGENTS.md 约定](https://agents.md/) | 用这个文件名做入口，多数工具都认 | 不在子目录再放一份：各工具处理不一致 |
| [OpenAI 的工程实践](https://openai.com/index/harness-engineering/) | 入口是约 100 行的地图，细节留在 `docs/`；由 CI 查链接和过期；报错里写怎么改 | 不做定期自动清理文档的 AI |
| [Apache Airflow](https://github.com/apache/airflow/blob/main/AGENTS.md)、[Next.js](https://github.com/vercel/next.js/blob/canary/AGENTS.md) | 按任务指到文档和技能；写明「先问」和「绝不」 | 它们把细节都写进一个 2.5 万到 3.4 万字符的文件，接近 Codex 的读取上限 |
| [Kubernetes 贡献指南](https://github.com/kubernetes/community/blob/master/contributors/guide/README.md) | 入口只做索引，不复制正文 | 面向人的入门流程 |

我们自己加的：**从入口沿链接走到规范，由测试实际走一遍**。参考项目大多只查链接有没有断，查不出「链接都好，但做页面的人到不了 DeskUI」。

## 三、方案

### 1. 唯一入口：根目录 `AGENTS.md`

100 行左右，上限 200 行。只放四样：红线、任务表、通用做法（分支名、提交、验证）、规则冲突时听谁的。

| 文件 | 怎么指向入口 |
|---|---|
| `CLAUDE.md` | 加一行 `@AGENTS.md`，其余一字不改 |
| `GEMINI.md` | 默认不建；仍在用旧 Gemini CLI 才建，只写一行指向 |
| `.cursor/` | 不建，Cursor 用 `AGENTS.md` |
| `.agents/rules/` | 保留，开头指向入口；给缺文件头的那份补上 `trigger` |
| `README.md`、《仓库说明》 | 开发者一节加一个链接 |

- **红线例外允许重复。** Codex 等工具未必会点开链接，所以把 `CLAUDE.md` 里适用于所有会话的红线原文抄进 `AGENTS.md`，由测试保证两处逐字一致。
- **不影响巡检。** `CLAUDE.md` 原文不动；`AGENTS.md` 开头写明「巡检任务只按 `CLAUDE.md` 和自己的提示执行，跳过本文件」。这样无论巡检是否还在跑都成立。
- **「严禁修改 `CLAUDE.md`」改成「铁律原文不得改」**，上面第 3 条列的几处同步改，由测试守住原文。

### 2. 任务表

| 任务 | 必读 | 必跑 |
|---|---|---|
| 做页面 | 《架构与前端统一设计准则》（含新增的 DeskUI 组件清单）、ADR-0019 第 2 节、`.agents/rules/frontend-interaction-stability.md` | `node --check`、`audit_ai_ui_coverage.py --check`、DeskUI 检查、浏览器里看一遍 |
| 改下单 | ADR-0002、ADR-0026、`docs/FLOW_MAP.md` 第 2 节。区分两件事：**AI 会话绝不提交订单**；报单**代码**只能在 `trading/submit.py` | `test_no_place_order.py`、`test_submit_failclosed_and_reconcile.py`；动手前先问用户 |
| 改数据库 | 准则里新增一小节：`SCHEMA` 与 `_migrate` 同时写、老库能升级、先备份 | 用老库升级的测试 |
| 改语音 / AI 工具 | `docs/FLOW_MAP.md` 第 1 节、ADR-0025、ADR-0031 | `test_ai_ui_control_registry.py`、`test_voice_intent_router.py` |
| 发版 | `scripts/release.py` 开头的用法、`CHANGELOG.md` | `release.py check`、`sync_facts.py --check`；发布前先问用户 |
| 写巡检报告 | `CLAUDE.md`、`docs/last_run.md` | `tests/test_last_run_json.py` |

所有改代码的任务，收尾都跑 `code_index.py sync --check`、`check-flows` 和全量测试。

### 3. 技能

- 仓库自己的 9 个技能（`.claude/skills/` 6 个、`.agents/skills/` 2 个、`restart/.claude/skills/` 1 个），每个在正文开头加同一行：先读根目录 `AGENTS.md`，冲突时以它为准。新技能漏写，测试报错。
- 不搬家、不建软链接。`restart/macbook-kit` 和 `restart/starter-kit` 里的技能是归档或产品内容，不动。
- 用户电脑上的全局技能管不到，只在 `AGENTS.md` 写明：与本仓库冲突时以本仓库为准。

### 4. 改成自动检查

放进 `restart/engine/tests`，CI 会自动跑，不改 CI 配置。报错时写明怎么改。

1. **入口检查**（新脚本 `scripts/check_ai_entry.py`）：入口存在且不超长；各指向还在；链接的文件都存在；六类任务都在表里；从「做页面」能走到写有 `window.DeskUI` 的规范。
2. **红线检查**：`CLAUDE.md` 铁律原文没变，与 `AGENTS.md` 一致；`.mcp.json` 没进仓库。
3. **技能和规则检查**：技能都有那一行；`.agents/rules/` 都有有效文件头。
4. **DeskUI 清单检查**：`desk-ui.js` 导出的每个组件，准则里都要写到。
5. **DeskUI 使用检查**：新页面文件手写控件为 0；老文件记下现有数量，只许减少。输入框提示超过 6 个字、页面里的说明段落，同样处理。

第 5 项挡不住所有写法，例如用脚本逐个拼出控件，所以浏览器里看一遍仍然要做。

检查本身也要验证：在临时副本里弄断链接、删掉「做页面」一行、去掉文件头、改铁律一个字、新页面手写按钮，每种都必须报错。

## 四、分步实施

| 步骤 | 入口条件 | 做什么 | 出口标准 |
|---|---|---|---|
| 1 入口 | 用户同意本规划 | 建 `AGENTS.md`，接好各指向，改「严禁修改」的几处，技能加一行 | 检查 1–3 通过；五种破坏中的前四种都报错 |
| 2 页面规范 | 步骤 1 完成 | 准则补 DeskUI 清单和改数据库一节，更新过期文件头；散落的文案规矩改为指向准则 | 检查 4 通过；从「做页面」能走到清单 |
| 3 页面检查 | 分支 `auto-trade-list` 已合并 | 生成老文件的数量基线，加检查 5 | 新页面手写按钮会报错；现有页面全部通过 |
| 4 验收 | 步骤 1–3 完成 | 全量测试；用户同意的话，让 Codex 和 Claude 各只读试走一次「做一个新页面」 | 测试全过；开 PR，**不合并** |

不改 `auto-trade-list` 正在改的文件：`web/` 下的页面和组件库、操作手册、`CHANGELOG.md`。

**2026-12-31 并入主线后的调整**：报单口按 ADR-0041、ADR-0042 改成两处，任务表加「改自动交易」；组件清单和检查加上 `desk-ui-plan.js`；老页面的数量基线按当天主线重新记（上文的数字是盘点时的）。

## 五、用户拍板的（都按推荐）

1. **`CLAUDE.md` 加一行 `@AGENTS.md`，其余不动。** 推荐同意；不加，Claude Code 就进不了统一入口。
2. **红线在两个文件各放一份，由测试保证一致。** 推荐同意；只放一份，有的工具可能看不到。
3. **DeskUI：新页面必须用，老页面只减不增。** 推荐同意；要求老页面一次改完，约 650 处，风险大。
4. **只为 Claude Code、Codex、Antigravity、Cursor 准备入口，不建 `GEMINI.md`。** 推荐同意；还在用旧 Gemini CLI 就加上。

留给用户以后定的，不影响实施：

- 云端巡检是否已彻底停用。确认后可以另外清理过期说明。
- （已解决）铁律第 7 条原来写「金额与持仓允许出现（私有仓库）」，主线 PR 200 已改成公开仓库的写法。
