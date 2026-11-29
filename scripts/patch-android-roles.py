from pathlib import Path

PROJECT = Path("extracted/munqidh-android")
HTML = PROJECT / "app/src/main/assets/index.html"
page = HTML.read_text(encoding="utf-8")

if ".staff-role-chip" not in page:
    anchor = "  .role-icon.doctor{background:#FDECEC;color:var(--coral)}"
    css = anchor + """
  .staff-role-chip{
    display:inline-flex;align-items:center;gap:7px;
    margin:2px 0 10px;padding:6px 11px;border-radius:999px;
    font-size:12px;font-weight:750;letter-spacing:.2px;
    border:1px solid transparent;
  }
  .staff-role-chip.doctor{background:#FDECEC;color:#A83232;border-color:#F4CACA}
  .staff-role-chip.paramedic{background:#E4F5F2;color:#11665F;border-color:#B9E2DB}
  @media (prefers-color-scheme: dark){
    .staff-role-chip.doctor{background:#512D30;color:#FFD9D9;border-color:#754246}
    .staff-role-chip.paramedic{background:#164A47;color:#C9F6EE;border-color:#286D66}
  }"""
    if page.count(anchor) != 1:
        raise SystemExit("Could not locate the role icon CSS insertion point")
    page = page.replace(anchor, css, 1)

page = page.replace(
    "Scan a patient's QR and update their verified clinical record.",
    "Doctors can update records. Paramedics can view emergency information only.",
    1,
)

old_scan = '''      <h1 class="screen-title">Doctor portal</h1>
      <p class="screen-sub">Only approved clinician accounts can redeem a patient's temporary QR access token.</p>'''
new_scan = '''      <div class="staff-role-chip paramedic" id="scanRoleChip">Medical staff access</div>
      <h1 class="screen-title" id="scanPortalTitle">Medical staff portal</h1>
      <p class="screen-sub" id="scanPortalSub">Your approved role determines which patient information you can access.</p>'''
if old_scan in page:
    page = page.replace(old_scan, new_scan, 1)
elif 'id="scanPortalTitle"' not in page:
    raise SystemExit("Could not locate the clinician scan-page heading")

old_form = '''      <h1 class="screen-title">Clinical update</h1>
      <p class="screen-sub">Fill or revise the patient's verified medical fields.</p>'''
new_form = '''      <div class="staff-role-chip doctor" id="formRoleChip">Doctor</div>
      <h1 class="screen-title" id="clinicalViewTitle">Clinical update</h1>
      <p class="screen-sub" id="clinicalViewSub">Fill or revise the patient's verified medical fields.</p>'''
if old_form in page:
    page = page.replace(old_form, new_form, 1)
elif 'id="clinicalViewTitle"' not in page:
    raise SystemExit("Could not locate the clinical form heading")

state_anchor = '''  var currentDoctorRecord = null;
  var myId = null;           // the authenticated user's Munqidh ID'''
state_new = '''  var currentDoctorRecord = null;
  var currentClinicianRole = null; // assigned and verified by the database
  var myId = null;           // the authenticated user's Munqidh ID'''
if state_anchor in page:
    page = page.replace(state_anchor, state_new, 1)
elif "var currentClinicianRole = null;" not in page:
    raise SystemExit("Could not locate clinician state declarations")

helper_anchor = '''  function clearSensitiveViewState(){'''
helpers = '''  function applyClinicianRole(role){
    if(role !== "doctor" && role !== "paramedic") throw new Error("This account has no valid clinician role.");
    currentClinicianRole = role;
    var isDoctor = role === "doctor";
    var label = isDoctor ? "Doctor" : "Paramedic";
    var scanChip = $("scanRoleChip");
    var formChip = $("formRoleChip");
    [scanChip, formChip].forEach(function(chip){
      if(!chip) return;
      chip.textContent = label + (isDoctor ? " · EDIT ACCESS" : " · VIEW ONLY");
      chip.classList.toggle("doctor", isDoctor);
      chip.classList.toggle("paramedic", !isDoctor);
    });
    if($("scanPortalTitle")) $("scanPortalTitle").textContent = isDoctor ? "Doctor portal" : "Paramedic portal";
    if($("scanPortalSub")) $("scanPortalSub").textContent = isDoctor
      ? "Scan a patient's one-time QR to view and update their clinical record."
      : "Scan a patient's one-time QR to view emergency information only. Editing is not permitted.";
    if($("clinicalViewTitle")) $("clinicalViewTitle").textContent = isDoctor ? "Clinical update" : "Emergency information";
    if($("clinicalViewSub")) $("clinicalViewSub").textContent = isDoctor
      ? "Review or revise the patient's verified medical fields."
      : "Read-only emergency details. Patient identity details are limited for paramedic access.";
    if($("saveClinicalBtn")) $("saveClinicalBtn").style.display = isDoctor ? "" : "none";
    ["inBlood","inAllergy","inChronic","inEcName","inEcPhone"].forEach(function(id){
      var field = $(id); if(field) field.disabled = !isDoctor;
    });
  }

  async function loadMyClinicianRole(){
    var response = await supabaseClient.rpc("get_my_clinician_role");
    if(response.error) throw response.error;
    var role = String(response.data || "").toLowerCase();
    if(role !== "doctor" && role !== "paramedic"){
      throw new Error("This account is not assigned an active Doctor or Paramedic role. Contact the Munqidh administrator.");
    }
    applyClinicianRole(role);
    return role;
  }

  function clearSensitiveViewState(){'''
