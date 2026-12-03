-- Clinician account application and administrator review workflow.
-- Uploaded identity / credential documents are kept in a private Storage bucket.
-- Administrator membership is explicitly assigned in private.munqidh_admins.

create schema if not exists private;
revoke all on schema private from public, anon, authenticated;

create table if not exists private.munqidh_admins (
  user_id uuid primary key references auth.users(id) on delete cascade,
  added_by uuid references auth.users(id) on delete set null,
  created_at timestamptz not null default now()
);
alter table private.munqidh_admins enable row level security;
revoke all on private.munqidh_admins from public, anon, authenticated;

create or replace function public.is_munqidh_admin()
returns boolean
language sql
stable
security definer
set search_path = ''
as $function$
  select auth.uid() is not null
     and coalesce(auth.jwt() ->> 'aal', 'aal1') = 'aal2'
     and exists (
       select 1
       from private.munqidh_admins a
       where a.user_id = auth.uid()
     );
$function$;
revoke all on function public.is_munqidh_admin() from public, anon;
grant execute on function public.is_munqidh_admin() to authenticated;

create table if not exists public.clinician_account_requests (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references auth.users(id) on delete cascade,
  requested_role text not null check (requested_role in ('doctor','paramedic')),
  full_name text not null check (char_length(trim(full_name)) between 2 and 160),
  professional_title text not null default '' check (char_length(professional_title) <= 160),
  license_number text not null default '' check (char_length(license_number) <= 120),
  organization text not null default '' check (char_length(organization) <= 200),
  specialty text not null default '' check (char_length(specialty) <= 160),
  contact_phone text not null default '' check (char_length(contact_phone) <= 40),
  notes text not null default '' check (char_length(notes) <= 2000),
  status text not null default 'draft'
    check (status in ('draft','pending','approved','rejected')),
  submitted_at timestamptz,
  reviewed_by uuid references auth.users(id) on delete set null,
  reviewed_at timestamptz,
  decision_note text not null default '' check (char_length(decision_note) <= 2000),
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  constraint clinician_request_review_state_check check (
    (status in ('draft','pending') and reviewed_by is null and reviewed_at is null)
    or (status in ('approved','rejected') and reviewed_by is not null and reviewed_at is not null)
  )
);

create unique index if not exists clinician_account_requests_one_open_per_user
  on public.clinician_account_requests(user_id)
  where status in ('draft','pending');

create index if not exists clinician_account_requests_status_submitted_idx
  on public.clinician_account_requests(status, submitted_at asc);

create table if not exists public.clinician_request_documents (
  id uuid primary key default gen_random_uuid(),
  request_id uuid not null references public.clinician_account_requests(id) on delete cascade,
  uploader_id uuid not null references auth.users(id) on delete cascade,
  document_type text not null check (
    document_type in ('identity','professional_license','qualification_certificate','other')
  ),
  storage_path text not null unique,
  original_name text not null check (char_length(original_name) between 1 and 255),
  mime_type text not null check (mime_type in ('application/pdf','image/jpeg','image/png')),
  size_bytes bigint not null check (size_bytes > 0 and size_bytes <= 10485760),
  uploaded_at timestamptz not null default now()
);

create index if not exists clinician_request_documents_request_idx
  on public.clinician_request_documents(request_id, uploaded_at);

alter table public.clinician_account_requests enable row level security;
alter table public.clinician_request_documents enable row level security;

revoke all on public.clinician_account_requests from anon, public;
revoke all on public.clinician_request_documents from anon, public;
grant select, insert, update, delete on public.clinician_account_requests to authenticated;
grant select, insert, delete on public.clinician_request_documents to authenticated;

drop policy if exists clinician_requests_read_own_or_admin on public.clinician_account_requests;
create policy clinician_requests_read_own_or_admin
  on public.clinician_account_requests
  for select to authenticated
  using (user_id = (select auth.uid()) or public.is_munqidh_admin());

drop policy if exists clinician_requests_insert_own_draft on public.clinician_account_requests;
create policy clinician_requests_insert_own_draft
  on public.clinician_account_requests
  for insert to authenticated
  with check (
    user_id = (select auth.uid())
    and status = 'draft'
    and submitted_at is null
    and reviewed_by is null
    and reviewed_at is null
  );

drop policy if exists clinician_requests_update_own_draft on public.clinician_account_requests;
create policy clinician_requests_update_own_draft
  on public.clinician_account_requests
  for update to authenticated
  using (user_id = (select auth.uid()) and status = 'draft')
  with check (
    user_id = (select auth.uid())
    and status = 'draft'
    and submitted_at is null
    and reviewed_by is null
    and reviewed_at is null
  );

