-- 在 SQL Editor 整段执行。只读事务模拟两个已获准用户及匿名角色，不创建用户、记录或对象。
-- 新项目可立即运行。若两个不同用户尚未各有一份成功备份，会明确报告待验收。
begin transaction isolation level repeatable read read only;
do $$
declare
    ids uuid[];
begin
    if not exists (select 1 from storage.buckets where id = 'ibkr-private-backups' and public = false) then
        raise exception '缺少云备份私有桶，请先执行 bootstrap.sql';
    end if;
    select array_agg(owner_id order by owner_id) into ids from (
        select distinct m.owner_id
        from public.ibkr_backup_manifests m join auth.users u on u.id = m.owner_id
        left join ibkr_backup_private.beta_users b on b.user_id = u.id
        where m.retired_at is null and u.email_confirmed_at is not null and u.deleted_at is null
          and (u.banned_until is null or u.banned_until <= now())
          and coalesce(b.enabled, u.invited_at is not null)
          and exists (select 1 from storage.objects o where o.bucket_id = 'ibkr-private-backups'
              and o.name = m.owner_id::text || '/' || m.id::text || '/part-00000')
        order by m.owner_id limit 2
    ) samples;
    if coalesce(cardinality(ids), 0) < 2 then
        raise exception '待验收：需要两个已获准的不同用户各有至少一份成功备份，当前未执行双用户隔离检查';
    end if;
    perform set_config('ibkr.check_a', ids[1]::text, true);
    perform set_config('ibkr.check_b', ids[2]::text, true);
end $$;
set local role authenticated;
do $$
declare
    identity text;
begin
    foreach identity in array array[current_setting('ibkr.check_a'), current_setting('ibkr.check_b')] loop
        perform set_config('request.jwt.claim.sub', identity, true);
        perform set_config('request.jwt.claims', json_build_object('sub', identity, 'role', 'authenticated')::text, true);
        if not ibkr_backup_private.allowed()
            or not exists (select 1 from public.ibkr_backup_manifests where owner_id = auth.uid() and retired_at is null)
            or not exists (select 1 from storage.objects where bucket_id = 'ibkr-private-backups'
                and (storage.foldername(name))[1] = identity) then
            raise exception '隔离验收失败：获准用户无法读取自己的备份';
        end if;
        if exists (select 1 from public.ibkr_backup_manifests where owner_id <> auth.uid())
            or exists (select 1 from storage.objects where bucket_id = 'ibkr-private-backups'
                and (storage.foldername(name))[1] is distinct from identity) then
            raise exception '隔离验收失败：当前用户可读到其他用户的记录';
        end if;
    end loop;
end $$;
set local role anon;
do $$ begin
    if has_table_privilege(current_user, 'public.ibkr_backup_manifests', 'SELECT')
        or exists (select 1 from storage.objects where bucket_id = 'ibkr-private-backups') then
        raise exception '隔离验收失败：匿名角色拥有备份读取权限';
    end if;
end $$;
select '通过：两个用户均仅可读自己的备份，匿名角色无权访问。' as verification;
rollback;
