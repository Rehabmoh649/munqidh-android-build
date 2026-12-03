#!/usr/bin/env python3
"""Munqidh v2.15: applicant and administrator clinician-account pages."""

from pathlib import Path
import re

HTML = Path("extracted/munqidh-android/app/src/main/assets/index.html")
GRADLE = Path("extracted/munqidh-android/app/build.gradle")
if not HTML.is_file() or not GRADLE.is_file():
    raise SystemExit("Munqidh Android source files were not found.")

page = HTML.read_text(encoding="utf-8")

# Responsive page styling follows the app's existing card, field and button system.
css = r"""
  .clinician-request-card { margin-top:14px; }
  .clinician-request-status { margin:12px 0 16px; padding:14px; border-radius:14px; border:1px solid var(--hairline); background:var(--surface, rgba(13,115,119,.06)); }
  .clinician-request-status strong { display:block; margin-bottom:5px; }
  .clinician-doc-row { display:flex; align-items:center; justify-content:space-between; gap:10px; padding:10px 0; border-bottom:1px solid var(--hairline); }
  .clinician-doc-row:last-child { border-bottom:0; }
  .clinician-doc-row span { min-width:0; overflow-wrap:anywhere; font-size:12px; }
  .clinician-admin-tabs { display:flex; gap:8px; overflow-x:auto; padding:4px 0 12px; margin:12px 0; position:sticky; top:0; z-index:5; background:var(--bg,#fff); }
  .clinician-admin-tab { flex:1 0 auto; border:1px solid var(--hairline); border-radius:12px; padding:10px 14px; background:var(--card,rgba(13,115,119,.04)); color:var(--ink); font-weight:700; }
  .clinician-admin-tab[aria-selected="true"] { background:var(--surface,rgba(13,115,119,.14)); border-color:var(--brand,#0D7377); color:var(--brand,#0D7377); }
  .clinician-admin-pane[hidden] { display:none !important; }
  .clinician-admin-count { display:inline-block; margin-inline-start:6px; opacity:.75; font-size:11px; }
  .clinician-review-card { margin:14px 0; padding:16px; border:1px solid var(--hairline); border-radius:16px; background:var(--card, rgba(13,115,119,.035)); }
  .clinician-review-card h3 { margin:0 0 6px; font-size:16px; }
  .clinician-review-meta { font-size:12px; line-height:1.6; color:var(--ink-soft); margin-bottom:10px; overflow-wrap:anywhere; }
  .clinician-review-actions { display:flex; gap:9px; margin-top:12px; }
  .clinician-review-actions .btn { flex:1; }
  .clinician-preview-backdrop { position:fixed; inset:0; z-index:9999; display:none; align-items:center; justify-content:center; padding:16px; background:rgba(3,20,22,.82); }
  .clinician-preview-panel { width:min(900px,100%); max-height:92vh; overflow:auto; border-radius:18px; background:var(--bg,#fff); color:var(--ink,#10292A); padding:14px; }
  .clinician-preview-panel iframe { width:100%; height:70vh; border:0; background:#fff; border-radius:10px; }
  .clinician-preview-panel img { display:block; max-width:100%; max-height:70vh; margin:auto; object-fit:contain; }
  .clinician-file-hint { font-size:11px; color:var(--ink-soft); margin-top:5px; line-height:1.45; }
  .clinician-file-picker { display:flex; align-items:center; gap:10px; flex-wrap:wrap; margin-top:7px; }
  .clinician-file-input { position:absolute; width:1px; height:1px; padding:0; margin:-1px; overflow:hidden; clip:rect(0,0,0,0); white-space:nowrap; border:0; }
  .clinician-file-name { min-width:0; overflow-wrap:anywhere; font-size:12px; color:var(--ink-soft); }
  .clinician-file-picker .btn { flex:0 0 auto; }
  .clinician-inline-actions { display:flex; gap:10px; flex-wrap:wrap; margin-top:12px; }
  .clinician-inline-actions .btn { flex:1; min-width:140px; }
  @media(prefers-color-scheme:dark){
    .clinician-request-status,.clinician-review-card { background:#17393A; border-color:rgba(230,244,241,.2); }
    .clinician-review-meta,.clinician-file-hint { color:rgba(230,244,241,.76); }
    .clinician-preview-panel { background:#10292A; color:#E6F4F1; }
  }
"""
if "clinician-preview-backdrop" not in page:
    if page.count("</style>") != 1:
        raise SystemExit("Could not find the unique closing style tag.")
    page = page.replace("</style>", css + "\n</style>", 1)

# Add the applicant route for every signed-in user and a hidden admin route.
home_marker = 'id="goCreate"'
if 'id="goClinicianRequest"' not in page:
    pos = page.find(home_marker)
    if pos < 0:
        raise SystemExit("Could not find the home-screen role cards.")
    button_start = page.rfind("<button", 0, pos)
    if button_start < 0:
        raise SystemExit("Could not locate the patient role-card button.")
    home_buttons = r'''<button class="role-card" id="goMedicalProfessional" type="button" style="display:none">
        <div class="role-icon doctor">+</div>
        <div><b>I'm a Medical Professional</b><p>Open the approved Doctor / Paramedic portal.</p></div>
      </button>
      <button class="role-card" id="goClinicianRequest" type="button">
        <div class="role-icon doctor">+</div>
        <div><b>Request Doctor / Paramedic Account</b><p>Submit your credentials and identity documents for review.</p></div>
      </button>
      <button class="role-card" id="goClinicianAdmin" type="button" style="display:none">
        <div class="role-icon paramedic">✓</div>
        <div><b>Verify Clinician Applications</b><p>Review applications, inspect uploaded files, and approve or reject requests.</p></div>
      </button>
      '''
    page = page[:button_start] + home_buttons + page[button_start:]
elif 'id="goClinicianAdmin"' not in page:
    raise SystemExit("Applicant button exists but administrator navigation is missing.")

