-- Reusable patient Emergency QR cards for unconscious/unresponsive patients.
-- The QR contains only a high-entropy bearer token. Patient details are returned
-- only by a server-side resolver after AAL2 and active doctor/paramedic approval.

create schema if not exists private;
revoke all on schema private from public, anon, authenticated;

create table if not exists private.patient_emergency_qr_tokens (
  token_id uuid primary key default gen_random_uuid(),
  patient_id uuid not null references public.patients(id) on delete cascade,
  token_hash text not null unique,
  created_by uuid not null references auth.users(id) on delete cascade,
  created_at timestamptz not null default pg_catalog.now(),
  revoked_at timestamptz,
  last_used_at timestamptz,
  use_count bigint not null default 0 check (use_count >= 0)
);

create index if not exists patient_emergency_qr_tokens_patient_idx
  on private.patient_emergency_qr_tokens(patient_id, revoked_at);

create table if not exists private.patient_emergency_access_log (
  id bigint generated always as identity primary key,
  patient_id uuid not null references public.patients(id) on delete cascade,
  clinician_id uuid not null references auth.users(id) on delete cascade,
  clinician_role text not null check (clinician_role in ('doctor','paramedic')),
  token_id uuid not null references private.patient_emergency_qr_tokens(token_id),
  action text not null default 'emergency_summary_viewed'
    check (action = 'emergency_summary_viewed'),
  accessed_at timestamptz not null default pg_catalog.now()
);

create index if not exists patient_emergency_access_log_patient_time_idx
  on private.patient_emergency_access_log(patient_id, accessed_at desc);
create index if not exists patient_emergency_access_log_clinician_time_idx
  on private.patient_emergency_access_log(clinician_id, accessed_at desc);

alter table private.patient_emergency_qr_tokens enable row level security;
alter table private.patient_emergency_access_log enable row level security;

revoke all on private.patient_emergency_qr_tokens from public, anon, authenticated;
revoke all on private.patient_emergency_access_log from public, anon, authenticated;

drop policy if exists patient_emergency_qr_tokens_deny_client_access
  on private.patient_emergency_qr_tokens;
create policy patient_emergency_qr_tokens_deny_client_access
  on private.patient_emergency_qr_tokens
  for all to anon, authenticated
  using (false) with check (false);

drop policy if exists patient_emergency_access_log_deny_client_access
  on private.patient_emergency_access_log;
create policy patient_emergency_access_log_deny_client_access
  on private.patient_emergency_access_log
  for all to anon, authenticated
  using (false) with check (false);

create or replace function public.create_my_emergency_qr_token(p_token text)
returns jsonb
language plpgsql
security definer
set search_path = ''
as $function$
declare
  v_patient_id uuid;
  v_token_id uuid;
begin
  if auth.uid() is null then
    raise exception 'Authentication required';
  end if;
  if coalesce(auth.jwt() ->> 'aal', 'aal1') <> 'aal2' then
    raise exception 'Multi-factor authentication is required';
  end if;
  if p_token is null
     or pg_catalog.length(p_token) < 40
     or pg_catalog.length(p_token) > 200
     or p_token !~ '^[A-Za-z0-9_-]+$' then
    raise exception 'Invalid emergency QR token';
  end if;

  select p.id into v_patient_id
  from public.patients p
  where p.owner_id = auth.uid()
  for update;

  if v_patient_id is null then
    raise exception 'Create your patient profile first';
  end if;

  -- Keep one active printed card per patient. Reissuing revokes older copies.
  update private.patient_emergency_qr_tokens
  set revoked_at = pg_catalog.now()
  where patient_id = v_patient_id and revoked_at is null;

  insert into private.patient_emergency_qr_tokens
    (patient_id, token_hash, created_by)
  values (
    v_patient_id,
    pg_catalog.encode(
      extensions.digest(pg_catalog.convert_to(p_token, 'UTF8'), 'sha256'),
      'hex'
    ),
    auth.uid()
  )
  returning token_id into v_token_id;

  return pg_catalog.jsonb_build_object(
    'token_id', v_token_id,
    'created_at', pg_catalog.now(),
    'revokes_previous_cards', true
  );
end;
$function$;

