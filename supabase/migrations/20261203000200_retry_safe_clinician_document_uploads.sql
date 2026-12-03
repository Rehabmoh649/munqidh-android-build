-- Make clinician document replacement/retry safe after transient network failures.
-- The stable Storage path is scoped to the authenticated user and their own draft.
grant update on public.clinician_request_documents to authenticated;

drop policy if exists clinician_request_documents_update_own_draft
  on public.clinician_request_documents;
create policy clinician_request_documents_update_own_draft
  on public.clinician_request_documents
  for update to authenticated
  using (
    uploader_id = (select auth.uid())
    and exists (
      select 1
      from public.clinician_account_requests r
      where r.id = clinician_request_documents.request_id
        and r.user_id = (select auth.uid())
        and r.status = 'draft'
    )
  )
  with check (
    uploader_id = (select auth.uid())
    and exists (
      select 1
      from public.clinician_account_requests r
      where r.id = clinician_request_documents.request_id
        and r.user_id = (select auth.uid())
        and r.status = 'draft'
    )
    and storage_path like ((select auth.uid())::text || '/' || request_id::text || '/%')
  );

-- Supabase Storage upsert performs an UPDATE when the stable object already exists.
drop policy if exists clinician_application_update_own_draft on storage.objects;
create policy clinician_application_update_own_draft
  on storage.objects
  for update to authenticated
  using (
    bucket_id = 'clinician-applications'
    and (storage.foldername(name))[1] = (select auth.uid())::text
    and exists (
      select 1
      from public.clinician_account_requests r
      where r.id::text = (storage.foldername(name))[2]
        and r.user_id = (select auth.uid())
        and r.status = 'draft'
    )
  )
  with check (
    bucket_id = 'clinician-applications'
    and (storage.foldername(name))[1] = (select auth.uid())::text
    and exists (
      select 1
      from public.clinician_account_requests r
      where r.id::text = (storage.foldername(name))[2]
        and r.user_id = (select auth.uid())
        and r.status = 'draft'
    )
  );