drop policy if exists clinician_requests_delete_own_draft on public.clinician_account_requests;
create policy clinician_requests_delete_own_draft
  on public.clinician_account_requests
  for delete to authenticated
  using (user_id = (select auth.uid()) and status = 'draft');

drop policy if exists clinician_request_documents_read_own_or_admin on public.clinician_request_documents;
create policy clinician_request_documents_read_own_or_admin
  on public.clinician_request_documents
  for select to authenticated
  using (
    public.is_munqidh_admin()
    or (
      uploader_id = (select auth.uid())
      and exists (
        select 1 from public.clinician_account_requests r
        where r.id = clinician_request_documents.request_id
          and r.user_id = (select auth.uid())
      )
    )
  );

drop policy if exists clinician_request_documents_insert_own_draft on public.clinician_request_documents;
create policy clinician_request_documents_insert_own_draft
  on public.clinician_request_documents
  for insert to authenticated
  with check (
    uploader_id = (select auth.uid())
    and exists (
      select 1 from public.clinician_account_requests r
      where r.id = clinician_request_documents.request_id
        and r.user_id = (select auth.uid())
        and r.status = 'draft'
    )
    and storage_path like ((select auth.uid())::text || '/' || request_id::text || '/%')
  );

drop policy if exists clinician_request_documents_delete_own_draft on public.clinician_request_documents;
create policy clinician_request_documents_delete_own_draft
  on public.clinician_request_documents
  for delete to authenticated
  using (
    uploader_id = (select auth.uid())
    and exists (
      select 1 from public.clinician_account_requests r
      where r.id = clinician_request_documents.request_id
        and r.user_id = (select auth.uid())
        and r.status = 'draft'
    )
  );

insert into storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
values (
  'clinician-applications',
  'clinician-applications',
  false,
  10485760,
  array['application/pdf','image/jpeg','image/png']::text[]
)
on conflict (id) do update
set public = false,
    file_size_limit = excluded.file_size_limit,
    allowed_mime_types = excluded.allowed_mime_types;

drop policy if exists clinician_application_upload_own_draft on storage.objects;
create policy clinician_application_upload_own_draft
  on storage.objects
  for insert to authenticated
  with check (
    bucket_id = 'clinician-applications'
    and (storage.foldername(name))[1] = (select auth.uid())::text
    and exists (
      select 1 from public.clinician_account_requests r
      where r.id::text = (storage.foldername(name))[2]
        and r.user_id = (select auth.uid())
        and r.status = 'draft'
    )
  );

drop policy if exists clinician_application_read_own_or_admin on storage.objects;
create policy clinician_application_read_own_or_admin
  on storage.objects
  for select to authenticated
  using (
    bucket_id = 'clinician-applications'
    and (
      (storage.foldername(name))[1] = (select auth.uid())::text
      or public.is_munqidh_admin()
    )
  );

drop policy if exists clinician_application_delete_own_draft on storage.objects;
create policy clinician_application_delete_own_draft
  on storage.objects
  for delete to authenticated
  using (
    bucket_id = 'clinician-applications'
    and (storage.foldername(name))[1] = (select auth.uid())::text
    and exists (
      select 1 from public.clinician_account_requests r
      where r.id::text = (storage.foldername(name))[2]
        and r.user_id = (select auth.uid())
        and r.status = 'draft'
    )
  );

create or replace function public.submit_my_clinician_request(p_request_id uuid)
returns jsonb
language plpgsql
security definer
set search_path = ''
as $function$
declare
  v_request public.clinician_account_requests%rowtype;
  v_identity_count integer;
  v_role_doc_count integer;
