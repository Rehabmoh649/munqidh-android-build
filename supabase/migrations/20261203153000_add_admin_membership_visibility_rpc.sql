create or replace function public.is_munqidh_admin_member()
returns boolean
language sql
stable
security definer
set search_path = pg_catalog, public, private
as $$
  select auth.uid() is not null
     and exists (
       select 1 from private.munqidh_admins a
       where a.user_id = auth.uid()
     );
$$;

revoke all on function public.is_munqidh_admin_member() from public;
grant execute on function public.is_munqidh_admin_member() to authenticated;
