# 合天 0.2.3 Mac 桌面包

构建目标为 Apple Silicon Mac。使用者在同机 TWS 或 IB Gateway 中登录并启用 API 套接字。首次安装默认 TWS 模拟盘。TWS 默认模拟盘端口为 7497、实盘为 7496，IB Gateway 分别为 4002、4001。首次联调勾选 Read-Only API。应用会核对唯一账户与模式，每次连接均须完成持仓和挂单对账后，再由使用者主动确认是否启用本次交易。

## 从干净源码构建公开包

准备一台 Apple Silicon Mac、原生 arm64 的 Python 3.12（命令名 `python3.12`）和 macOS 命令行工具。在仓库根目录执行：

```bash
bash restart/engine/scripts/build-mac.sh
```

脚本在系统临时目录新建虚拟环境，从 PyPI 安装 [锁定的构建依赖](requirements-build.lock) 并校验 SHA-256，随后打包。首次构建需联网获取这些 wheel。源码自带 TWS API 10.50.02。目标使用者无需安装 Python、构建工具或 SDK。原有源码部署仍按引擎的安装说明运行。

公开包默认没有云项目地址和密钥，只使用桌面专用预设与 [公开公司示例](../../config/stock_picks.example.json)。公司列表和中英文名称表来自同一个示例，数据日期随名单提供。本机 `.env`、实际选股、自选、引擎配置、用户账本、钥匙串和本机的云项目选择不参与生成公开种子。源部署继续使用原配置和业务规则。

离线个股详情保留来源仓库截至 2026-12-02 整理的 35 家公司简介、SEC 文件引用，以及 ANT、SPCX、SNDK、IBKR 四份结构化财报档案。流动性评分使用同一批 300 个历史样本的日均成交额、成交量和价差分布，发行数据省略股票代码与排名。四条模拟新闻样本仅供演示模式使用。

这些公开输入在 `deploy/macos/build_resources.py` 中按文件名与 SHA-256 登记。可以直接用完整源码 ZIP 中的原文件构建。工作区存在个人改动时，脚本尝试读取本地 Git 提交中内容一致的已审核版本；若没有匹配内容，会列出需要恢复或复核的输入。更新公开资料时请检查财报来源、公开字段和日期，然后一并更新摘要与预期。网页模板及静态资源按 `deploy/macos/web-assets.txt` 逐项收录。

只验证锁定的环境、SDK 和发行资源，可以运行 `bash restart/engine/scripts/build-mac.sh --check`。已准备好相同锁定版本的独立环境，可设置 `BUILD_PYTHON` 指向其 Python 解释器。只读 API 用于开发验证时无需在 TWS 里开启报单权限。

### 断网构建

先在联网的 Apple Silicon 构建机准备与目标兼容的 Python 3.12 wheel 目录，转移到离线机后指定路径：

```bash
python3.12 -m venv /tmp/hetian-wheel-download
/tmp/hetian-wheel-download/bin/python -m pip download --only-binary=:all: --require-hashes \
  -r restart/engine/deploy/macos/requirements-build.lock -d /tmp/hetian-wheels
BUILD_WHEELHOUSE=/tmp/hetian-wheels bash restart/engine/scripts/build-mac.sh
```

可执行文件自带运行所需的 IBKR Python 客户端，ZIP 另有 `restart/engine/vendor/ibapi-10.50.02/` 源码目录和来源说明，便于检查或在已准备好依赖的环境离线使用。

### 构建指定云项目的运营包

运营者将 [云连接示例](../../config/desktop-cloud.example.json) 复制到 `restart/engine/.local/desktop-cloud.json`，只填写所运营项目的 HTTPS 地址和 `sb_publishable_` 公开密钥，随后显式运行：

```bash
bash restart/engine/scripts/build-mac.sh --with-cloud
```

也可以在 `--with-cloud` 后给出配置文件路径。原先设置了 `DESKTOP_CLOUD_CONFIG` 的构建任务，需在原命令后加上 `--with-cloud`，这时会读取该变量指定的文件。常规公开构建独立于这个变量。安装包收件人可查看运营版的这两个公开字段。运营者在 Supabase 控制台配置邮件投递和访问策略，完成两个不同账户的隔离验证。[运营部署说明](../supabase/README.md)

产物默认位于仓库根目录的 `dist/合天.app.zip` 和 `dist/合天.app.zip.sha256`。设置 `DESKTOP_DIST_DIR` 可为两种发行包指定不同目录。脚本核对应用版本、临时签名、MCP 标准输入输出、种子字段和 ZIP 完整性。

## 安装和更新

解压 ZIP，将「合天」拖进应用程序目录，双击应用。收到临时签名的内测包后，可以运行 `shasum -a 256 -c 合天.app.zip.sha256` 核对包的完整性，并通过可信渠道核对散列值。macOS 若提示无法验证开发者，按 Apple 对受信任应用给出的首次打开流程操作。[Apple 首次打开说明](https://support.apple.com/zh-cn/102445)

升级前在应用中创建并验证最新备份，退出应用，替换应用程序目录中的旧版本后重新打开。向客户分发前应确认上游程序再分发授权，并随交付履行实际版本的 GPL 和相应源码要求。IBKR 已在 10.49 起采用 GPL，包内可查阅所带第三方许可证。[IBKR 版本说明](https://www.ibkrguides.com/releasenotes/prod-2026.htm)
