# 给 AI 助手看的安装说明

读这份说明的是能在用户 Mac 上运行命令的 AI 助手。目标：装好合天，把旧电脑的数据导进来，连上 IB Gateway。

合天是在本机运行的盈透证券（IBKR）交易面板，开源，网页界面。

## 规矩

- 先告诉用户你要做哪几步，得到同意再开始。
- **不要问、不要读、不要记录**密码、验证码、API 密钥。需要输入时，请用户自己在窗口里输；这时不要截屏，也不要控制那个页面。
- 不要打开或解密 `.hetian` 文件，里面有用户的全部密钥。
- 不要读钥匙串，不要用 `sudo`，不要关掉或绕过 macOS 的安全提示。遇到提示就停下，说明情况，让用户自己决定。
- 不要下单，不要改 Gateway 的 Read-Only API。
- 任何一步的结果和下面写的不一样，就停下来告诉用户，不要自己想办法绕过去。

## 1. 检查

```bash
sw_vers -productVersion; uname -m; df -h ~ | tail -1; ls ~/Library/Application\ Support/Hetian 2>/dev/null
```

要求：macOS 12 或更新，有 1 GB 以上空间。最后一条有内容，说明已经装过，再装就是升级，数据会保留；先告诉用户。

## 2. 安装

下载到一个新文件夹，先读一遍脚本，再运行：

```bash
d=$(mktemp -d) && curl -fsSL -o "$d/install.sh" https://github.com/Albertsun6/ibkrAI/releases/latest/download/install.sh && cat "$d/install.sh" && echo "$d"
```

```bash
bash <上一步显示的文件夹>/install.sh
```

脚本会下载程序包并核对校验值，对不上就停。它只写用户自己的文件夹，不要管理员密码。

**完成标准**：显示「安装好了」和一个地址，一般是 `http://127.0.0.1:8787/`，以它显示的为准。打开 `<地址>/healthz` 能看到 `"ok":true`。

## 3. 导入

用 `open <地址>` 在用户的浏览器里打开合天。第一屏就是导入。请用户：

1. 选旧电脑导出的 `.hetian` 文件（旧电脑上点「设置 → 导出」，文件在桌面）。
2. 自己输入导出时设的密码，点「导入」。

没有这个文件，就点「没有备份，全新开始」，跟着页面一步步填。

**完成标准**：大约一分钟后页面自动刷新，出现「登录 IB Gateway」；已经连上的话会直接进入合天。账本、设置和密钥都在文件里，不用再填。

## 4. IB Gateway

`ls ~/Applications /Applications 2>/dev/null | grep -i gateway` 看有没有装。没有就打开[盈透官网的下载页](https://www.interactivebrokers.com/en/trading/ibgateway-stable.php)，请用户自己下载、安装。

请用户自己登录，并在手机上确认。连不上时，核对 Gateway 里 Configure → Settings → API → Settings 的端口：实盘默认 4001，模拟盘默认 4002。

**完成标准**：合天自动进入持仓页，顶上显示「实盘」或「模拟盘」。告诉用户现在是哪一种。

## 5. 收尾

告诉用户：

- 合天的地址，以及以后开机会自动运行。
- 要下单，由用户自己在 Gateway 里取消 Read-Only API；只看不下单就一直勾着。
- 新电脑正常后，把旧电脑上的合天停掉或卸载，免得两台同时连一个账户。

后面的使用问题，可以问合天里的 AI 助手。