create or replace function public.revoke_my_emergency_qr_token()
returns jsonb
language plpgsql
security definer
set search_path = ''
as $function$
declare
  v_patient_id uuid;
  v_revoked_count integer;
begin
  if auth.uid() is null then
    raise exception 'Authentication required';
  end if;
  if coalesce(auth.jwt() ->> 'aal', 'aal1') <> 'aal2' then
    raise exception 'Multi-factor authentication is required';
  end if;

  select p.id into v_patient_id
  from public.patients p
  where p.owner_id = auth.uid()
  for update;

  if v_patient_id is null then
    raise exception 'Patient profile not found';
  end if;

  update private.patient_emergency_qr_tokens
  set revoked_at = pg_catalog.now()
  where patient_id = v_patient_id and revoked_at is null;

  get diagnostics v_revoked_count = row_count;
  return pg_catalog.jsonb_build_object('revoked_count', v_revoked_count);
end;
$function$;

create or replace function public.resolve_emergency_qr_token(p_token text)
returns jsonb
language plpgsql
security definer
set search_path = ''
as $function$
declare
  v_role text;
  v_token_hash text;
  v_token_id uuid;
  v_patient_id uuid;
  v_patient jsonb;
  v_clinical jsonb;
begin
  if auth.uid() is null then
    raise exception 'Authentication required';
  end if;
  if coalesce(auth.jwt() ->> 'aal', 'aal1') <> 'aal2' then
    raise exception 'Multi-factor authentication is required';
  end if;

  select ca.role into v_role
  from public.clinician_approvals ca
  where ca.user_id = auth.uid()
    and ca.active = true
    and ca.role in ('doctor','paramedic');

  if v_role is null then
    raise exception 'Clinician account is not approved for emergency access';
  end if;

  if p_token is null
     or pg_catalog.length(p_token) < 40
     or pg_catalog.length(p_token) > 200
     or p_token !~ '^[A-Za-z0-9_-]+$' then
    raise exception 'Invalid emergency QR';
  end if;

  v_token_hash := pg_catalog.encode(
    extensions.digest(pg_catalog.convert_to(p_token, 'UTF8'), 'sha256'),
    'hex'
  );

  select t.token_id, t.patient_id
    into v_token_id, v_patient_id
  from private.patient_emergency_qr_tokens t
  where t.token_hash = v_token_hash
    and t.revoked_at is null
  for update;

  if v_token_id is null or v_patient_id is null then
    raise exception 'Emergency QR is invalid or has been revoked';
  end if;

  update private.patient_emergency_qr_tokens
  set last_used_at = pg_catalog.now(),
      use_count = use_count + 1
  where token_id = v_token_id;

  -- Emergency view excludes national ID, date of birth, account email,
  -- and the patient's full clinical history.
  select pg_catalog.jsonb_build_object(
    'id', p.id,
    'munqidh_id', p.munqidh_id,
    'full_name', p.full_name
  ) into v_patient
  from public.patients p
  where p.id = v_patient_id;

  select pg_catalog.jsonb_build_object(
    'blood_type', c.blood_type,
    'allergies', c.allergies,
    'chronic_conditions', c.chronic_conditions,
    'emergency_contact_name', c.emergency_contact_name,
    'emergency_contact_phone', c.emergency_contact_phone,
    'verified', c.verified,
    'updated_at', c.updated_at
  ) into v_clinical
  from public.clinical_records c
  where c.patient_id = v_patient_id;

  insert into private.patient_emergency_access_log
    (patient_id, clinician_id, clinician_role, token_id)
  values (v_patient_id, auth.uid(), v_role, v_token_id);

  return pg_catalog.jsonb_build_object(
    'access_type', 'emergency_read_only',
    'clinician_role', v_role,
    'patient', coalesce(v_patient, '{}'::jsonb),
    'clinical', coalesce(v_clinical, '{}'::jsonb),
    'read_only', true
  );
end;
$function$;

revoke all on function public.create_my_emergency_qr_token(text) from public, anon;
revoke all on function public.revoke_my_emergency_qr_token() from public, anon;
revoke all on function public.resolve_emergency_qr_token(text) from public, anon;

grant execute on function public.create_my_emergency_qr_token(text) to authenticated;
grant execute on function public.revoke_my_emergency_qr_token() to authenticated;
grant execute on function public.resolve_emergency_qr_token(text) to authenticated;
