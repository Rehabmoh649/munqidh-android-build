-- Munqidh clinician role separation
-- Roles must be assigned explicitly by a trusted project administrator.

alter table public.clinician_approvals
  add column if not exists role text;

do $$
begin
  if exists (
    select 1
    from public.clinician_approvals
    where role is null or role not in ('doctor', 'paramedic')
  ) then
    raise exception 'Assign each clinician_approvals.role explicitly to doctor or paramedic before applying this migration';
  end if;

  if not exists (
    select 1
    from pg_constraint
    where conrelid = 'public.clinician_approvals'::regclass
      and conname = 'clinician_approvals_role_check'
  ) then
    alter table public.clinician_approvals
      add constraint clinician_approvals_role_check
      check (role in ('doctor', 'paramedic'));
  end if;
end
$$;

alter table public.clinician_approvals
  alter column role set not null;

comment on column public.clinician_approvals.role is
  'Explicit approved clinician role: doctor (can update) or paramedic (emergency view only).';

create or replace function public.get_my_clinician_role()
returns text
language plpgsql
stable
security definer
set search_path to 'pg_catalog', 'public'
as $function$
declare
  v_role text;
begin
  if auth.uid() is null then return null; end if;
  if coalesce(auth.jwt() ->> 'aal', 'aal1') <> 'aal2' then return null; end if;

  select ca.role into v_role
  from public.clinician_approvals ca
  where ca.user_id = auth.uid() and ca.active = true;

  return v_role;
end;
$function$;

revoke all on function public.get_my_clinician_role() from public, anon;
grant execute on function public.get_my_clinician_role() to authenticated;

create or replace function public.resolve_patient_qr_token(p_token text)
returns jsonb
language plpgsql
security definer
set search_path to 'pg_catalog', 'public', 'extensions'
as $function$
declare
  v_patient_id uuid;
  v_session_id uuid;
  v_hash text;
  v_role text;
  v_patient jsonb;
  v_clinical jsonb;
begin
  if auth.uid() is null then raise exception 'Authentication required'; end if;
  if coalesce(auth.jwt() ->> 'aal', 'aal1') <> 'aal2' then
    raise exception 'Multi-factor authentication is required';
  end if;

  v_role := public.get_my_clinician_role();
  if v_role is null then
    raise exception 'Clinician account is not approved for a doctor or paramedic role';
  end if;

  if p_token is null or length(p_token) < 40 or length(p_token) > 200 then
    raise exception 'Invalid or expired patient QR';
  end if;

  v_hash := encode(extensions.digest(convert_to(p_token, 'UTF8'), 'sha256'), 'hex');
  select patient_id into v_patient_id
  from public.patient_qr_tokens
  where token_hash = v_hash and revoked_at is null and expires_at > now()
  for update;

  if v_patient_id is null then
    raise exception 'Invalid, expired or already used patient QR';
  end if;

  update public.patient_qr_tokens set revoked_at = now() where token_hash = v_hash;

  if v_role = 'doctor' then
    insert into public.clinical_access_sessions(patient_id, clinician_id, expires_at)
    values (v_patient_id, auth.uid(), now() + interval '10 minutes')
    returning id into v_session_id;

    select jsonb_build_object(
      'id', p.id, 'munqidh_id', p.munqidh_id, 'full_name', p.full_name,
      'national_id', p.national_id, 'date_of_birth', p.date_of_birth
    ) into v_patient
    from public.patients p where p.id = v_patient_id;
  else
    -- Do not expose national ID or date of birth to paramedics.
    select jsonb_build_object(
      'id', p.id, 'munqidh_id', p.munqidh_id, 'full_name', p.full_name
    ) into v_patient
    from public.patients p where p.id = v_patient_id;
  end if;

  select jsonb_build_object(
    'blood_type', c.blood_type,
    'allergies', c.allergies,
    'chronic_conditions', c.chronic_conditions,
    'emergency_contact_name', c.emergency_contact_name,
    'emergency_contact_phone', c.emergency_contact_phone,
    'verified', c.verified,
    'updated_at', c.updated_at
  ) into v_clinical
  from public.clinical_records c where c.patient_id = v_patient_id;

  return jsonb_build_object(
    'clinician_role', v_role,
    'access_session_id', v_session_id,
    'patient', coalesce(v_patient, '{}'::jsonb),
    'clinical', coalesce(v_clinical, '{}'::jsonb)
  );
end;
$function$;

create or replace function public.update_clinical_record(
  p_access_session uuid,
  p_blood_type text,
  p_allergies text,
  p_chronic_conditions text,
  p_emergency_contact_name text,
  p_emergency_contact_phone text
)
returns jsonb
language plpgsql
security definer
set search_path to 'pg_catalog', 'public'
as $function$
declare
  v_patient_id uuid;
begin
  if auth.uid() is null then raise exception 'Authentication required'; end if;
  if coalesce(auth.jwt() ->> 'aal', 'aal1') <> 'aal2' then
    raise exception 'Multi-factor authentication is required';
  end if;

  if public.get_my_clinician_role() is distinct from 'doctor' then
    raise exception 'Only approved doctors can update clinical records';
  end if;

  if p_blood_type is null or p_blood_type not in ('A+','A-','B+','B-','AB+','AB-','O+','O-') then
    raise exception 'Invalid blood type';
  end if;

  if char_length(coalesce(p_allergies, '')) > 2000
     or char_length(coalesce(p_chronic_conditions, '')) > 4000
     or char_length(coalesce(p_emergency_contact_name, '')) > 200
     or char_length(coalesce(p_emergency_contact_phone, '')) > 40 then
    raise exception 'Clinical field exceeds the allowed length';
  end if;

  select patient_id into v_patient_id
  from public.clinical_access_sessions
  where id = p_access_session
    and clinician_id = auth.uid()
    and expires_at > now()
  for update;

  if v_patient_id is null then
    raise exception 'Clinical access has expired. Scan the patient QR again.';
  end if;

  update public.clinical_records
  set blood_type = p_blood_type,
      allergies = coalesce(p_allergies, ''),
      chronic_conditions = coalesce(p_chronic_conditions, ''),
      emergency_contact_name = coalesce(p_emergency_contact_name, ''),
      emergency_contact_phone = coalesce(p_emergency_contact_phone, ''),
      verified = true,
      updated_at = now(),
      updated_by = auth.uid()
  where patient_id = v_patient_id;

  insert into public.clinical_audit_log(patient_id, clinician_id, action)
  values (v_patient_id, auth.uid(), 'clinical_record_updated');

  update public.clinical_access_sessions
  set expires_at = now()
  where id = p_access_session;

  return jsonb_build_object('success', true, 'updated_at', now());
end;
$function$;
