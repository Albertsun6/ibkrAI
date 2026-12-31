---
trigger: always_on
---

> 入口是仓库根目录 `AGENTS.md`，冲突时以它为准。

# Branch Hygiene, Local Sync & Post-Task Self-Evolution Rules

## 1. Pre-Task Branch & Worktree Unity
Before starting feature or bugfix work (and before creating or reusing a git worktree):
1. Check `git worktree list`, `git -C ~/code/ibkrAI status --short`, and `git branch -a --no-merged origin/main`.
2. Exclude dedicated automated branches (`origin/claude/reports`, per `CLAUDE.md`) and archived historical branches (`origin/cursor/*` older than 30 days) from feature merges.
3. Never fork a new worktree off a stale `origin/main` when active unmerged commits or uncommitted WIP exist in `~/code/ibkrAI` or a sibling `feat/*` branch. Base off or unify the active branch first so work does not diverge.
4. **Zero-Touch Branching**: If a conversation starts directly inside `~/code/ibkrAI` (`main`), never edit code directly there (it serves live `8787`); automatically create and work inside `~/.gemini/antigravity/worktrees/ibkrAI/feat-<slug>` off `origin/main` before making edits so the user never has to create branches manually.

## 2. Unified Release, Proactive Wrap-Up & Local Live Environment Sync
- **Proactive Wrap-Up Ask**: As soon as a feature/bugfix milestone finishes local tests + (if UI) right-pane sandbox E2E verification, proactively ask the user in one line whether to execute `session-wrapup` (`~/.agents/skills/session-wrapup/SKILL.md`).
- Whenever the user confirms wrap-up or asks to ship/publish/release ("收尾" / "发布" / "合并" / "上线"), read and execute `~/.agents/skills/session-wrapup/SKILL.md` (ending with a ready-to-paste next-session handover prompt):
1. Audit all active local branches and `~/code/ibkrAI` WIP so no parallel feature branch is left stranded.
2. Run `node --check` on all `restart/engine/src/ibkr_engine/web/static/*.js` and the full `pytest` suite (`0` failures), open/update a PR to `main`, wait for GitHub Actions `engine pytest` green, and squash-merge to `origin/main` (standing owner authorization 2026-12-05: `gh pr merge <num> --squash --delete-branch --admin` may be executed automatically once all local tests and CI `engine pytest` pass, without pausing for per-PR review approval).
3. Immediately sync `~/code/ibkrAI` onto the unified `origin/main`:
   - Stash tracked diffs only (`git stash push -m "pre-unify-backup"` — never `-u`, to leave untracked runtime `state/*.db` and `.env` untouched).
   - Fast-forward/checkout `main` to `origin/main`.
   - Restart local live engine: `launchctl kickstart -k "gui/$(id -u)/com.fengge.ibkr-engine"` and verify `http://127.0.0.1:8787/healthz`.
   - 凡涉及 `restart/engine/scripts/local_stt*` 或语音唤醒协议变更时，同步重启 `launchctl kickstart -k "gui/$(id -u)/com.fengge.ibkr-local-stt"` 并校验 `127.0.0.1:18081` 唤醒词就绪状态。
   - Prune merged local branches and obsolete worktrees safely.