# The original Android home screen already contains a medical-professional card.
# Hide that legacy entry unconditionally; only the new database-gated card below
# is allowed to appear after get_my_clinician_role() confirms an active approval.
legacy_card = re.search(
    r'<button\b(?=[^>]*class=["\']role-card["\'])[^>]*>[\s\S]*?Doctors can update records\. Paramedics can view emergency information only\.[\s\S]*?</button>',
    page,
    flags=re.I,
)
if legacy_card:
    legacy_html = legacy_card.group(0)
    opening = re.search(r'^<button\b[^>]*>', legacy_html, flags=re.I)
    if opening:
        tag = opening.group(0)
        if re.search(r'\sstyle=["\'][^"\']*display\s*:\s*none', tag, flags=re.I):
            pass
        elif re.search(r'\sstyle=["\']', tag, flags=re.I):
            tag = re.sub(r'\sstyle=(["\'])(.*?)\1', lambda m: ' style=' + m.group(1) + m.group(2).rstrip(';') + ';display:none' + m.group(1), tag, count=1, flags=re.I)
        else:
            tag = tag[:-1] + ' style="display:none">'
        page = page.replace(opening.group(0), tag, 1)

request_screen = r'''    <!-- ============ CLINICIAN ACCOUNT REQUEST ============ -->
    <section class="screen" id="screen-clinician-request" aria-label="Request clinician account">
      <h1 class="screen-title">Request a Doctor / Paramedic Account</h1>
      <p class="screen-sub">All signed-in users can apply. Upload your identity document and the professional credential for the role you request. An administrator must approve the application before clinician access is enabled.</p>

      <div class="clinician-request-status" id="clinicianRequestStatus" style="display:none"></div>

      <div id="clinicianRequestFormWrap">
        <div class="card clinician-request-card">
          <div class="field" id="f-clinician-name">
            <label for="clinicianApplicantName">Full legal name</label>
            <input id="clinicianApplicantName" type="text" maxlength="160" autocomplete="name" placeholder="Name as shown on your documents">
          </div>
          <div class="field" id="f-clinician-role">
            <label for="clinicianRequestedRole">Account type</label>
            <select id="clinicianRequestedRole">
              <option value="doctor">Doctor</option>
              <option value="paramedic">Paramedic</option>
            </select>
          </div>
          <div class="field">
            <label for="clinicianProfessionalTitle">Professional title</label>
            <input id="clinicianProfessionalTitle" type="text" maxlength="160" placeholder="e.g. General Practitioner / Emergency Medical Technician">
          </div>
          <div class="field" id="clinicianLicenseNumberField">
            <label for="clinicianLicenseNumber">Professional license / registration number</label>
            <input id="clinicianLicenseNumber" type="text" maxlength="120" placeholder="Enter the license number">
          </div>
          <div class="field">
            <label for="clinicianOrganization">Hospital, clinic or organization</label>
            <input id="clinicianOrganization" type="text" maxlength="200" placeholder="Organization name (optional)">
          </div>
          <div class="field">
            <label for="clinicianSpecialty">Specialty / qualification</label>
            <input id="clinicianSpecialty" type="text" maxlength="160" placeholder="Specialty or qualification (optional)">
          </div>
          <div class="field">
            <label for="clinicianContactPhone">Contact phone</label>
            <input id="clinicianContactPhone" type="tel" maxlength="40" placeholder="Contact number (optional)">
          </div>
        </div>

        <div class="card clinician-request-card">
          <h3>Required documents</h3>
          <p class="footnote">Accepted formats: PDF, JPG or PNG. Maximum 10 MB per file. Files are stored privately and can only be accessed by you and authorized Munqidh administrators.</p>
          <div class="field">
            <label for="clinicianIdentityFile">Government identity document *</label>
            <input id="clinicianIdentityFile" class="clinician-file-input" type="file" accept=".pdf,.jpg,.jpeg,.png,application/pdf,image/jpeg,image/png" aria-label="Select identity document">
            <div class="clinician-file-picker">
              <button class="btn btn-outline" id="clinicianIdentityFileChoose" type="button">Choose file</button>
              <span class="clinician-file-name" id="clinicianIdentityFileName">No file selected</span>
            </div>
            <div class="clinician-file-hint">Required for both doctors and paramedics.</div>
          </div>
          <div class="field" id="clinicianDoctorDocumentField">
            <label for="clinicianDoctorLicenseFile">Professional license *</label>
            <input id="clinicianDoctorLicenseFile" class="clinician-file-input" type="file" accept=".pdf,.jpg,.jpeg,.png,application/pdf,image/jpeg,image/png" aria-label="Select license document">
            <div class="clinician-file-picker">
              <button class="btn btn-outline" id="clinicianDoctorLicenseFileChoose" type="button">Choose file</button>
              <span class="clinician-file-name" id="clinicianDoctorLicenseFileName">No file selected</span>
            </div>
          </div>
          <div class="field" id="clinicianParamedicDocumentField" style="display:none">
            <label for="clinicianParamedicQualificationFile">Paramedic qualification certificate *</label>
            <input id="clinicianParamedicQualificationFile" class="clinician-file-input" type="file" accept=".pdf,.jpg,.jpeg,.png,application/pdf,image/jpeg,image/png" aria-label="Select qualification document">
            <div class="clinician-file-picker">
              <button class="btn btn-outline" id="clinicianParamedicQualificationFileChoose" type="button">Choose file</button>
              <span class="clinician-file-name" id="clinicianParamedicQualificationFileName">No file selected</span>
            </div>
          </div>
          <div class="field">
            <label for="clinicianOtherDocumentFile">Additional supporting document (optional)</label>
            <input id="clinicianOtherDocumentFile" class="clinician-file-input" type="file" accept=".pdf,.jpg,.jpeg,.png,application/pdf,image/jpeg,image/png" aria-label="Select other document">
            <div class="clinician-file-picker">
              <button class="btn btn-outline" id="clinicianOtherDocumentFileChoose" type="button">Choose file</button>
              <span class="clinician-file-name" id="clinicianOtherDocumentFileName">No file selected</span>
            </div>
          </div>
          <div class="field">
            <label for="clinicianApplicationNotes">Additional information</label>
            <textarea id="clinicianApplicationNotes" rows="3" maxlength="2000" placeholder="Add information that may help the administrator review your request."></textarea>
          </div>
        </div>
        <button class="btn btn-primary" id="submitClinicianRequestBtn" type="button" style="margin-top:16px">Upload documents and submit request</button>
        <p class="footnote">Submitting an application does not grant medical-record access. Your account receives the requested clinician role only after administrator approval.</p>
      </div>
    </section>

    <!-- ============ CLINICIAN APPLICATION ADMINISTRATION ============ -->
    <section class="screen" id="screen-clinician-admin" aria-label="Verify clinician applications">
      <h1 class="screen-title">Clinician Verification</h1>
      <p class="screen-sub">Administrator-only review queue. Inspect the applicant details and private supporting documents before making a decision.</p>
      <div class="clinician-request-status" id="clinicianAdminAccessStatus">Checking administrator permission…</div>
      <div id="clinicianAdminRequestList"></div>
      <div class="clinician-preview-backdrop" id="clinicianDocumentPreview">
        <div class="clinician-preview-panel">
          <div class="clinician-inline-actions" style="justify-content:space-between;margin-top:0;margin-bottom:10px">
            <b id="clinicianPreviewTitle">Application document</b>
            <button class="btn btn-ghost" id="closeClinicianPreview" type="button">Close</button>
          </div>
          <div id="clinicianPreviewBody"></div>
          <div class="clinician-inline-actions">
            <a class="btn btn-outline" id="clinicianPreviewOpenLink" href="#" target="_blank" rel="noopener">Open / Download</a>
          </div>
        </div>
      </div>
    </section>

'''
screen_anchor = '    <!-- ============ CLINICIAN MFA ============ -->'
if 'id="screen-clinician-request"' not in page:
    if page.count(screen_anchor) != 1:
        raise SystemExit("Could not locate clinician screen insertion point.")
    page = page.replace(screen_anchor, request_screen + screen_anchor, 1)

