---
status: Accepted
date: 2026-12-27
decision-makers:
  - 峰哥
supersedes: []
superseded-by: []
tags: [config, onboarding, migration]
---

# ADR-0037：个人目录与程序中性默认值分离

> **一句结论**：程序只带中性默认值（`defaults/`），使用者的设置和名单放进数据目录下的 `user/`；老安装首次启动时自动复制旧设置，老账本继续用原来的归属默认值，一个字都不改。

---

## 1. 背景与问题陈述

合天原来只有一个使用者。账户模式、托管地、规则、选股名单、关注名单和程序文件混在 `config/` 里随 git 走；两位归属人和分账起始日写死在代码里。别人拿到程序会直接看到这些内容。

线上账本的 `trader.config` 是空的：起始日、默认归属从来没写进库，一直靠代码默认值补齐。直接把默认值改中性会改变老账本的历史归属。

## 2. 决策驱动因素与硬约束

- 老用户升级后账户模式、端口、名单、规则、每一行归属都不变，能退回旧版本。
- 接管失败时不得悄悄变成默认值。
- 新用户默认模拟盘、不报单，看不到任何人的名单和称呼。

## 3. 参考

| 参考 | 借鉴 | 差别 |
|---|---|---|
| [Freqtrade](https://www.freqtrade.io/en/stable/configuration/) | 个人数据集中在 `user_data`；命令行 > 环境变量 > 配置文件 | 它没有随程序带的完整默认文件；这里默认值单独成文件，个人只写差异 |
| [Home Assistant](https://www.home-assistant.io/docs/configuration/) | 设置放在独立的配置目录，不在程序里 | 它要使用者先有 `configuration.yaml`；这里个人目录空着也能启动 |
| [Jupyter](https://docs.jupyter.org/en/latest/use/jupyter-directories.html) | 按顺序找多个目录，个人的在前 | 这里只有两层，便于说清某个值从哪来 |

自己加的部分：老库与新库用标记区分默认值；接管失败就拒绝启动。这两点来自「真实账户、历史归属不能变」的约束，参考软件没有对应场景。

## 4. 备选方案

| 方案 | 优点 | 缺点 | 结论 |
|---|---|---|---|
| **A. `<数据目录>/user/`** | 已被 gitignore；实盘、模拟盘天然隔离；随数据目录一起备份搬家 | 换数据目录要一起搬 | **采纳** |
| B. `~/.config/hetian/` | 系统惯例 | 实盘、模拟盘会共用一份，容易串 | 否决 |
| C. 继续放 `config/`，靠 gitignore | 改动小 | 升级会删掉或冲突 | 否决 |
| D. 升级时从 git 历史取旧文件 | 仓库可以立刻删旧文件 | 依赖 git 历史，压缩包安装不可用 | 否决 |

## 5. 决策

**优先级**：命令行 > 环境变量 > 个人目录 > 程序默认。保持环境变量最先，因为「两处都写 live 才是实盘」和「下单开关只认环境变量」依赖它。

**搬到个人目录**：`engine.yaml` 的差异项、`order_rules.yaml`、`stock_picks.json`、`stock_dossiers.json`、`watchlist_panel.json`。

**改中性**：`account.mode: paper`；去掉托管地；`gateway_timezone` 留空表示用本机时区；`panel_auth: token`；空规则、空名单；新账本只有「我」、不分段、没有固定归属的代码；界面和 AI 提示里的称呼。

**原样保留**：`company_names_zh.yaml`、`company_profiles.json`、`universe_largecap_hv.json`（公开资料）；归属编号 `me` / `partner`（六张表里的键）；升级来源仓库；launchd 标签 `com.fengge.ibkr-engine`；`submit.py` 里两处称呼（本步不改该文件）；香港时间显示列。

**归属默认值**（`owner_defaults.py`）：建新库时写入标记 `owner.defaults=solo_v1`。没有标记的是老库，用原来的两人默认。老库不写任何东西。

**接管**（`personal.py`）：`.layout.json` 总在建库之前写下，所以有 `engine.db` 却没有它就是老安装。此时从 `config/` 复制缺的文件，不覆盖、不删除。旧 `engine.yaml` 只留下与默认不同的项。读不到旧设置就报错退出；升级守卫排在接管之前，连续两次起不来会自动退回旧版本。

**分两步删旧文件**：旧文件这次留在 `config/`，等现有安装都接管后再删。

## 6. 回退

代码退回上一版即可：旧 `config/` 没动过，账本没被改写。升级后在面板新加的关注只在 `user/watchlist_panel.json`，需要时复制回 `config/`。

## 7. 影响

- 选股、档案脚本默认写个人目录，名单更新不再经过 git。
- 快照多了 `user_files/`；旧版本程序不认识这类快照，退回后请用升级前的快照恢复。
- 旧文件仍在仓库和公开历史里。是否清理历史由使用者决定。