begin
  if auth.uid() is null then raise exception 'Authentication required'; end if;
  if coalesce(auth.jwt() ->> 'aal', 'aal1') <> 'aal2' then
    raise exception 'Authenticator verification is required';
  end if;

  select * into v_request
  from public.clinician_account_requests
  where id = p_request_id and user_id = auth.uid()
  for update;

  if not found then raise exception 'Application draft not found'; end if;
  if v_request.status <> 'draft' then raise exception 'Only a draft can be submitted'; end if;

  if exists (
    select 1 from public.clinician_approvals a
    where a.user_id = auth.uid() and a.active = true
  ) then
    raise exception 'This account already has an active clinician approval';
  end if;

  if v_request.requested_role = 'doctor' and length(trim(v_request.license_number)) = 0 then
    raise exception 'Enter your professional license number';
  end if;

  select count(*) into v_identity_count
  from public.clinician_request_documents d
  where d.request_id = p_request_id and d.uploader_id = auth.uid()
    and d.document_type = 'identity';

  if v_identity_count = 0 then
    raise exception 'Upload a government identity document';
  end if;

  select count(*) into v_role_doc_count
  from public.clinician_request_documents d
  where d.request_id = p_request_id and d.uploader_id = auth.uid()
    and d.document_type = case
      when v_request.requested_role = 'doctor' then 'professional_license'
      else 'qualification_certificate'
    end;

  if v_role_doc_count = 0 then
    if v_request.requested_role = 'doctor' then
      raise exception 'Upload your professional license';
    else
      raise exception 'Upload your paramedic qualification certificate';
    end if;
  end if;

  update public.clinician_account_requests
  set status = 'pending',
      submitted_at = now(),
      updated_at = now()
  where id = p_request_id;

  return jsonb_build_object('success', true, 'request_id', p_request_id, 'status', 'pending');
end;
$function$;
revoke all on function public.submit_my_clinician_request(uuid) from public, anon;
grant execute on function public.submit_my_clinician_request(uuid) to authenticated;

create or replace function public.review_clinician_account_request(
  p_request_id uuid,
  p_decision text,
  p_decision_note text default ''
)
returns jsonb
language plpgsql
security definer
set search_path = ''
as $function$
declare
  v_request public.clinician_account_requests%rowtype;
  v_license_reference text;
begin
  if auth.uid() is null then raise exception 'Authentication required'; end if;
  if coalesce(auth.jwt() ->> 'aal', 'aal1') <> 'aal2' then
    raise exception 'Authenticator verification is required';
  end if;
  if not exists (select 1 from private.munqidh_admins a where a.user_id = auth.uid()) then
    raise exception 'Administrator access is required';
  end if;
  if p_decision not in ('approved','rejected') then
    raise exception 'Decision must be approved or rejected';
  end if;
  if char_length(coalesce(p_decision_note,'')) > 2000 then
    raise exception 'Review note is too long';
  end if;
  if p_decision = 'rejected' and char_length(trim(coalesce(p_decision_note,''))) < 5 then
    raise exception 'Enter a reason for rejection';
  end if;

  select * into v_request
  from public.clinician_account_requests
  where id = p_request_id
  for update;

  if not found then raise exception 'Application not found'; end if;
  if v_request.status <> 'pending' then raise exception 'This application is no longer pending'; end if;

  if p_decision = 'approved' then
    v_license_reference := coalesce(
      nullif(trim(v_request.license_number),''),
      nullif(trim(v_request.professional_title),''),
      'APPLICATION-' || left(v_request.id::text, 8)
    );

    insert into public.clinician_approvals
      (user_id, license_reference, verified_by, verified_at, active, role)
    values
      (v_request.user_id, v_license_reference, auth.uid()::text, now(), true, v_request.requested_role)
    on conflict (user_id) do update
      set license_reference = excluded.license_reference,
          verified_by = excluded.verified_by,
          verified_at = excluded.verified_at,
          active = true,
          role = excluded.role;
  else
    update public.clinician_approvals
    set active = false
    where user_id = v_request.user_id;
  end if;

  update public.clinician_account_requests
  set status = p_decision,
      reviewed_by = auth.uid(),
      reviewed_at = now(),
      decision_note = coalesce(p_decision_note,''),
      updated_at = now()
  where id = p_request_id;

  return jsonb_build_object(
    'success', true,
    'request_id', p_request_id,
    'status', p_decision,
    'approved_role', case when p_decision = 'approved' then v_request.requested_role else null end
  );
end;
$function$;
revoke all on function public.review_clinician_account_request(uuid,text,text) from public, anon;
grant execute on function public.review_clinician_account_request(uuid,text,text) to authenticated;

comment on table public.clinician_account_requests is
  'Doctor and paramedic account applications. Applicants can create drafts and submit them; only assigned administrators can review.';
comment on table public.clinician_request_documents is
  'Private identity and professional qualification files belonging to clinician account applications.';
comment on table private.munqidh_admins is
  'Privileged Munqidh application administrators. Membership must be assigned by a trusted project owner.';
comment on function public.review_clinician_account_request(uuid,text,text) is
  'AAL2 administrator-only decision endpoint that also activates or deactivates the existing clinician approval role.';