# Keep page-local navigation consistent with the app's hardware/back navigation.
back_pattern = r'var backTarget = \{([^}]+)\};'
if 'clinician-request' not in page:
    page, n = re.subn(
        back_pattern,
        lambda m: 'var backTarget = {' + m.group(1).rstrip() + ', "clinician-request":"home", "clinician-admin":"home"};',
        page,
        count=1
    )
    if n != 1:
        raise SystemExit("Could not update the screen back-navigation map.")

# State is session-local; request ownership and administrator status are still checked on the server.
if "var currentClinicianApplicationId" not in page:
    anchor = "  var AUTH_USER = null;"
    if page.count(anchor) != 1:
        raise SystemExit("Could not locate authenticated-user state.")
    page = page.replace(
        anchor,
        anchor + '''
  var currentClinicianApplicationId = null;
  var currentClinicianApplication = null;
  var munqidhAdminAccess = false;
  var CLINICIAN_APPLICATION_BUCKET = "clinician-applications";
''',
        1
    )

functions = r'''  function clinicianRequestFieldValue(id){
    var node = $(id);
    return node ? String(node.value || "").trim() : "";
  }

  function setClinicianRequestRoleFields(){
    var role = clinicianRequestFieldValue("clinicianRequestedRole") || "doctor";
    $("clinicianDoctorDocumentField").style.display = role === "doctor" ? "" : "none";
    $("clinicianParamedicDocumentField").style.display = role === "paramedic" ? "" : "none";
    $("clinicianLicenseNumberField").style.display = role === "doctor" ? "" : "none";
  }

  async function refreshClinicianAdminAccess(){
    var button = $("goClinicianAdmin");
    if(!AUTH_USER || !supabaseClient){
      munqidhAdminAccess = false;
      if(button) button.style.display = "none";
      return false;
    }
    try{
      // Do not hide the existing admin entry while refreshing the same session:
      // token refresh events occur frequently and caused visible flicker.
      var result = await supabaseClient.rpc("is_munqidh_admin_member");
      if(result.error) throw result.error;
      munqidhAdminAccess = result.data === true;
      if(button) button.style.display = munqidhAdminAccess ? "" : "none";
      return munqidhAdminAccess;
    }catch(error){
      // Keep the last known navigation state during a transient network failure.
      // The admin screen still performs a fresh AAL2 + membership check server-side.
      console.warn("Could not refresh administrator membership", error);
      return munqidhAdminAccess;
    }
  }

  function setClinicianRequestStatus(message, status){
    var box = $("clinicianRequestStatus");
    if(!box) return;
    box.style.display = "";
    box.textContent = "";
    var strong = document.createElement("strong");
    strong.textContent = status || "Application status";
    var detail = document.createElement("div");
    detail.textContent = message;
    box.appendChild(strong);
    box.appendChild(detail);
  }

  function resetClinicianRequestForm(){
    currentClinicianApplicationId = null;
    currentClinicianApplication = null;
    [
      "clinicianApplicantName","clinicianProfessionalTitle","clinicianLicenseNumber",
      "clinicianOrganization","clinicianSpecialty","clinicianContactPhone","clinicianApplicationNotes"
    ].forEach(function(id){ if($(id)) $(id).value = ""; });
    $("clinicianRequestedRole").value = "doctor";
    ["clinicianIdentityFile","clinicianDoctorLicenseFile","clinicianParamedicQualificationFile","clinicianOtherDocumentFile"]
      .forEach(function(id){ if($(id)) $(id).value = ""; });
    setClinicianRequestRoleFields();
  }

  async function loadMyClinicianApplication(){
    if(!AUTH_USER || !supabaseClient) throw new Error("Sign in before requesting a clinician account.");
    $("clinicianRequestFormWrap").style.display = "none";
    $("clinicianRequestStatus").style.display = "none";
    resetClinicianRequestForm();

    var activeRole = null;
    try{
      var roleResult = await supabaseClient.rpc("get_my_clinician_role");
      if(!roleResult.error && (roleResult.data === "doctor" || roleResult.data === "paramedic")){
        activeRole = roleResult.data;
      }
    }catch(ignore){}

    var result = await supabaseClient
      .from("clinician_account_requests")
      .select("id,user_id,requested_role,full_name,professional_title,license_number,organization,specialty,contact_phone,notes,status,decision_note,created_at,submitted_at")
      .eq("user_id", AUTH_USER.id)
      .order("created_at", {ascending:false})
      .limit(1);

    if(result.error) throw result.error;
    var latest = result.data && result.data.length ? result.data[0] : null;

    if(activeRole){
      setClinicianRequestStatus("This account already has an active " + activeRole + " approval. Use the clinician portal from the home screen.", "Clinician account approved");
      return;
    }

    if(latest && latest.status === "pending"){
      setClinicianRequestStatus(
        "Your " + latest.requested_role + " account request was submitted on " +
        (latest.submitted_at ? new Date(latest.submitted_at).toLocaleString() : "—") +
        ". It is waiting for administrator review. You will not receive clinician access until it is approved.",
        "Pending review"
      );
      return;
    }
    if(latest && latest.status === "approved"){
      setClinicianRequestStatus("Your clinician application was approved. Sign out and sign in again if your clinician portal does not appear yet.", "Approved");
      return;
    }
    if(latest && latest.status === "rejected"){
      setClinicianRequestStatus("Your previous request was rejected. Reason: " + (latest.decision_note || "No reason was supplied.") + " You can submit a corrected application below.", "Previous request rejected");
    }
    if(latest && latest.status === "draft"){
      currentClinicianApplicationId = latest.id;
      currentClinicianApplication = latest;
      $("clinicianRequestedRole").value = latest.requested_role || "doctor";
      $("clinicianApplicantName").value = latest.full_name || "";
      $("clinicianProfessionalTitle").value = latest.professional_title || "";
      $("clinicianLicenseNumber").value = latest.license_number || "";
      $("clinicianOrganization").value = latest.organization || "";
      $("clinicianSpecialty").value = latest.specialty || "";
      $("clinicianContactPhone").value = latest.contact_phone || "";
      $("clinicianApplicationNotes").value = latest.notes || "";
    }else{
      currentClinicianApplication = null;
      currentClinicianApplicationId = null;
    }
    $("clinicianRequestFormWrap").style.display = "";
    setClinicianRequestRoleFields();
  }

  function hideLegacyMedicalProfessionalCard(){
    // The original app's medical-professional card is not always a <button>;
    // hide it by its distinctive legacy description, regardless of tag type.
    var legacyText = "Doctors can update records. Paramedics can view emergency information only.";
    var cards = document.querySelectorAll(".role-card, button, a, [role='button']");
    cards.forEach(function(card){
      var text = String(card.innerText || card.textContent || "").toLowerCase();
      if(text.indexOf("doctors can update records.") >= 0 &&
         text.indexOf("paramedics can view emergency information only.") >= 0){
        card.style.setProperty("display","none","important");
        card.setAttribute("aria-hidden","true");
      }
    });
  }

  async function refreshMedicalProfessionalVisibility(){
    var button = $("goMedicalProfessional");
    var requestButton = $("goClinicianRequest");
    if(button) button.style.display = "none";
    // Until the server confirms an active approval, keep the application route available.
    if(requestButton) requestButton.style.display = "";
    if(!AUTH_USER || !supabaseClient) return false;
    try{
      var result = await supabaseClient.rpc("get_my_clinician_role");
      if(result.error) throw result.error;
      var role = String(result.data || "").toLowerCase();
      var approved = role === "doctor" || role === "paramedic";
      if(button) button.style.display = approved ? "" : "none";
      // Approved clinicians go straight to their professional portal; they no longer
      // need to see or submit another Doctor / Paramedic account request.
      if(requestButton) requestButton.style.display = approved ? "none" : "";
      return approved;
    }catch(error){
      // Fail closed for professional access, but do not hide the application route
      // when the approval lookup is unavailable.
      if(button) button.style.display = "none";
      if(requestButton) requestButton.style.display = "";
      console.warn("Could not refresh clinician approval state", error);
      return false;
    }
  }

  async function openMedicalProfessionalPage(){
    if(!AUTH_USER || !supabaseClient){ toast("Please sign in first.", true); show("login"); return; }
    var button = $("goMedicalProfessional");
    if(button) button.style.display = "none";
    try{
      var ready = await ensureAccountMfa();
      if(!ready) return;
      var role = await loadMyClinicianRole();
      if(role !== "doctor" && role !== "paramedic") throw new Error("This account does not have an approved Doctor or Paramedic role.");
      if(button) button.style.display = "";
      show("scan");
    }catch(error){
      if(button) button.style.display = "none";
      toast(authErrorMessage(error), true);
    }
  }

  async function openClinicianRequestPage(){
    if(!AUTH_USER || !supabaseClient){ toast("Please sign in first.", true); show("login"); return; }
    var ready = await ensureAccountMfa();
    if(!ready) return;
    try{
      await loadMyClinicianApplication();
      show("clinician-request");
    }catch(error){ toast(authErrorMessage(error), true); }
  }

  function bindClinicianFilePicker(inputId){
    var input = $(inputId);
    var button = $(inputId + "Choose");
    var name = $(inputId + "Name");
    if(!input || !button || !name) return;
    button.addEventListener("click", function(){ input.click(); });
    input.addEventListener("change", function(){
      var file = selectedClinicianFile(inputId);
      name.textContent = file ? file.name + " (" + Math.max(1,Math.round(file.size/1024)) + " KB)" : "No file selected";
    });
  }

  function selectedClinicianFile(id){
    var input = $(id);
    return input && input.files && input.files.length ? input.files[0] : null;
  }

  async function uploadClinicianRequestDocument(requestId, documentType, file){
    if(!file) return false;
    var allowed = ["application/pdf","image/jpeg","image/png"];
    if(allowed.indexOf(file.type) < 0) throw new Error("Only PDF, JPG and PNG documents are accepted.");
    if(file.size <= 0 || file.size > 10 * 1024 * 1024) throw new Error("Each document must be no larger than 10 MB.");
    var extension = file.name.indexOf(".") >= 0 ? file.name.split(".").pop().toLowerCase() : "";
    if(["pdf","jpg","jpeg","png"].indexOf(extension) < 0) throw new Error("The selected file extension is not supported.");

    var sessionResult = await supabaseClient.auth.getSession();
    if(sessionResult.error) throw sessionResult.error;
    var accessToken = sessionResult.data && sessionResult.data.session && sessionResult.data.session.access_token;
    if(!accessToken) throw new Error("Your session has expired. Please sign in again.");

    // Send multipart/form-data without custom headers. This is a CORS-simple
    // request and avoids Android WebView failing between Storage OPTIONS and POST.
    var formData = new FormData();
    formData.append("access_token", accessToken);
    formData.append("request_id", requestId);
    formData.append("document_type", documentType);
    formData.append("file", file, file.name);

    var response;
    try{
      response = await fetch("https://bvyxfddoldxuspvdrutm.supabase.co/functions/v1/upload-clinician-document", {
        method:"POST",
        // Supabase API gateway requires the project API key even when the
        // function performs its own user-token validation.
        headers:{
          "apikey": supabaseClient.supabaseKey,
          "Authorization": "Bearer " + accessToken
        },
        body:formData
      });
    }catch(networkError){
      throw new Error("Could not reach the secure document upload service. Check the connection and try again.");
    }

    var result;
    try{ result = await response.json(); }
    catch(parseError){ throw new Error("The document upload service returned an invalid response."); }
    if(!response.ok || !result || result.success !== true){
      throw new Error(result && result.error ? result.error : "Document upload failed (HTTP " + response.status + ").");
    }

    // Save metadata only after the Edge Function confirms that Storage accepted the file.
    var saved = await supabaseClient.from("clinician_request_documents").upsert({
      request_id:requestId,
      uploader_id:AUTH_USER.id,
      document_type:documentType,
      storage_path:result.path,
      original_name:result.original_name || String(file.name || "document").slice(0,255),
      mime_type:result.mime_type || file.type,
      size_bytes:result.size_bytes || file.size
    }, {onConflict:"storage_path"});
    if(saved.error) throw saved.error;
    return true;
  }

  async function submitClinicianAccountRequest(){
    if(!AUTH_USER || !supabaseClient){ toast("Please sign in first.", true); return; }
    var button = $("submitClinicianRequestBtn");
    button.disabled = true;
    var submissionStage = "validating application";
    try{
      var fullName = clinicianRequestFieldValue("clinicianApplicantName");
      var requestedRole = clinicianRequestFieldValue("clinicianRequestedRole");
      if(fullName.length < 2){ $("f-clinician-name").classList.add("invalid"); throw new Error("Enter your full legal name."); }
      if(requestedRole !== "doctor" && requestedRole !== "paramedic") throw new Error("Choose Doctor or Paramedic.");
      var payload = {
        user_id:AUTH_USER.id,
        requested_role:requestedRole,
        full_name:fullName,
        professional_title:clinicianRequestFieldValue("clinicianProfessionalTitle"),
        license_number:clinicianRequestFieldValue("clinicianLicenseNumber"),
        organization:clinicianRequestFieldValue("clinicianOrganization"),
        specialty:clinicianRequestFieldValue("clinicianSpecialty"),
        contact_phone:clinicianRequestFieldValue("clinicianContactPhone"),
        notes:clinicianRequestFieldValue("clinicianApplicationNotes"),
        status:"draft"
      };
      if(requestedRole === "doctor" && !payload.license_number) throw new Error("Enter your professional license number.");

      var identityFile = selectedClinicianFile("clinicianIdentityFile");
      var roleFile = selectedClinicianFile(requestedRole === "doctor" ? "clinicianDoctorLicenseFile" : "clinicianParamedicQualificationFile");
      if(!identityFile) throw new Error("Please select your government-issued ID document.");
      if(!roleFile) throw new Error(requestedRole === "doctor" ? "Please select your professional license." : "Please select your paramedic qualification certificate.");
      if(identityFile.name === roleFile.name && identityFile.size === roleFile.size && identityFile.lastModified === roleFile.lastModified){
        throw new Error("Please select two different documents: your government-issued ID and your professional license or qualification certificate.");
      }
      [identityFile, roleFile, selectedClinicianFile("clinicianOtherDocumentFile")].filter(Boolean).forEach(function(file){
        if(file.size <= 0 || file.size > 10 * 1024 * 1024) throw new Error("Each document must be no larger than 10 MB.");
        if(["application/pdf","image/jpeg","image/png"].indexOf(file.type) < 0) throw new Error("Only PDF, JPG and PNG documents are accepted.");
      });

      submissionStage = "saving application details";
      var requestId = currentClinicianApplicationId;
      if(requestId){
        var updated = await supabaseClient.from("clinician_account_requests")
          .update(payload).eq("id",requestId).eq("user_id",AUTH_USER.id).eq("status","draft");
        if(updated.error) throw updated.error;
      }else{
        var created = await supabaseClient.from("clinician_account_requests")
          .insert(payload).select("id").single();
        if(created.error) throw created.error;
        requestId = created.data.id;
        currentClinicianApplicationId = requestId;
      }

      submissionStage = "uploading identity document";
      await uploadClinicianRequestDocument(requestId,"identity",selectedClinicianFile("clinicianIdentityFile"));
      if(requestedRole === "doctor"){
        submissionStage = "uploading professional license";
        await uploadClinicianRequestDocument(requestId,"professional_license",selectedClinicianFile("clinicianDoctorLicenseFile"));
      }else{
        submissionStage = "uploading paramedic qualification certificate";
        await uploadClinicianRequestDocument(requestId,"qualification_certificate",selectedClinicianFile("clinicianParamedicQualificationFile"));
      }
      if(selectedClinicianFile("clinicianOtherDocumentFile")){
        submissionStage = "uploading additional document";
        await uploadClinicianRequestDocument(requestId,"other",selectedClinicianFile("clinicianOtherDocumentFile"));
      }

      submissionStage = "submitting application for administrator review";
      var submitted = await supabaseClient.rpc("submit_my_clinician_request",{p_request_id:requestId});
      if(submitted.error) throw submitted.error;
      currentClinicianApplicationId = null;
      currentClinicianApplication = null;
      submissionStage = "refreshing application status";
      await loadMyClinicianApplication();
      toast("Your clinician account request and supporting documents were submitted for administrator review.");
    }catch(error){
      var diagnosticMessage = error && (error.message || error.error_description || error.details)
        ? String(error.message || error.error_description || error.details)
        : authErrorMessage(error);
      console.error("Clinician application failed during: " + submissionStage, error);
      toast("Request failed while " + submissionStage + ". " + diagnosticMessage, true);
    }finally{
      button.disabled = false;
    }
  }

  function createClinicianReviewText(parent, tag, text){
    var node = document.createElement(tag);
    node.textContent = text || "";
    parent.appendChild(node);
    return node;
  }

  async function previewClinicianRequestDocument(doc){
    var result = await supabaseClient.storage
      .from(CLINICIAN_APPLICATION_BUCKET)
      .createSignedUrl(doc.storage_path, 300);
    if(result.error) throw result.error;
    var url = result.data && result.data.signedUrl;
    if(!url) throw new Error("Could not create a private document preview link.");
    $("clinicianPreviewTitle").textContent = doc.document_type.replace(/_/g," ") + " · " + doc.original_name;
    $("clinicianPreviewBody").textContent = "";
    $("clinicianPreviewOpenLink").href = url;
    if(doc.mime_type === "application/pdf"){
      var frame = document.createElement("iframe");
      frame.src = url;
      frame.setAttribute("title","Clinician application PDF document");
      $("clinicianPreviewBody").appendChild(frame);
    }else{
      var image = document.createElement("img");
      image.src = url;
      image.alt = "Uploaded clinician application document";
      $("clinicianPreviewBody").appendChild(image);
    }
    $("clinicianDocumentPreview").style.display = "flex";
  }

  async function loadClinicianAdminRequests(){
    var root = $("clinicianAdminRequestList");
    root.textContent = "";
    $("clinicianAdminAccessStatus").textContent = "Verifying administrator permission…";
    var permission = await supabaseClient.rpc("is_munqidh_admin");
    if(permission.error) throw permission.error;
    if(permission.data !== true){
      munqidhAdminAccess = false;
      $("clinicianAdminAccessStatus").textContent = "Administrator permission and MFA verification are required.";
      throw new Error("Administrator permission is required. Complete MFA verification and try again.");
    }
    munqidhAdminAccess = true;
    $("clinicianAdminAccessStatus").textContent = "Administrator access verified. Select a status tab to review applications and approvals.";

    var result = await supabaseClient.from("clinician_account_requests")
      .select("id,user_id,requested_role,full_name,professional_title,license_number,organization,specialty,contact_phone,notes,status,submitted_at,created_at,reviewed_at,decision_note,clinician_request_documents(id,document_type,storage_path,original_name,mime_type,size_bytes,uploaded_at)")
      .in("status",["pending","approved","rejected"])
      .order("submitted_at",{ascending:false});
    if(result.error) throw result.error;
    var requests = result.data || [];
    var approvalsResult = await supabaseClient.rpc("list_active_clinician_approvals");
    if(approvalsResult.error) throw approvalsResult.error;
    var approvals = approvalsResult.data || [];

    var groups = {
      pending: {label:"Pending",items:[],count:0},
      approved: {label:"Approved",items:[],count:0},
      rejected: {label:"Rejected",items:[],count:0},
      active: {label:"Active approvals",items:[],count:approvals.length}
    };
    requests.forEach(function(request){
      var key = String(request.status || "").toLowerCase();
      if(groups[key]) groups[key].items.push(request);
    });
    groups.pending.count = groups.pending.items.length;
    groups.approved.count = groups.approved.items.length + approvals.length;
    groups.rejected.count = groups.rejected.items.length;

    var tabs = document.createElement("div");
    tabs.className = "clinician-admin-tabs";
    tabs.setAttribute("role","tablist");
    var panes = {};
    var tabButtons = {};
    ["pending","approved","rejected"].forEach(function(key){
      var group = groups[key];
      var tab = document.createElement("button");
      tab.type = "button";
      tab.className = "clinician-admin-tab";
      tab.setAttribute("role","tab");
      tab.setAttribute("aria-selected","false");
      tab.textContent = group.label;
      var count = document.createElement("span");
      count.className = "clinician-admin-count";
      count.textContent = String(group.count);
      tab.appendChild(count);
      tabs.appendChild(tab);
      tabButtons[key] = tab;
      var pane = document.createElement("section");
      pane.className = "clinician-admin-pane";
      pane.setAttribute("role","tabpanel");
      pane.hidden = true;
      panes[key] = pane;
      root.appendChild(pane);
    });
    var activeTab = "pending";
    function selectAdminTab(key){
      activeTab = key;
      Object.keys(tabButtons).forEach(function(name){
        var selected = name === key;
        tabButtons[name].setAttribute("aria-selected",selected ? "true" : "false");
        panes[name].hidden = !selected;
      });
    }
    Object.keys(tabButtons).forEach(function(key){
      tabButtons[key].addEventListener("click",function(){selectAdminTab(key);});
    });
    root.insertBefore(tabs,root.firstChild);

    function appendEmpty(pane,message){
      createClinicianReviewText(pane,"p",message);
    }
    function renderRequest(request,pane){
      var card = document.createElement("div");
      card.className = "clinician-review-card";
      card.setAttribute("data-request-id",request.id);
      var title = document.createElement("h3");
      title.textContent = (request.full_name || "Applicant") + " · " + (request.requested_role === "doctor" ? "Doctor" : "Paramedic");
      card.appendChild(title);
      var status = document.createElement("div");
      status.className = "clinician-request-status";
      status.textContent = "Status: " + String(request.status || "unknown").toUpperCase() +
        (request.reviewed_at ? " · Reviewed: " + new Date(request.reviewed_at).toLocaleString() : "");
      card.appendChild(status);
      var meta = document.createElement("div");
      meta.className = "clinician-review-meta";
      meta.textContent =
        "Submitted: " + (request.submitted_at ? new Date(request.submitted_at).toLocaleString() : "—") +
        "\\nProfessional title: " + (request.professional_title || "—") +
        "\\nLicense / reference: " + (request.license_number || "—") +
        "\\nOrganization: " + (request.organization || "—") +
        "\\nSpecialty / qualification: " + (request.specialty || "—") +
        "\\nContact: " + (request.contact_phone || "—") +
        "\\nApplicant account ID: " + request.user_id +
        "\\nDecision note: " + (request.decision_note || "—") +
        "\\nAdditional notes: " + (request.notes || "—");
      card.appendChild(meta);
      var docsTitle = document.createElement("b");
      docsTitle.textContent = "Uploaded documents";
      card.appendChild(docsTitle);
      var docs = request.clinician_request_documents || [];
      if(!docs.length){
        createClinicianReviewText(card,"p","No document metadata was attached to this request.");
      }else{
        docs.forEach(function(doc){
          var row = document.createElement("div");
          row.className = "clinician-doc-row";
          var label = document.createElement("span");
          label.textContent = doc.document_type.replace(/_/g," ") + " · " + doc.original_name +
            " · " + Math.max(1,Math.round((doc.size_bytes || 0)/1024)) + " KB";
          row.appendChild(label);
          var download = document.createElement("button");
          download.type = "button";
          download.className = "btn btn-outline";
          download.textContent = "Download";
          download.addEventListener("click",async function(){
            download.disabled = true;
            try{
              var signed = await supabaseClient.storage.from(CLINICIAN_APPLICATION_BUCKET)
                .createSignedUrl(doc.storage_path,300,{download:doc.original_name || true});
              if(signed.error) throw signed.error;
              var url = signed.data && signed.data.signedUrl;
              if(!url) throw new Error("Could not create a private download link.");
              var link = document.createElement("a");
              link.href = url;
              link.download = doc.original_name || "clinician-document";
              link.rel = "noopener";
              document.body.appendChild(link);
              link.click();
              link.remove();
            }catch(error){ toast(authErrorMessage(error),true); }
            finally{ download.disabled = false; }
          });
          row.appendChild(download);
          card.appendChild(row);
        });
      }
      if(request.status === "pending"){
        var reviewNote = document.createElement("textarea");
        reviewNote.rows = 2;
        reviewNote.maxLength = 2000;
        reviewNote.placeholder = "Review note (required when rejecting; optional when approving)";
        reviewNote.style.width = "100%";
        reviewNote.style.marginTop = "12px";
        card.appendChild(reviewNote);
        var actions = document.createElement("div");
        actions.className = "clinician-review-actions";
        var approve = document.createElement("button");
        approve.type = "button"; approve.className = "btn btn-primary"; approve.textContent = "Accept";
        var reject = document.createElement("button");
        reject.type = "button"; reject.className = "btn btn-outline"; reject.textContent = "Reject";
        approve.addEventListener("click",function(){ reviewClinicianRequest(request.id,"approved",reviewNote.value,card,approve,reject);});
        reject.addEventListener("click",function(){ reviewClinicianRequest(request.id,"rejected",reviewNote.value,card,approve,reject);});
        actions.appendChild(approve); actions.appendChild(reject); card.appendChild(actions);
      }
      pane.appendChild(card);
    }
    ["pending","approved","rejected"].forEach(function(key){
      var items = groups[key].items;
      if(!items.length) appendEmpty(panes[key],"No " + key + " clinician applications.");
      items.forEach(function(request){renderRequest(request,panes[key]);});
    });
    if(approvals.length){
      var heading = createClinicianReviewText(panes.approved,"h3","Active clinician approvals");
      heading.style.marginTop = "18px";
      approvals.forEach(function(item){
        var card = document.createElement("div");
        card.className = "clinician-review-card";
        var title = document.createElement("h3");
        title.textContent = (item.role === "doctor" ? "Doctor" : "Paramedic") + " · " + (item.email || item.user_id);
        card.appendChild(title);
        var meta = document.createElement("div");
        meta.className = "clinician-review-meta";
        meta.textContent = "Account ID: " + item.user_id +
          "\\nLicense / reference: " + (item.license_reference || "—") +
          "\\nApproved: " + (item.verified_at ? new Date(item.verified_at).toLocaleString() : "—") +
          "\\nVerified by: " + (item.verified_by || "—");
        card.appendChild(meta);
        panes.approved.appendChild(card);
      });
    }
    selectAdminTab("pending");
  }

  async function reviewClinicianRequest(requestId, decision, note, card, approveButton, rejectButton){
    if(decision === "rejected" && String(note || "").trim().length < 5){
      toast("Enter a rejection reason of at least five characters.",true);
      return;
    }
    approveButton.disabled = true; rejectButton.disabled = true;
    try{
      var result = await supabaseClient.rpc("review_clinician_account_request",{
        p_request_id:requestId,
        p_decision:decision,
        p_decision_note:String(note || "").trim()
      });
      if(result.error) throw result.error;
      card.remove();
      toast(decision === "approved"
        ? "Application approved. The requested clinician role is now active."
        : "Application rejected and the reason was recorded.");
      if(!$("clinicianAdminRequestList").children.length){
        createClinicianReviewText($("clinicianAdminRequestList"),"div","There are no pending clinician applications.");
      }
    }catch(error){
      toast(authErrorMessage(error),true);
      approveButton.disabled = false; rejectButton.disabled = false;
    }
  }

  async function openClinicianAdminPage(){
    if(!AUTH_USER || !supabaseClient){ toast("Please sign in first.",true); show("login"); return; }
    var ready = await ensureAccountMfa();
    if(!ready) return;
    try{
      await loadClinicianAdminRequests();
      show("clinician-admin");
    }catch(error){ toast(authErrorMessage(error),true); }
  }

'''
insert_anchor = '  $("switchAuthBtn").addEventListener'
if "async function loadMyClinicianApplication()" not in page:
    if page.count(insert_anchor) != 1:
        raise SystemExit("Could not locate the app event-handler insertion point.")
    page = page.replace(insert_anchor, functions + "\n" + insert_anchor, 1)

