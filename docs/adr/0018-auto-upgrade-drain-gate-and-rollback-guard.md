---
status: Accepted
date: 2026-12-10
decision-makers:
  - 峰哥
supersedes: []
superseded-by: []
tags:
  - auto-upgrade
  - runtime-lifecycle
  - safety-gate
  - rollback
---

# ADR-0018：合天双时机自动快进升级、原子排空闸门与冷启动回滚架构

> **一句结论**：在确保实盘报单/核对态零中断与不破坏本地运行数据的前提下，采用「离体 `git worktree` 预检 + 原子排空闸门（`503`）+ `tomllib` 依赖差分免 `pip` + `os.execv` 原地重启 + 冷启动二次崩溃 `git reset --keep` 自动回滚封禁」方案，放弃在活工作区内直接 `git pull --hard` 与盲目强杀进程方案。

---

## 1. 背景与问题陈述（Context & Problem Statement）

合天（`ibkr-engine`）通过 macOS `launchd`（`KeepAlive=true`、`ThrottleInterval=10`）长期常驻运行于 `127.0.0.1:8787`，用户每日通过浏览器打开桌面面板看盘与交易。此前每次合入 `origin/main` 后都需要人工在终端执行 `git pull` 与 `launchctl kickstart -k`，体验割裂；而若简单地在活工作区内 `git pull` 并直接退出进程，会带来五类高危风险：
1. 引擎存在 260+ 处函数内延迟导入，合并与重启窗口内旧进程可能混入新版模块；
2. 仅依赖客户端上报无法防范多标签页/AI 入口并发下单造成的 TOCTOU 竞态；
3. 常规版本号递增会改动 `pyproject.toml`，若盲目运行 `pip install` 既拖慢升级又引入静默供应链风险；
4. 新版本若在启动阶段崩溃，`launchd` 会每 10 秒循环拉起坏版本；
5. SSE/WebSocket 长连接可能拖住 Uvicorn 优雅停机导致重启死锁。

---

## 2. 决策驱动因素与硬约束（Decision Drivers）

- **安全 / 资金红线**：绝不触碰 `trading/submit.py` 唯一报单边界；严禁在活跃下单预览、在途提交或券商中间态委托（`PendingSubmit`/`PendingCancel`/`ApiPending`）期间重启引擎；写接口强制校验 `strict_csrf=True` + 同源 + `origin` 仓库白名单。
- **延迟 / 性能 / 稳定性要求**：常规纯代码与静态资源升级免 `pip`，2 秒内完成无感切换；重启前必须优雅断开 IB Gateway `clientId=71` 与落盘 SQLite WAL；规避 `launchd` 10 秒 `ThrottleInterval` 延迟。
- **运维成本 / 单人使用体验约束**：兼容现役 `~/code/ibkrAI` 独立 `.git` 主仓目录与 `launchd` / `scripts/run.sh` 两种启动方式，绝不破坏未跟踪的 `data/*.db` 与 `.env`。
- **与既有模块或测试门禁的兼容性**：保留 `/api/version`、`#version-info-box` 与底栏 `.ver-badge` 契约，不破坏 `test_version_management.py`、`test_no_place_order.py` 与 `test_structural_unification.py`。

---

## 3. 备选方案对比（Considered Options）

| 方案 | 核心思路 | 优点 | 缺点与风险 | 结论 |
|---|---|---|---|---|
| **方案 A（入选）** | 离体临时 `worktree` 子进程 `import` 预检 → 跨进程 `flock` + 原子排空闸门（`503`）→ `git merge --ff-only <target_sha>` → 3 秒优雅停机 + `os.execv` 原地重启 → `boot_id` 探活与二次冷启动失败 `git reset --keep` 自动回滚封禁 | 零混合导入窗口；兼容现役 `~/code/ibkrAI` 与 `launchd` 无 10 秒重启惩罚；代码损坏自动回滚封禁不死循环；常规升级免 `pip` 秒级完成 | 需要维护 `auto_update.json` 持久化状态与 `upgrade.lock` 跨进程锁 | **采纳** |
| **方案 B（否决）** | 活工作区直接 `git pull --ff-only` 后 `sys.exit(0)` 依赖 `launchd` 拉起 | 实现简单 | 存在延迟导入混版窗口、TOCTOU 交易中断、10 秒 `ThrottleInterval` 惩罚与崩溃重启死循环 | 否决 |
| **方案 C（保留观察）** | 全量蓝绿多目录与独立 `.venv` 软链接切换 | 依赖隔离彻底 | 需改造 `com.fengge.ibkr-engine.plist`、`session-wrapup` 与单机多套虚拟环境磁盘开销，与当前单人工作流收益不匹配 | 暂不采用 |

---

## 4. 最终决策与理由（Decision Outcome）

1. **双时机触发 + 三处人工入口**：
   - 自动触发：引擎冷启动（首轮 `tick` 健康确认后异步检测）+ 浏览器新会话首次打开（`sessionStorage` 标记 + 服务端 45 秒 `fetch` 防抖缓存调用 `POST /api/system/update/auto-boot`）；支持持久化开关 `auto_upgrade_on_open` / `auto_upgrade_on_startup`（`data_dir/auto_update.json`）及环境变量 `IBKR_ENGINE_AUTO_UPGRADE=0` 全局禁用。
   - 人工入口：`#status`「系统版本与自动升级」卡片、全站底栏左下角版本栏（`↻` 检测 + `↑ 升级` 胶囊）、`Cmd+K` 命令面板（`>更新`）。
