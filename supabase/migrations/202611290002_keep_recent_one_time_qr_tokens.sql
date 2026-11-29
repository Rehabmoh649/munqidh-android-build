-- Keep the newest three one-time patient QR tokens active for their 5-minute lifetime.
-- This avoids invalidating a QR that is still on screen when the patient view is refreshed.
-- Each token remains hashed at rest, individually single-use, and short-lived.

create or replace function public.create_my_qr_token(p_token text)
returns timestamptz
language plpgsql
security definer
set search_path to 'pg_catalog', 'public', 'extensions'
as $function$
declare
  v_patient_id uuid;
  v_expires timestamptz := now() + interval '5 minutes';
  v_hash text;
begin
  if auth.uid() is null then raise exception 'Authentication required'; end if;
  if coalesce(auth.jwt() ->> 'aal', 'aal1') <> 'aal2' then
    raise exception 'Multi-factor authentication is required';
  end if;
  if p_token is null or length(p_token) < 40 or length(p_token) > 200 then
    raise exception 'Invalid QR token';
  end if;

  select id into v_patient_id
  from public.patients
  where owner_id = auth.uid()
  for update;

  if v_patient_id is null then raise exception 'Create your patient profile first'; end if;

  delete from public.patient_qr_tokens
  where expires_at < now() - interval '1 day'
     or revoked_at < now() - interval '1 day';
  delete from public.clinical_access_sessions
  where expires_at < now() - interval '1 day';

  v_hash := encode(extensions.digest(convert_to(p_token, 'UTF8'), 'sha256'), 'hex');
  insert into public.patient_qr_tokens(token_hash, patient_id, expires_at)
  values (v_hash, v_patient_id, v_expires);

  -- Keep at most three most recently issued, still-valid unused QR tokens.
  with ranked_tokens as (
    select token_hash,
           row_number() over (order by created_at desc, token_hash desc) as token_rank
    from public.patient_qr_tokens
    where patient_id = v_patient_id
      and revoked_at is null
      and expires_at > now()
  )
  update public.patient_qr_tokens t
  set revoked_at = now()
  from ranked_tokens r
  where t.token_hash = r.token_hash
    and r.token_rank > 3;

  return v_expires;
end;
$function$;
