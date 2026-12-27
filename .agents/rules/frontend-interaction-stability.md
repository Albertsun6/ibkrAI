---
trigger: always_on
---

> 入口是仓库根目录 `AGENTS.md`，冲突时以它为准。

# 前端交互稳定与零抖动五大原则

所有前端行情看板、持仓/订单工作台、个股详情与筛选模块的开发与评审，必须严格遵守以下五项工程原则（由 `restart/engine/tests/test_frontend_interaction_stability.py` 自动化门禁守护）：

## 1. DOM 节点稳定与悬停冻序原则
- **严禁高频整块 `innerHTML` 销毁交互目标**：由实时 WS `quotes` / `snapshot` / `options` 驱动的表格与交互工具栏，必须按唯一业务行键通过 `DeskCore.patchTableBody`（或 `DeskCore.patchHtmlIfChanged`）原地差量复用 `<tr>` / `<td>` / 文本容器与未变更按钮，并保留进行中的 `td-flash-up` / `td-flash-down` 动画类。
- **悬停冻序与指针保护**：鼠标悬停在实时排序表体期间（`DeskCore.isTableHovering`），仅原地刷新单元格数值，冻结跨行重排直至鼠标移出（`mouseleave`）；指针按下期间（`pointerdown` → `pointerup`），延后一切结构性增删重排到 `pointerup` 后的 `setTimeout(..., 0)` 宏任务冲刷（绝不在 `pointerup` 同步拆 DOM），并在 `pointercancel` / `blur` / `visibilitychange` 兜底释放。

## 2. 0ms 本地反馈与网络/布局解耦原则
- **切行即时响应、零串标**：鼠标点击列表行时 0ms 原地切换 `.sel` 高亮；若右侧详情抽屉已展开，立即 0ms 用本地已缓存报价/持仓/指标同步切换整套头/价/持仓/交易按钮/BBO（缺值显示 `--`，`reason`/`pending` 必须校验 `matchedBook`，绝不残留上一个标的的数据）。
- **双击窗与网络节流守门**：仅将「展开折叠右侧栏」和「网络订阅/拉数」留在双击判定窗之后执行（保持 `ROW_CLICK_MS = 450` 与 `test_issue206` 零请求契约）；盘前/休市 `open == null` 等正常缺值字段必须带 `30s` TTL，禁止每次切行重复请求 `/api/stock/{symbol}`。

## 3. 首屏与实时态秩序同源原则
- **全量目录解析排序键 + 确定性次级键**：`sorted()` 必须从完整列目录（如 `positionCatalog` / `orderCatalog`）解析 `sortState.key`，即使默认排序列（如 `mv`）被用户隐藏也不得退化为透传数组顺序；公共排序器 `DeskTable.sortRows` 内置确定性次级键（等值与空值不依赖输入顺序）；手工序未登记仓位与期权键（规范化 `strike`/`expiry` 且兼容旧 `desk.posRowOrder`）同样保持确定性顺序。
- **配置回填与快照单调性**：`DeskTable.hydrateRemote` 必须对规范化配置做内容比对，一致时零 `emit()`；HTTP 兜底 `/api/snapshot` 不得覆盖在途期间已生效的更新 WS 快照。

## 4. 共享总线单次 ingest 与单帧单绘原则
- **一次 merge、全局分发**：WS `quotes` 推送在总线入口只调用一次 `DeskTable.ingestQuotes(msg)`，产出含 `flashes`、`anyChanged`、`bboChanged`、`changedSymbols` 的批次对象并共享给 `DeskPanel` 与 `DeskBooks`，消除后置消费者 `flashes` 丢失与纯 BBO 变化漏刷。
- **非活跃静默与去重**：非当前可见页面仅更新内存状态，不写入隐藏 DOM；单条行情或快照对同一详情区域至多触发一次重绘，严禁 `DeskBooks` / `DeskPanel` / `WatchlistPage` 跨模块回环重绘整表。

## 5. 异步请求有序性与可证伪回归门禁原则
- **并发请求防倒序与离页校验**：凡可连续切换标的/筛选/页签的异步请求（期权链、订单追溯、订单归档、账本对账、关注搜索），必须携带递增序号 `seq` 或 `AbortController`，在回写 DOM 与重新订阅前校验 `seq` 与当前激活视图归属。
- **Red-First 行为验收**：禁止仅靠源码字符串拼凑或假节点跳过验收；关键竞态（`mousedown->tick->mouseup`、双击插帧、隐藏列刷新反序、A/B 倒序覆盖）必须先在基线失败、修复转绿，并经过真实浏览器 E2E 校验。