2. **五道硬安全防线**：
   - **资格与来源守卫**：仅允许独立 `.git` 目录（默认保护开发 `git worktree` 不被自动覆盖）、`main` 分支、受跟踪文件干净且 `origin` 匹配 `Albertsun6/ibkrAI` 白名单的仓库升级；人工 `apply` 绑定 `expected_sha`，远端变动返回 `409`。
   - **第三方依赖 TOML 精准差分**：用 `tomllib` 对比 `HEAD` 与 `origin/main` 的 `restart/engine/pyproject.toml` `[project].dependencies`；依赖未变免跑 `pip`；新增第三方依赖时自动模式暂缓并转为人工确认。
   - **离体预检**：合并前在 `<data_dir>/upgrade_stage` 建立临时 detached `worktree` 并以子进程运行 `import ibkr_engine, ibkr_engine.version_info, ibkr_engine.web.app`，失败即封禁该 SHA，零污染主工作区。
   - **原子排空闸门**：`fcntl.flock` 单飞锁 + 进程内闸门锁统一校验服务端真值（`_DRAFT_ACTION_INFLIGHT`、`OrderPreviewStore.has_active()`、`OrderActionPreviewStore.has_active_or_pending()`、券商 `PendingSubmit`/`PendingCancel`/`ApiPending` 中间态挂单）、自动交易在跑或 15 分钟内要开始（`Paper.holding`），及前端 `client_busy`；放行后原子置 `_UPGRADE_DRAINING=True`，`guard_panel_write` 对新交易写请求返回 `503`。
   - **优雅原地重启与冷启动崩溃回滚**：Uvicorn 设置 `timeout_graceful_shutdown=3`，优雅停机释放 `clientId=71` 与 SQLite WAL 后由 `__main__.py` 执行 `os.execv` 原地替换进程镜像；`/healthz` 输出进程唯一 `boot_id` 供前端校验刷新；若 `pending_upgrade` 连续 2 次冷启动未达健康态，启动前自动 `git reset --keep <old_sha>` 回滚并封禁坏 SHA。

---

## 5. 影响、后果与风险缓解（Consequences）

- **正向收益**：每次打开合天即可自动保持最新主干版本，同时保留随时人工检测与一键升级能力；实盘交易零中断，坏提交自动拦截或回滚保活。
- **引入的新复杂度或代价**：新增 `auto_updater.py`、`auto-update.js` 及 5 条 `/api/system/update/*` 路由，数据目录新增 `auto_update.json` 与 `upgrade.lock`。
- **针对性缓解措施**：所有升级写接口纳入 `test_structural_unification.py` 严格 CSRF `403` 守门；单测使用 `tmp_path` 本地裸仓全链路验证所有分支、忙碌、预检失败与二次崩溃回滚路径。

---

## 6. 跨模型 / 异构评审结论（可选）

- **Claude 只读架构评审**：指出延迟导入混版窗口、TOCTOU 排空闸门、冷启动崩溃循环与长连接阻塞停机风险，已全部通过离体预检、`_UPGRADE_DRAINING` `503` 闸门、`pending_upgrade` 二次失败回滚封禁与 `timeout_graceful_shutdown=3` 落地闭环。
- **Codex 只读安全评审**：指出 `OrderActionPreviewStore._pending_actions` 需纳入忙碌检查、跨进程锁与 `expected_sha` 绑定、以及 `git reset --keep` 替代 `--hard`，已全部采纳实现。

---

## 7. 可证伪的验证门禁（Verification & Gates）

- [x] `restart/engine/tests/test_auto_updater.py` 全绿（含 45s 缓存、依赖差分、4 项交易忙碌、`503` 排空闸门、离体预检拦截、二次冷启动回滚、`boot_id` 与 Node VM 前端测试）；
- [x] `test_structural_unification.py` 校验 4 条 `/api/system/update/*` 写路由严格 CSRF `403`、ADR 索引完整、前端 `esc()` 与 CSS Token 守门全绿；
- [x] 独立沙盒仓库与端口 `18787` 真实浏览器 E2E 验证人工检测、`git merge --ff-only`、`os.execv` 原地重启与 `/healthz` 新 `boot_id` 自动刷新。

---

## 8. 重开条件（Reopen Triggers）

1. 若未来合天升级频率引入大量 C 扩展/第三方 PyPI 依赖且需在线热回滚虚拟环境，则重开评估引入独立版本目录与独立 `.venv` 蓝绿切换（方案 C）；
2. 若未来引入多机/远端无 Git 目录的打包分发（如 PyInstaller / `.app`），则新开 ADR 替代基于 Git 快进的升级协议。

---

## 9. 关联文档与代码指针

- 关联规格 / 手册：半页规格卡 `auto_upgrade_spec.md`、`docs/adr/README.md`
- 关键实现文件：`restart/engine/src/ibkr_engine/auto_updater.py`、`restart/engine/src/ibkr_engine/__main__.py`、`restart/engine/src/ibkr_engine/web/routes_diagnostics.py`、`restart/engine/src/ibkr_engine/web/http_helpers.py`、`restart/engine/src/ibkr_engine/web/static/auto-update.js`
- 关联测试文件：`restart/engine/tests/test_auto_updater.py`、`restart/engine/tests/test_structural_unification.py`