# Resume the admin shortcut after every authenticated entry; the RPC remains authoritative.
complete_pattern = r'(function completeAuthenticatedEntry\(\)\{.*?show\("home"\);)'
if "refreshClinicianAdminAccess();" not in page:
    page, n = re.subn(
        complete_pattern,
        lambda m: m.group(1) + '\n    refreshClinicianAdminAccess();',
        page,
        count=1,
        flags=re.S
    )
    if n != 1:
        raise SystemExit("Could not add admin shortcut refresh after authenticated entry.")

# Add explicit UI handlers after authentication is initialized.
handlers = r'''  $("goClinicianRequest").addEventListener("click", openClinicianRequestPage);
  $("goMedicalProfessional").addEventListener("click", openMedicalProfessionalPage);
  $("goClinicianAdmin").addEventListener("click", openClinicianAdminPage);
  $("clinicianRequestedRole").addEventListener("change", setClinicianRequestRoleFields);
  ["clinicianIdentityFile","clinicianDoctorLicenseFile","clinicianParamedicQualificationFile","clinicianOtherDocumentFile"].forEach(bindClinicianFilePicker);
  $("submitClinicianRequestBtn").addEventListener("click", submitClinicianAccountRequest);
  $("closeClinicianPreview").addEventListener("click", function(){ $("clinicianDocumentPreview").style.display = "none"; });
  $("clinicianDocumentPreview").addEventListener("click",function(event){
    if(event.target === $("clinicianDocumentPreview")) $("clinicianDocumentPreview").style.display = "none";
  });
'''
if '$("goClinicianRequest").addEventListener' not in page:
    page = page.replace(insert_anchor, handlers + insert_anchor, 1)

