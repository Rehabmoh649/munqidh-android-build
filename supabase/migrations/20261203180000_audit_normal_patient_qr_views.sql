-- Audit successful views opened through the ordinary, one-time patient QR.
-- This shares the aggregate clinician activity monitor without exposing patient data.
alter table private.patient_emergency_access_log
  drop constraint patient_emergency_access_log_action_check;

alter table private.patient_emergency_access_log
  add constraint patient_emergency_access_log_action_check
  check (action in ('emergency_summary_viewed','patient_qr_summary_viewed'));

-- Ordinary patient_qr_tokens do not have the emergency token UUID.
alter table private.patient_emergency_access_log
  alter column token_id drop not null;

create or replace function public.resolve_patient_qr_token(p_token text)
returns jsonb
language plpgsql
security definer
set search_path = 'pg_catalog', 'public', 'extensions'
as $function$
declare
  v_patient_id uuid;
  v_session_id uuid;
  v_hash text;
  v_role text;
  v_patient jsonb;
  v_clinical jsonb;
begin
  if auth.uid() is null then
    raise exception 'Authentication required';
  end if;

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
  where token_hash = v_hash
    and revoked_at is null
    and expires_at > now()
  for update;

  if v_patient_id is null then
    raise exception 'Invalid, expired or already used patient QR';
  end if;

  update public.patient_qr_tokens set revoked_at = now()
  where token_hash = v_hash;

  if v_role = 'doctor' then
    insert into public.clinical_access_sessions(patient_id, clinician_id, expires_at)
    values (v_patient_id, auth.uid(), now() + interval '10 minutes')
    returning id into v_session_id;
  end if;

  if v_role = 'doctor' then
    select jsonb_build_object(
      'id', p.id, 'munqidh_id', p.munqidh_id, 'full_name', p.full_name,
      'national_id', p.national_id, 'date_of_birth', p.date_of_birth
    ) into v_patient
    from public.patients p where p.id = v_patient_id;
  else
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

  -- Log only after the normal QR has been validated and its authorized
  -- patient summary has been assembled successfully.
  insert into private.patient_emergency_access_log
    (patient_id, clinician_id, clinician_role, action)
  values
    (v_patient_id, auth.uid(), v_role, 'patient_qr_summary_viewed');

  return jsonb_build_object(
    'clinician_role', v_role,
    'access_session_id', v_session_id,
    'patient', coalesce(v_patient, '{}'::jsonb),
    'clinical', coalesce(v_clinical, '{}'::jsonb)
  );
end;
$function$;
