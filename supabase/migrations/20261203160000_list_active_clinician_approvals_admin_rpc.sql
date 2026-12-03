create or replace function public.list_active_clinician_approvals()
returns table (
  user_id uuid,
  email text,
  role text,
  license_reference text,
  verified_at timestamptz,
  verified_by text
)
language plpgsql
stable
security definer
set search_path = pg_catalog, public, private, auth
as $$
begin
  if auth.uid() is null then
    raise exception 'Authentication required';
  end if;
  if coalesce(auth.jwt() ->> 'aal', 'aal1') <> 'aal2' then
    raise exception 'Authenticator verification is required';
  end if;
  if not exists (
    select 1 from private.munqidh_admins a where a.user_id = auth.uid()
  ) then
    raise exception 'Administrator access is required';
  end if;

  return query
  select ca.user_id, u.email::text, ca.role, ca.license_reference,
         ca.verified_at, ca.verified_by
  from public.clinician_approvals ca
  left join auth.users u on u.id = ca.user_id
  where ca.active = true
  order by ca.verified_at desc nulls last;
end;
$$;

revoke all on function public.list_active_clinician_approvals() from public;
grant execute on function public.list_active_clinician_approvals() to authenticated;