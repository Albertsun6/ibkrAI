-- 仅用于名为 test_ibkr_cloud 的空白、本地临时 PostgreSQL；
-- 自建 Auth/Storage 的最小表结构，在真实 PostgreSQL 权限引擎中验证 bootstrap.sql。
\set ON_ERROR_STOP on
do $$ begin
    if current_database() <> 'test_ibkr_cloud' or to_regnamespace('auth') is not null then
        raise exception '请使用空白本地测试库 test_ibkr_cloud';
    end if;
end $$;
create role anon;
create role authenticated;
create schema auth;
create schema storage;
grant usage on schema auth, storage to anon, authenticated;
create table auth.users (id uuid primary key, invited_at timestamptz, email_confirmed_at timestamptz,
                         deleted_at timestamptz, banned_until timestamptz);
create function auth.uid() returns uuid language sql stable as $$
    select nullif(current_setting('request.jwt.claim.sub', true), '')::uuid
$$;
create table storage.buckets (id text primary key, name text, public boolean, file_size_limit bigint, allowed_mime_types text[]);
create table storage.objects (bucket_id text, name text, primary key (bucket_id, name));
alter table storage.objects enable row level security;
grant select, insert, update, delete on storage.objects to anon, authenticated;
create policy unrelated_open_policy on storage.objects for all to public using (true) with check (true);
create function storage.foldername(text) returns text[] language sql immutable as $$
    select (string_to_array($1, '/'))[1:cardinality(string_to_array($1, '/')) - 1]
$$;
\ir bootstrap.sql
\ir bootstrap.sql
begin;
insert into auth.users(id, invited_at, email_confirmed_at) values
  ('00000000-0000-4000-8000-000000000001', now(), now()),
  ('00000000-0000-4000-8000-000000000002', null, now()),
  ('00000000-0000-4000-8000-000000000003', null, now());
-- A 仅有管理员邀请，B 仅有旧版名单，C 是自行注册且已验证的用户。
insert into ibkr_backup_private.beta_users(user_id) select id from auth.users where id::text like '%2';

-- A 用户成功十次，跨八个 UTC 日期；同名档案在另一台机器以及另一用户各有一份。
insert into public.ibkr_backup_manifests(id, owner_id, profile_id, device_id, size, chunk_count, sha256, created_at)
select gen_random_uuid(), '00000000-0000-4000-8000-000000000001', repeat('a',64),
    '10000000-0000-4000-8000-000000000001', 5, 1, repeat('b',64), '2026-11-24T00:00:00Z'::timestamptz + i * interval '1 day'
from generate_series(1,8) i;
insert into public.ibkr_backup_manifests(id, owner_id, profile_id, device_id, size, chunk_count, sha256, created_at)
select gen_random_uuid(), '00000000-0000-4000-8000-000000000001', repeat('a',64),
    '10000000-0000-4000-8000-000000000001', 5, 1, repeat('b',64), '2026-12-02T12:00:00Z'::timestamptz + i * interval '1 minute'
from generate_series(1,2) i;
insert into public.ibkr_backup_manifests(id, owner_id, profile_id, device_id, size, chunk_count, sha256)
values (gen_random_uuid(), '00000000-0000-4000-8000-000000000001', repeat('a',64), '10000000-0000-4000-8000-000000000002', 5, 1, repeat('c',64)),
       (gen_random_uuid(), '00000000-0000-4000-8000-000000000002', repeat('a',64), '10000000-0000-4000-8000-000000000001', 5, 1, repeat('c',64));
insert into public.ibkr_backup_manifests(id, owner_id, profile_id, device_id, size, chunk_count, sha256,
    created_at, mode, masked_account)
values (gen_random_uuid(), '00000000-0000-4000-8000-000000000001', repeat('a',64),
    '10000000-0000-4000-8000-000000000001', 5, 1, repeat('c',64), '2026-10-01T00:00:00Z', 'live', 'U***67');