## 3. Repository Structural & Safety Gates
- **Protected root files**: Never change the 铁律 section of root `CLAUDE.md` without explicit user approval (guarded by `scripts/check_ai_entry.py`), and never commit `.mcp.json`. Put Antigravity customizations in `.agents/rules/` and `.agents/skills/`.
- **Order boundary**: `placeOrder(`, `.transmit = True`, and `reqGlobalCancel(` may ONLY appear in `restart/engine/src/ibkr_engine/trading/submit.py`; the auto-trade process has its own exit in `restart/papertrader/src/papertrader/` (every send goes through `guard.py`, ADR-0041/0042).
- **File size gates**: Keep `runtime.py < 2100` lines (ratchet `< 1780`), `web/app.py < 480` lines, `web/static/desk.js < 1390` lines. Extract new route/runtime cohesive groups into `web/routes_*.py` and `engine_*.py`.
- **Frontend gates**: Every JS `esc()` must delegate to `window.DeskCore.esc` or escape `'` as `&#39;`; `desk.css` forbids `font-size: 11px`/`12px` and keeps `10px` count == 1; business pages contain no prose paragraphs; 持仓（`#books-tbl`）与选股（`#desk-tbl`）共用 `DeskTable` 统一列表规范，涉及「列表页」列/行操作调整时须同步核查两处及 `table_config.py`。
  - **主题 Token 单一真源**：所有子样式表必须 100% 继承 `desk-tokens.css`，严禁在其它 `.css` 的任何选择器中重声明 `--c-*`、`--fs-*`、`--fw-*`、`--lb-*` 变量。
  - **页面文案、组件库优先（`window.DeskUI`）与顶部 `≤ 2` 行**：见 `docs/架构与前端统一设计准则.md` 第七、八节。
- **ADR 架构决策门禁**：涉及运行拓扑、资金与安全红线、多引擎/路由协议或跨模块持久契约的重大决策，须按 `docs/adr/template.md` 在 `docs/adr/` 新建编号 ADR 并更新 `docs/adr/README.md` 索引，严禁原地改写已采纳 ADR 的历史结论。

## 4. Mandatory Post-Task Self-Evolution
At the end of every non-trivial task (especially after user feedback, merge friction, or test regressions), run the `.agents/skills/self-evolve/SKILL.md` 3-step retrospective:
1. Identify any repeatable blind spot, friction, or user correction.
2. Persist the highest-leverage prevention (pytest gate > helper/script > `.agents/rules/` > `.agents/skills/` > `~/.gemini/GEMINI.md`) without bloating existing rules.
3. Report in 1 concise line what was evolved (or confirm no new rule was needed).
- **Heterogeneous CLI Review & Pre-Code Sign-Off (Tier-Aligned)**: Align strictly with `dev-workflow` v1.7 to avoid duplicate pre/post review latency:
  - **L-tier only** (cross-module architecture/topology, order/fund safety boundary `submit.py`, persistent contract ADR): run `python3 ~/.agents/skills/dev-workflow/scripts/triad_review.py plan-review --repo . --spec-file <spec>` for fast concurrent Claude+Codex read-only plan review and merge with Spec/prototype into a single pre-code user sign-off.
  - **M-tier** (routine feature/UI/bugfix): skip pre-code CLI dual review only; when introducing a new UI layout/interaction flow or an ambiguous contract with trade-offs, still complete a single combined pre-code prototype/sample + acceptance-boundary sign-off, and enforce post-code `triad_review.py review` as the hard gate.
  - **S-tier** (small fix): pre-code tiering is an estimate only; after edits and before wrap-up, run `triad_review.py classify --repo . --require-s` against the final diff (if exit `10`, upgrade to at least M-tier and run `triad_review.py review`).
- **Right-Pane Browser E2E Verification**: For UI/interaction changes or when asked to open/test in the right pane, run a local/sandbox server if needed and delegate visual UI testing to the built-in browser subagent (`invoke_subagent` with `TypeName="browser"`, `Model="flash"`) — never claim inability to control the browser; when an approved UI prototype exists, inspect the real browser screenshots via `read_file` side-by-side against the prototype (and ensure `?v={{ asset_v() }}` cache-busting on modified static assets) before declaring completion or asking for wrap-up.
- **Research-First（先调研再发展）**: Before designing any new strategy, architecture, feature, or doc refactor, first research industry benchmarks and best practices, then iterate from proven frameworks rather than inventing from scratch.
- **Multi-Requirement Batch & Prototype-First**: Align multi-requirement lists one by one and start batch/parallel execution only after final user sign-off; for UI layout changes, deliver an interactive HTML prototype artifact for visual approval before modifying production UI code.
