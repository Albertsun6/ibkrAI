# 为 Mac 内测启用云备份

每个专用 Supabase 项目管理一批内测用户。桌面应用在本机加密完整快照，云端保存密文分块、随机设备标识、档案摘要和恢复列表。列表包含账户模式和掩码，例如 `paper / DU***67` 或 `live / U***67`。换机恢复需要原登录邮箱和用户自行保管的恢复码。日常交易与账本使用本地 SQLite。

## 谁负责哪些设置

| 角色 | 填写位置 | 需要准备 |
| --- | --- | --- |
| 云项目运营者 | Supabase 控制台 | 专用项目、数据库初始化脚本、发件邮箱、SMTP 用户名和应用专用密码、内测收件人邮箱 |
| 安装包提供者 | 构建时的公开配置，或本机高级设置 | 项目 HTTPS 地址、以 `sb_publishable_` 开头的公开密钥 |
| 使用者 | 合天的云备份设置 | 自己受邀的收件邮箱、邮件中的验证码、自己保存的账本恢复码 |

公共配置负责让客户端找到项目。本项目内测已经验证 Gmail 收到邀请和后续登录验证码，正式包可用两种验证码登录。部署到你自己的 Supabase 后，再用自己的受邀邮箱执行本文的投递、隔离和恢复验收。本地读账、连接券商和导出加密文件均可单独使用。

## 一次性配置