# Include explicit page back targets in the shared back-navigation object.
# Keep the approved-only professional portal card synchronized with auth and role state.
if "function refreshMedicalProfessionalVisibility()" in page and "medicalProfessionalHomeVisibilityHook" not in page:
    hook = r'''
  // Refresh the approved-only home card whenever the app returns to Home.
  // The database RPC requires AAL2 and returns a role only for active approvals.
  if(typeof show === "function"){
    var originalMunqidhShow = show;
    show = function(screenName){
      var result = originalMunqidhShow.apply(this, arguments);
      if(screenName === "home"){
        if($("goMedicalProfessional")) $("goMedicalProfessional").style.display = "none";
        hideLegacyMedicalProfessionalCard();
        setTimeout(function(){
          hideLegacyMedicalProfessionalCard();
          refreshMedicalProfessionalVisibility();
        }, 0);
      }
      return result;
    };
  }
  if(supabaseClient && supabaseClient.auth && typeof supabaseClient.auth.onAuthStateChange === "function"){
    var lastAdminSessionUserId = AUTH_USER && AUTH_USER.id ? AUTH_USER.id : null;
    supabaseClient.auth.onAuthStateChange(function(event, session){
      var nextUserId = session && session.user ? session.user.id : null;
      if(!nextUserId){
        lastAdminSessionUserId = null;
        munqidhAdminAccess = false;
        if($("goClinicianAdmin")) $("goClinicianAdmin").style.display = "none";
        if($("goMedicalProfessional")) $("goMedicalProfessional").style.display = "none";
        return;
      }
      if(lastAdminSessionUserId && lastAdminSessionUserId !== nextUserId){
        // A different account signed in: clear previous account's admin visibility.
        munqidhAdminAccess = false;
        if($("goClinicianAdmin")) $("goClinicianAdmin").style.display = "none";
      }
      lastAdminSessionUserId = nextUserId;
      if($("goMedicalProfessional")) $("goMedicalProfessional").style.display = "none";
      setTimeout(function(){
        refreshClinicianAdminAccess();
        refreshMedicalProfessionalVisibility();
      }, 0);
    });
  }
  // Remove the old unrestricted card on initial render and any later re-render.
  hideLegacyMedicalProfessionalCard();
  if(typeof MutationObserver !== "undefined" && document.body){
    var legacyMedicalProfessionalObserver = new MutationObserver(function(){
      hideLegacyMedicalProfessionalCard();
    });
    legacyMedicalProfessionalObserver.observe(document.body,{childList:true,subtree:true});
  }
  // Handles an already-restored session when this patch is initialized.
  if(AUTH_USER) setTimeout(function(){
    hideLegacyMedicalProfessionalCard();
    refreshMedicalProfessionalVisibility();
  }, 0);
'''
    if "medicalProfessionalHomeVisibilityHook" not in page:
        hook = hook.replace("// Refresh the approved-only home card", "// medicalProfessionalHomeVisibilityHook: refresh approved-only card")
        anchor = '  $("goClinicianRequest").addEventListener("click", openClinicianRequestPage);'
        if page.count(anchor) != 1:
            raise SystemExit("Could not locate clinician home-button handlers for role visibility hook.")
        page = page.replace(anchor, hook + "\n" + anchor, 1)