if helper_anchor in page:
    page = page.replace(helper_anchor, helpers, 1)
elif "function loadMyClinicianRole()" not in page:
    raise SystemExit("Could not insert clinician role helpers")

page = page.replace(
    "myId = null; currentId = null; currentAccessSession = null; currentDoctorRecord = null;",
    "myId = null; currentId = null; currentAccessSession = null; currentDoctorRecord = null; currentClinicianRole = null;",
    1,
)

old_qr = '''      var clinical = payload.clinical || {};
      if(!payload.access_session_id || !patient.id) throw new Error("No patient access was granted.");
      currentId = patient.id;
      currentAccessSession = payload.access_session_id;'''
new_qr = '''      var clinical = payload.clinical || {};
      var role = String(payload.clinician_role || "").toLowerCase();
      if((role !== "doctor" && role !== "paramedic") || !patient.id || (role === "doctor" && !payload.access_session_id))
        throw new Error("No patient access was granted.");
      applyClinicianRole(role);
      currentId = patient.id;
      currentAccessSession = payload.access_session_id || null;'''
if old_qr not in page:
    raise SystemExit("Could not find secure QR response handling")
page = page.replace(old_qr, new_qr, 1)

old_record = '''        _patientUuid:patient.id, munqidhId:patient.munqidh_id, fullName:patient.full_name,
        nationalId:patient.national_id, dob:patient.date_of_birth,'''
new_record = '''        _patientUuid:patient.id, clinicianRole:role, munqidhId:patient.munqidh_id, fullName:patient.full_name,
        nationalId:patient.national_id || null, dob:patient.date_of_birth || null,'''
if old_record not in page:
    raise SystemExit("Could not find patient data mapping")
page = page.replace(old_record, new_record, 1)

old_meta = '''      $("pMeta").textContent = "Munqidh ID " + rec.munqidhId + " · Date of birth " + fmtDob(rec.dob);'''
new_meta = '''      $("pMeta").textContent = role === "doctor"
        ? "Munqidh ID " + rec.munqidhId + " · Date of birth " + fmtDob(rec.dob)
        : "Munqidh ID " + rec.munqidhId + " · Emergency view only";'''
if old_meta not in page:
    raise SystemExit("Could not find patient metadata display")
page = page.replace(old_meta, new_meta, 1)

old_show = '''      $("inLookup").value = ""; $("f-lookup").classList.remove("invalid");
      show("form");'''
new_show = '''      $("inLookup").value = ""; $("f-lookup").classList.remove("invalid");
      applyClinicianRole(role);
      show("form");'''
if old_show not in page:
    raise SystemExit("Could not find transition to clinical record")
page = page.replace(old_show, new_show, 1)

old_entry = '''      var ready = await ensureAccountMfa();
      if(!ready) return;
      // Opening the scanner does not grant access. The server-side
      // resolve_patient_qr_token RPC checks active clinician approval,
      // AAL2 and the one-time QR token before returning any patient data.
      show("scan");'''
new_entry = '''      var ready = await ensureAccountMfa();
      if(!ready) return;
      // Fetch the role assigned by an administrator; the user cannot choose it.
      await loadMyClinicianRole();
      // QR redemption independently checks the current database role and one-time token.
      show("scan");'''
if old_entry not in page:
    raise SystemExit("Could not find clinician portal entry handler")
page = page.replace(old_entry, new_entry, 1)

old_save = '''  $("saveClinicalBtn").addEventListener("click", async function(){
    var blood = $("inBlood").value;'''
new_save = '''  $("saveClinicalBtn").addEventListener("click", async function(){
    if(currentClinicianRole !== "doctor") { toast("Only approved doctors can update clinical records.", true); return; }
    var blood = $("inBlood").value;'''
if old_save not in page:
    raise SystemExit("Could not find clinical save handler")
page = page.replace(old_save, new_save, 1)

HTML.write_text(page, encoding="utf-8")
print("Doctor/paramedic role-aware UI installed.")
print("Doctor: scan, view and update. Paramedic: scan and view emergency information only.")
