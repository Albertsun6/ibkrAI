-- 以项目管理角色在 Supabase SQL Editor 执行。客户端使用可公开密钥和用户会话。
begin;

create schema if not exists ibkr_backup_private;
revoke all on schema ibkr_backup_private from public;
grant usage on schema ibkr_backup_private to authenticated;

create table if not exists ibkr_backup_private.beta_users (
    user_id uuid primary key references auth.users(id) on delete cascade
);
alter table ibkr_backup_private.beta_users add column if not exists enabled boolean not null default true;
revoke all on ibkr_backup_private.beta_users from public, anon, authenticated;
alter table ibkr_backup_private.beta_users enable row level security;

create or replace function ibkr_backup_private.allowed()
returns boolean language sql stable security definer set search_path = '' as $$
    -- enabled 是旧名单/运营撤销的显式覆盖。invited_at 仅由 Auth 管理服务写入。
    select exists (
        select 1 from auth.users u
        left join ibkr_backup_private.beta_users b on b.user_id = u.id
        where u.id = (select auth.uid()) and u.email_confirmed_at is not null
          and u.deleted_at is null and (u.banned_until is null or u.banned_until <= now())
          and coalesce(b.enabled, u.invited_at is not null)
    )
$$;
revoke all on function ibkr_backup_private.allowed() from public;
grant execute on function ibkr_backup_private.allowed() to authenticated;

insert into storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
values ('ibkr-private-backups', 'ibkr-private-backups', false, 8388608, array['application/octet-stream'])
on conflict (id) do update set public = false, file_size_limit = excluded.file_size_limit,
    allowed_mime_types = excluded.allowed_mime_types;

-- 同一项目可能存在其他桶的宽松策略。限制性策略让它们无法额外放行本桶。
drop policy if exists ibkr_bucket_anon_guard on storage.objects;
create policy ibkr_bucket_anon_guard on storage.objects as restrictive for all to anon
using (bucket_id <> 'ibkr-private-backups') with check (bucket_id <> 'ibkr-private-backups');
drop policy if exists ibkr_bucket_user_guard on storage.objects;
create policy ibkr_bucket_user_guard on storage.objects as restrictive for all to authenticated using (
    bucket_id <> 'ibkr-private-backups' or ((select ibkr_backup_private.allowed())
        and (storage.foldername(name))[1] = (select auth.uid())::text)
) with check (
    bucket_id <> 'ibkr-private-backups' or ((select ibkr_backup_private.allowed())
        and (storage.foldername(name))[1] = (select auth.uid())::text
        and name ~ '^[0-9a-f-]{36}/[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}/part-[0-9]{5}$')
);
drop policy if exists ibkr_bucket_immutable on storage.objects;
create policy ibkr_bucket_immutable on storage.objects as restrictive for update to authenticated
using (bucket_id <> 'ibkr-private-backups') with check (bucket_id <> 'ibkr-private-backups');

-- 所有路径都以服务端认证用户的 UUID 开头；只接受客户端生成的快照 UUID 和分块序号。
drop policy if exists ibkr_chunks_read on storage.objects;
create policy ibkr_chunks_read on storage.objects for select to authenticated using (
    bucket_id = 'ibkr-private-backups' and (select ibkr_backup_private.allowed())
    and (storage.foldername(name))[1] = (select auth.uid())::text
);
drop policy if exists ibkr_chunks_insert on storage.objects;
create policy ibkr_chunks_insert on storage.objects for insert to authenticated with check (
    bucket_id = 'ibkr-private-backups' and (select ibkr_backup_private.allowed())
    and (storage.foldername(name))[1] = (select auth.uid())::text
);
drop policy if exists ibkr_chunks_delete on storage.objects;
create policy ibkr_chunks_delete on storage.objects for delete to authenticated using (
    bucket_id = 'ibkr-private-backups' and (select ibkr_backup_private.allowed())
    and (storage.foldername(name))[1] = (select auth.uid())::text
);

create table if not exists public.ibkr_backup_manifests (
    id uuid primary key,
    owner_id uuid not null default auth.uid() references auth.users(id) on delete cascade,
    profile_id text not null check (profile_id ~ '^[0-9a-f]{64}$'),
    device_id uuid not null,
    created_at timestamptz not null default now(),
    retired_at timestamptz,
    size bigint not null check (size > 0),
    chunk_count integer not null check (chunk_count between 1 and 4096 and chunk_count = (size - 1) / 8388608 + 1),
    sha256 text not null check (sha256 ~ '^[0-9a-f]{64}$')
);
create index if not exists ibkr_backup_stream_idx
on public.ibkr_backup_manifests (owner_id, profile_id, device_id, created_at desc);
-- 第一版仅允许模拟盘，因此旧记录可无损标为 paper。
alter table public.ibkr_backup_manifests
    add column if not exists mode text not null default 'paper' check (mode in ('paper','live')),
    add column if not exists masked_account text not null default ''
        check (masked_account = '' or masked_account ~ '^[A-Z]{1,2}[*]{3}[A-Z0-9]{2}$');
alter table public.ibkr_backup_manifests enable row level security;
revoke all on public.ibkr_backup_manifests from public, anon, authenticated;
grant select, delete on public.ibkr_backup_manifests to authenticated;
grant insert (id, owner_id, profile_id, device_id, size, chunk_count, sha256, mode, masked_account)
on public.ibkr_backup_manifests to authenticated;

drop policy if exists ibkr_manifests_read on public.ibkr_backup_manifests;
create policy ibkr_manifests_read on public.ibkr_backup_manifests for select to authenticated using (
    owner_id = (select auth.uid()) and (select ibkr_backup_private.allowed())
);
drop policy if exists ibkr_manifests_insert on public.ibkr_backup_manifests;
create policy ibkr_manifests_insert on public.ibkr_backup_manifests for insert to authenticated with check (
    owner_id = (select auth.uid()) and retired_at is null and (select ibkr_backup_private.allowed())
);
drop policy if exists ibkr_manifests_delete on public.ibkr_backup_manifests;
create policy ibkr_manifests_delete on public.ibkr_backup_manifests for delete to authenticated using (
    owner_id = (select auth.uid()) and retired_at is not null and (select ibkr_backup_private.allowed())
);

-- 每个账户、档案和设备独立保留最近七个成功 UTC 日期，每天保留最新一份。
-- 先标记再删分块；网络中断时，下次备份可继续清理。
create or replace function public.ibkr_retire_backup_snapshots(p_profile_id text, p_device_id uuid)
returns void language plpgsql security definer set search_path = '' as $$
declare
    owner uuid := auth.uid();
begin
    if owner is null or not ibkr_backup_private.allowed() then
        raise insufficient_privilege;
    end if;
    perform pg_catalog.pg_advisory_xact_lock(pg_catalog.hashtextextended(owner::text || p_profile_id || p_device_id::text, 0));
    with ranked as (
        select id,
            dense_rank() over (partition by mode order by (created_at at time zone 'UTC')::date desc) as day_rank,
            row_number() over (partition by mode, (created_at at time zone 'UTC')::date order by created_at desc, id desc) as within_day
        from public.ibkr_backup_manifests
        where owner_id = owner and profile_id = p_profile_id and device_id = p_device_id and retired_at is null
    )
    update public.ibkr_backup_manifests m set retired_at = now()
    from ranked r where m.id = r.id and (r.day_rank > 7 or r.within_day > 1);
end;
$$;
revoke all on function public.ibkr_retire_backup_snapshots(text, uuid) from public, anon;
grant execute on function public.ibkr_retire_backup_snapshots(text, uuid) to authenticated;
commit;