if 'clinician-admin":"home"' not in page:
    page, n = re.subn(
        back_pattern,
        lambda m: 'var backTarget = {' + m.group(1).rstrip() + ', "clinician-request":"home", "clinician-admin":"home"};',
        page,
        count=1
    )
    if n != 1:
        raise SystemExit("Could not add clinician pages to back navigation.")

# Reset admin state on sign-out / clearing sensitive app state.
clear_anchor = "munqidhAdminAccess = false;"
if "currentClinicianApplicationId = null;" not in page:
    raise SystemExit("Clinician application state initialization is missing.")
# Existing clearSensitiveViewState is extended without duplicating account data.
clear_pattern = r'(function clearSensitiveViewState\(\)\{)'
if "currentClinicianApplicationId = null;" in page and "clearSensitiveViewState() {\n    currentClinicianApplicationId" not in page:
    page, n = re.subn(
        clear_pattern,
        lambda match: match.group(1) + """
    currentClinicianApplicationId = null;
    currentClinicianApplication = null;
    munqidhAdminAccess = false;
    if($("goClinicianAdmin")) $("goClinicianAdmin").style.display = "none";
    if($("goMedicalProfessional")) $("goMedicalProfessional").style.display = "none";
""",
        page,
        count=1
    )
    if n != 1:
        raise SystemExit("Could not reset clinician-application state on sign-out.")