1. 在本应用自己的托管 Supabase 项目的 SQL Editor 执行本目录的 `bootstrap.sql`。它用单个事务部署或升级私有 bucket、行级权限、备份清单和旧版本保留策略，可重复执行。确认 Data API 已启用，`public` 在暴露列表中，`ibkr_backup_private` 保持私有。源码版内测升级时先执行 SQL 再更新安装包，旧内测名单继续生效，旧快照标记为模拟盘并显示档案摘要。邀请资格属于 Supabase 项目，和其他应用共用同一 Auth 用户池会把它们已邀请并验证的用户也纳入本应用的内测范围。
2. 在 Authentication 启用 Email provider 与邮箱验证，关闭公开注册。客户端请求验证码使用 `create_user=false`。备份权限还会检查服务器保存的管理员邀请记录和邮箱验证状态，普通注册用户不会因此自动开通备份。
3. 先在 Authentication 的邮件设置中配置可用发件服务，使用 Gmail 时按下节填写。接着在邮件模板 **Invite user**、**Magic Link** 和 **Confirm signup** 正文加入 `{{ .Token }}`。首封邀请邮件可写“在合天的云备份设置输入此邮箱与验证码，然后点登录云备份”。后续登录使用 Magic Link 模板中的验证码。核对发件域名和速率限制。Supabase 默认发件服务限制收件范围，邮件额度和费用取决于发件供应商。[管理邀请接口](https://supabase.com/docs/reference/javascript/auth-admin-inviteuserbyemail) [邮箱验证码说明](https://supabase.com/docs/guides/auth/auth-email-passwordless) [SMTP 配置](https://supabase.com/docs/guides/auth/auth-smtp)
4. 从项目面板复制 HTTPS 项目地址和以 `sb_publishable_` 开头的公开密钥。在仓库根目录执行下面两行，将示例复制到仅本机保存的目录，编辑新文件的 `url` 和 `publishable_key`。然后执行 `bash restart/engine/scripts/build-mac.sh --with-cloud`。已有公开包也可在「本机设置 → 备份与换机恢复 → 云服务连接」输入这两项。默认公开构建不会携带运营项目。管理员密钥、SMTP 密码和数据库密码仅留在运营端。[Mac 打包说明](../macos/README.md) · [Supabase 密钥类型](https://supabase.com/docs/guides/api/api-keys)

   ```bash
   mkdir -p -m 700 restart/engine/.local
   cp -n restart/engine/config/desktop-cloud.example.json restart/engine/.local/desktop-cloud.json
   ```

## 用 Gmail 给受邀用户投递验证码

1. 运营方选用自己控制的专用发件邮箱，在该 Google 账户开启两步验证，到“应用专用密码”生成一个供 Supabase 发件的 16 位密码。Google Workspace 管理策略、高级保护等可能限制这个选项。账户不支持时，改用组织批准的 SMTP 服务。Google 账户改密后需要重新生成应用专用密码并更新 Supabase。[Google 应用专用密码说明](https://support.google.com/mail/answer/185833)
2. 在 **Supabase Dashboard → Authentication → Emails → SMTP Settings** 打开自定义 SMTP，按下表填入并保存。Gmail 发送端与使用者收件端可以属于不同邮件服务商。[Supabase 自定义 SMTP](https://supabase.com/docs/guides/auth/auth-smtp) · [Google 官方 SMTP 参数](https://support.google.com/mail/answer/7104828)

   | Supabase 字段 | 运营者填写 |
   | --- | --- |
   | Sender email | 专用发件邮箱的完整地址，建议与登录 SMTP 使用的邮箱相同 |
   | Sender name | 使用者在来信中看到的名字，例如“合天备份” |
   | Host | `smtp.gmail.com` |
   | Port | `587`，使用 TLS/STARTTLS |
   | Username | 上述完整发件邮箱地址 |
   | Password | 上一步由 Google 生成的应用专用密码 |
3. 检查邀请邮件和后续登录邮件的正文均包含 `{{ .Token }}`。分别发送一次邀请、一次重新登录验证码，确认邮件内容显示数字验证码。Supabase 默认邮件服务限制收件人范围，测试投递要使用已获邀请、且不属于云项目团队的收件邮箱。[Supabase 邮件模板](https://supabase.com/docs/guides/auth/auth-email-templates)
4. 出现 SMTP 身份验证失败时，核对完整发件地址、两步验证与应用专用密码。发送被限流时查看 Supabase Auth 日志和项目的邮件速率限制。发送端记录成功而客户未收到时，核对地址及垃圾邮件目录。SMTP 密码仅填写在服务端对应字段。[Supabase Auth 速率限制](https://supabase.com/docs/guides/auth/rate-limits)


## 开通一位客户

1. 在 **Authentication → Users → Add user → Send invitation** 输入已获授权的内测邮箱并发出邀请。这一步完成运营开通。
2. 客户打开桌面设置，填写该邮箱与邀请邮件中的验证码，直接点 **登录云备份**。之后换机或会话失效，可在桌面用 **发送验证码** 获取新的登录码。
3. 若需撤销访问，可用以下管理语句把邮箱设为停用。该操作保留数据，并使现有会话的备份读取、上传和清理权限立即失效。若要重新允许该用户，将 `false` 改为 `true` 再执行。仅在已确认用户身份后修改。

   ```sql
   insert into ibkr_backup_private.beta_users(user_id, enabled)
   select id, false from auth.users where lower(email) = lower('替换为已核对的邮箱')
   on conflict (user_id) do update set enabled = excluded.enabled;
   ```

## 备份与恢复验收

先在两台测试 Mac 或两个空白用户资料目录使用同一内测邮箱。第一处绑定模拟 TWS、保存并核对恢复码，手动备份一份含测试账本和偏好的数据。第二处登录同一邮箱、选择备份，用原恢复码恢复。核对数据日期、已提交的业务记录、偏好和暂停状态。另一个内测邮箱应看不到第一份快照。使用错误恢复码、篡改下载内容及模拟网络中断时，原目录应当可用。

在两个不同内测邮箱各自成功上传一份后，在 SQL Editor 整段执行本目录的 `verify_hosted.sql`，即可在同一只读事务核验两个身份分别只能看自己的清单和密文，以及匿名用户不可见。验收脚本自动选择符合条件的两位用户，无需复制邮箱或 UUID，整个检查不修改用户、快照或权限。若用户或数据仍不足，脚本明确报告“待验收”。

每块最多 8 MiB，客户端上传后立即下载该块核对字节，再写入成功清单。恢复时还会验证整份密文的 SHA-256 和本机的加密认证标签。每天有多次成功时留最新一份，按账户、档案、设备及实盘/模拟盘模式分别保留最近七个有成功备份的 UTC 日期。清理失败会保留已成功的备份，在下一次成功备份后重试。旧设备的备份单独保留，网站配额要按设备数估算。完整上传和读回校验都产生流量，先用实测密文大小估算对象存储和下载配额。[Storage 权限](https://supabase.com/docs/guides/storage/security/access-control) [用量与计费](https://supabase.com/docs/guides/platform/billing-on-supabase)

如果上传进程在写入成功清单前被强制终止，可能留下孤立密文分块。运营可用以下只读查询定位候选项。对照进行中的作业再经 Storage API 删除；直接删除 `storage.objects` 记录会留下实际对象。普通权限用户无法通过清单看到未提交的快照。[Storage 元数据和实际对象](https://supabase.com/docs/guides/storage/schema/design)

```sql
select o.name, o.created_at
from storage.objects o
where o.bucket_id = 'ibkr-private-backups'
  and o.created_at < now() - interval '48 hours'
  and not exists (
    select 1 from public.ibkr_backup_manifests m
    where m.owner_id::text = split_part(o.name, '/', 1)
      and m.id::text = split_part(o.name, '/', 2)
  );
```

## 开发验证

- 在引擎环境执行 `python -m pytest -q tests/test_desktop_cloud.py`。测试使用内存中的 HTTP 服务模拟响应，覆盖客户端协议、跨安装加密恢复、错误码、分块损坏、网络中断及清理重试。
- 在一次性本地 PostgreSQL 集群中新建空库 `test_ibkr_cloud`，执行 `psql -X -d test_ibkr_cloud -f test_rls.sql`。该脚本只适用于空白测试库，会创建模拟 Auth/Storage 表和数据库角色，用 PostgreSQL 实际执行初始化脚本和隔离策略。上线前还应对专用 Supabase 测试项目完成上述邮箱与跨用户验收。
