---
name: self-evolve
description: Post-task retrospective and self-evolution workflow. Trigger at the end of every non-trivial coding, release, or debugging task to distill repeatable lessons into tests, rules, or skills without bloating context.
---

> 先读仓库根目录 `AGENTS.md` 并遵守；与本技能冲突时以它为准。

# Post-Task Self-Evolution Procedure

Run this lightweight 3-step check before delivering the final summary of any substantive task.

## Step 1: Spot Repeatable Friction
Ask three concrete questions about the task just completed:
1. **Did the user correct a workflow or assumption?** (e.g., missed unmerged local branches, forgot to restart local service, wrong contract)
2. **Did a hidden structural gate or merge conflict surprise us?** (e.g., line-count limit, `esc()` single-quote check, dual order-type support)
3. **Will a future session hit the exact same trap if nothing changes?**

If the answer to all three is **No**, skip editing rules/skills and finish cleanly. Never invent rules just to look busy.

## Step 2: Pick the Highest-Leverage Persistence Layer
Always prefer the strongest, lowest-token mechanism:
1. **Automated test gate (`pytest`)** — best for code invariants, API contracts, and UI contracts.
2. **Workspace rule (`.agents/rules/*.md`)** — for repo-specific engineering/release habits (never change the 铁律 section of root `CLAUDE.md`, never commit `.mcp.json`).
3. **Reusable skill (`.agents/skills/*/SKILL.md`)** — for multi-step repeatable workflows.
4. **Global user rules (`~/.gemini/GEMINI.md`)** — only for cross-repo habits the user explicitly wants everywhere.

## Step 3: Compact & Report
- **Compact, don't pile**: Merge overlapping bullets and prune obsolete notes so rules stay short and sharp.
- **Verify safety**: Confirm `python3 scripts/check_ai_entry.py` and the tests still pass.
- **Report in 1 line**: Mention what evolved in the final reply (e.g., "自我进化：已将分支巡检、发布同步本地服务与任务后复盘沉淀为 `.agents/rules/branch-hygiene-and-evolution.md` 与 `self-evolve` skill").
