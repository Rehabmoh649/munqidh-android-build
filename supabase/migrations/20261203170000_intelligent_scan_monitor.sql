create or replace function public.get_admin_scan_monitor_rows()
returns table (clinician_id uuid, clinician_role text, scans_24h bigint, scans_10m bigint, distinct_patients_24h bigint, last_scan_at timestamptz, active_tokens_24h bigint)
language plpgsql stable security definer
set search_path = pg_catalog, public, private, auth
as $$
begin
 if auth.uid() is null then raise exception 'Authentication required'; end if;
 if coalesce(auth.jwt()->>'aal','aal1') <> 'aal2' then raise exception 'Authenticator verification is required'; end if;
 if not exists(select 1 from private.munqidh_admins a where a.user_id=auth.uid()) then raise exception 'Administrator access is required'; end if;
 return query select l.clinician_id,l.clinician_role,count(*)::bigint,
 count(*) filter(where l.accessed_at >= now()-interval '10 minutes')::bigint,
 count(distinct l.patient_id)::bigint,max(l.accessed_at),count(distinct l.token_id)::bigint
 from private.patient_emergency_access_log l where l.accessed_at >= now()-interval '24 hours'
 group by l.clinician_id,l.clinician_role order by max(l.accessed_at) desc;
end; $$;
revoke all on function public.get_admin_scan_monitor_rows() from public, anon;
grant execute on function public.get_admin_scan_monitor_rows() to authenticated;