set local role authenticated;
select set_config('request.jwt.claim.sub', '00000000-0000-4000-8000-000000000001', true);
insert into storage.objects values ('ibkr-private-backups', '00000000-0000-4000-8000-000000000001/a0000000-0000-4000-8000-000000000001/part-00000');
select public.ibkr_retire_backup_snapshots(repeat('a',64), '10000000-0000-4000-8000-000000000001');
do $$ begin
    if (select count(*) from public.ibkr_backup_manifests where retired_at is not null) <> 3
       or (select count(*) from public.ibkr_backup_manifests where retired_at is null) <> 9
       or not exists(select 1 from public.ibkr_backup_manifests where retired_at is null and mode = 'live' and masked_account = 'U***67')
       or not exists(select 1 from public.ibkr_backup_manifests where retired_at is null and created_at = '2026-12-02T12:02:00Z')
       or exists(select 1 from public.ibkr_backup_manifests where retired_at is null and created_at = '2026-11-25T00:00:00Z') then
        raise exception '七天保留或设备隔离失效';
    end if;
end $$;
select set_config('request.jwt.claim.sub', '00000000-0000-4000-8000-000000000002', true);
do $$ declare hits integer; begin
    if exists(select 1 from storage.objects) or (select count(*) from public.ibkr_backup_manifests) <> 1 then
        raise exception '跨用户读取';
    end if;
    begin
        insert into storage.objects values ('ibkr-private-backups', '00000000-0000-4000-8000-000000000001/a0000000-0000-4000-8000-000000000001/part-00001');
        raise exception '跨用户写入';
    exception when insufficient_privilege then null; end;
    delete from storage.objects;
    get diagnostics hits = row_count;
    if hits <> 0 then raise exception '跨用户删除'; end if;
    delete from public.ibkr_backup_manifests;
    get diagnostics hits = row_count;
    if hits <> 0 then raise exception '活动清单被删除'; end if;
    begin
        insert into public.ibkr_backup_manifests(id, owner_id, profile_id, device_id, size, chunk_count, sha256)
        values (gen_random_uuid(), '00000000-0000-4000-8000-000000000001', repeat('a',64), gen_random_uuid(), 5, 1, repeat('b',64));
        raise exception '冒用其他用户创建清单';
    exception when insufficient_privilege then null; end;
end $$;
insert into public.ibkr_backup_manifests (id, owner_id, profile_id, device_id, size, chunk_count, sha256)
values (gen_random_uuid(), auth.uid(), repeat('f',64), gen_random_uuid(), 7, 1, repeat('b',64));
select set_config('request.jwt.claim.sub', '00000000-0000-4000-8000-000000000003', true);
do $$ begin
    begin
        insert into storage.objects values ('ibkr-private-backups', '00000000-0000-4000-8000-000000000003/a0000000-0000-4000-8000-000000000001/part-00000');
        raise exception '非内测账号写入对象';
    exception when insufficient_privilege then null; end;
end $$;
set local role anon;
do $$ begin
    if exists(select 1 from storage.objects) then raise exception '匿名读取了私有密文'; end if;
end $$;
reset role;
insert into storage.objects
select 'ibkr-private-backups', owner_id::text || '/' || id::text || '/part-00000'
from public.ibkr_backup_manifests where retired_at is null;
commit;
\ir verify_hosted.sql
-- 拒绝名单优先于管理员邀请；取消邮箱验证、停用登录同样立即禁止备份。
begin;
insert into ibkr_backup_private.beta_users values ('00000000-0000-4000-8000-000000000001', false);
set local role authenticated;
select set_config('request.jwt.claim.sub', '00000000-0000-4000-8000-000000000001', true);
do $$ begin
    if ibkr_backup_private.allowed() or exists(select 1 from public.ibkr_backup_manifests) then
        raise exception '已撤销的内测用户仍能读取数据';
    end if;
end $$;
rollback;