# Keep the new surfaces tied to the existing AAL2 login and server-side policies.
checks = [
    'id="goClinicianRequest"',
    'id="goMedicalProfessional"',
    'id="goClinicianAdmin"',
    'id="screen-clinician-request"',
    'id="screen-clinician-admin"',
    'id="clinicianIdentityFile"',
    'id="clinicianDoctorLicenseFile"',
    'id="clinicianParamedicQualificationFile"',
    'is_munqidh_admin',
    'submit_my_clinician_request',
    'review_clinician_account_request',
    'createSignedUrl(doc.storage_path, 300)',
    'clinician-applications',
    'async function loadClinicianAdminRequests()',
    'async function loadMyClinicianApplication()',
    'goClinicianRequest").addEventListener',
    'goMedicalProfessional").addEventListener',
    'get_my_clinician_role',
]
for check in checks:
    if check not in page:
        raise SystemExit("Clinician application UI validation failed: missing " + check)

# Increment the Android version for this feature release.
gradle = GRADLE.read_text(encoding="utf-8")
gradle, code_count = re.subn(r"versionCode\s+\d+", "versionCode 26", gradle, count=1)
gradle, name_count = re.subn(r'versionName\s+"[^"]+"', 'versionName "2.15"', gradle, count=1)
if code_count != 1 or name_count != 1:
    raise SystemExit("Could not set Munqidh versionCode 26 / versionName 2.15.")

HTML.write_text(page, encoding="utf-8")
GRADLE.write_text(gradle, encoding="utf-8")
print("Munqidh v2.15 clinician-application pages installed.")
print("All authenticated account types can submit Doctor or Paramedic requests.")
print("Applicants upload private identity and role-specific credential files.")
print("Administrator review UI is hidden unless is_munqidh_admin() returns true at AAL2.")
print("Accepting a request activates the existing clinician_approvals role; rejecting records a reason.")
