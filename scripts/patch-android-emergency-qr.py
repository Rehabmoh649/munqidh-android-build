from pathlib import Path
import re

PROJECT = Path("extracted/munqidh-android")
APP = PROJECT / "app"
HTML = APP / "src/main/assets/index.html"
GRADLE = APP / "build.gradle"
page = HTML.read_text(encoding="utf-8")
gradle = GRADLE.read_text(encoding="utf-8")

def once(src, old, new, label):
    count = src.count(old)
    if count != 1:
        raise SystemExit(f"{label}: expected exactly one match, found {count}")
    return src.replace(old, new, 1)

# Print only the Emergency QR card; the native PrintManager opens Android's
# print dialog so the patient/caregiver can print it or save it as a PDF.
print_css = """
@media print {
  html, body { background:#fff !important; color:#111 !important; height:auto !important; overflow:visible !important; }
  body * { visibility:hidden !important; }
  #screen-pass, #screen-pass * { visibility:visible !important; }
  .screen:not(#screen-pass) { display:none !important; }
  #screen-pass { display:block !important; position:static !important; width:100% !important; height:auto !important; overflow:visible !important; padding:0 !important; }
  #screen-pass > *:not(#emergencyQrCard) { display:none !important; }
  #emergencyQrCard { display:block !important; width:100% !important; max-width:620px !important; margin:32px auto !important; padding:28px !important; border:2px solid #0D7377 !important; border-radius:16px !important; background:#fff !important; color:#111 !important; box-shadow:none !important; page-break-inside:avoid !important; }
  #emergencyQrCard h2, #emergencyQrCard p, #emergencyQrCard .emergency-qr-print-label { color:#111 !important; }
  #emergencyQrBox { width:245px !important; height:245px !important; margin:12px auto !important; background:#fff !important; }
  #emergencyQrBox svg { width:100% !important; height:100% !important; }
  #emergencyQrCaption { color:#222 !important; }
  .emergency-qr-actions { display:none !important; }
  .emergency-qr-security-note { display:block !important; color:#333 !important; }
}
.emergency-qr-card { margin-top:18px; border:1px solid rgba(13,115,119,.28); }
.emergency-qr-card h2 { margin:0 0 8px; color:var(--ink); font-size:18px; }
.emergency-qr-card p { margin:0; color:var(--ink-soft); font-size:13px; line-height:1.55; }
.emergency-qr-card .qr-wrap { margin:15px auto 8px; }
.emergency-qr-card .qr-box { width:210px; height:210px; background:#fff; padding:8px; margin:auto; }
#emergencyQrCaption { margin-top:10px; text-align:center; color:var(--teal-deep); font-size:12px; line-height:1.5; }
.emergency-qr-actions { display:grid; gap:9px; margin-top:14px; }
.emergency-qr-security-note { margin-top:12px !important; font-size:11px !important; }
.emergency-qr-print-label { font-size:20px; font-weight:800; text-align:center; margin-bottom:8px; color:#07595E; }
"""
page = once(page, "</style>", print_css + "\n</style>", "Emergency QR print styles")

emergency_card = """      <div class="card emergency-qr-card" id="emergencyQrCard">
        <div class="emergency-qr-print-label">MUNQIDH · EMERGENCY MEDICAL CARD</div>
        <h2>Emergency QR for bracelet or wallet</h2>
        <p>Generate this card once, print it, and keep it with the patient. In an emergency, the responder scans this code using their own approved Munqidh phone. The patient's phone does not need to be opened.</p>
        <div class="qr-wrap">
          <div class="qr-box" id="emergencyQrBox" role="img" aria-label="Private emergency QR card"></div>
        </div>
        <div id="emergencyQrCaption">No emergency card has been created yet.</div>
        <div class="emergency-qr-actions">
          <button class="btn btn-primary" id="createEmergencyQrBtn" type="button">Create / Replace Emergency QR</button>
          <button class="btn btn-outline" id="printEmergencyQrBtn" type="button" style="display:none">Print or Save Emergency Card</button>
          <button class="btn btn-ghost" id="revokeEmergencyQrBtn" type="button" style="display:none">Revoke Lost or Old Card</button>
        </div>
        <p class="emergency-qr-security-note">The QR contains no medical details. It is reusable until revoked or replaced. Only approved doctors and paramedics with an AAL2-verified Munqidh session can view the limited emergency summary. Every successful authorized access is recorded.</p>
      </div>

"""
page = once(
    page,
    '      <div class="card id-card" style="margin-top:16px">',
    emergency_card + '      <div class="card id-card" style="margin-top:16px">',
    "Emergency QR card panel"
)
page = page.replace(
    '<p class="screen-sub">Show this pass to responders and clinicians.</p>',
    '<p class="screen-sub">The temporary QR is for one-time use. For an unconscious patient, use the printed Emergency QR card below; no one needs to unlock the patient&#39;s phone.</p>',
    1
)

# Maintain the patient's Emergency QR secret only in Android's encrypted local storage.
state_anchor = '  var currentClinicianRole = null; // assigned and verified by the database\n'
if state_anchor not in page:
    raise SystemExit("Could not locate the database-assigned clinician role state")
page = once(page, state_anchor, state_anchor + '  var currentEmergencyAccess = false; // emergency summary is always read-only\n', "emergency view state")
page = once(
    page,
    'currentAccessSession = null; currentDoctorRecord = null; currentClinicianRole = null;',
    'currentAccessSession = null; currentDoctorRecord = null; currentClinicianRole = null; currentEmergencyAccess = false;',
    "clear emergency access state"
)

page = once(
    page,
    '      $("qrCaption").textContent = "Could not create a secure QR. Check your connection and try again.";\n      toast(authErrorMessage(error), true);\n    }\n  }\n\n  function renderMedCard(el, rec){',
    '      $("qrCaption").textContent = "Could not create a secure QR. Check your connection and try again.";\n      toast(authErrorMessage(error), true);\n    }\n    renderEmergencyQrCard(rec);\n  }\n\n  function renderMedCard(el, rec){',
    "render persistent QR on patient pass"
)

# Add owner-only generation, encrypted persistence, rotation, and revocation.
emergency_functions = r"""
  function emergencyQrStorageKey(rec){
    if(!rec || !rec._patientUuid) throw new Error("Patient profile is not available.");
    return "munqidh-emergency-qr-v1-" + rec._patientUuid;
  }

  function renderEmergencyQrCard(rec){
    var box = $("emergencyQrBox");
    var caption = $("emergencyQrCaption");
    var createButton = $("createEmergencyQrBtn");
    var printButton = $("printEmergencyQrBtn");
    var revokeButton = $("revokeEmergencyQrBtn");
    if(!box || !caption) return;
    box.innerHTML = "";
    if(!hasNativeSecureStorage()){
      caption.textContent = "Create and store this card in the installed Android app so its secret is protected by Android Keystore.";
      if(createButton) createButton.disabled = true;
      if(printButton) printButton.style.display = "none";
      if(revokeButton){ revokeButton.style.display = ""; revokeButton.textContent = "Revoke any active Emergency QR"; }
      return;
    }
    var token = nativeSecureGet(emergencyQrStorageKey(rec));
    if(!token){
      caption.textContent = "No persistent Emergency QR is stored on this phone yet.";
      if(createButton){ createButton.disabled = false; createButton.textContent = "Create Emergency QR"; }
      if(printButton) printButton.style.display = "none";
      if(revokeButton){ revokeButton.style.display = ""; revokeButton.textContent = "Revoke any active Emergency QR"; }
      return;
    }
    var qr = qrcode(0, "M");
    qr.addData("MUNQIDH|E|1|" + token);
    qr.make();
    box.innerHTML = qr.createSvgTag({cellSize:4, margin:0, scalable:true});
    caption.textContent = "Reusable Emergency QR · active until you revoke or replace it";
    if(createButton){ createButton.disabled = false; createButton.textContent = "Replace Emergency QR (old card stops working)"; }
    if(printButton) printButton.style.display = "";
    if(revokeButton){ revokeButton.style.display = ""; revokeButton.textContent = "Revoke Lost or Existing Card"; }
  }

  async function createOrReplaceEmergencyQrCard(){
    if(!AUTH_USER || !supabaseClient) throw new Error("Sign in to manage your Emergency QR card.");
    if(!hasNativeSecureStorage()) throw new Error("Emergency QR cards require encrypted Android storage.");
    var db = await storeLoad();
    var rec = db[myId];
    if(!rec || !rec._patientUuid) throw new Error("Create your patient profile first.");
    var key = emergencyQrStorageKey(rec);
    var previousToken = nativeSecureGet(key);
    var token = createQrSecret();

    // Store first so the app never revokes the previous printed card without
    // being able to retain the newly issued replacement secret.
    if(!nativeSecureSet(key, token)) throw new Error("Could not securely store the Emergency QR. The previous card is unchanged.");
    try{
      var result = await supabaseClient.rpc("create_my_emergency_qr_token", {p_token:token});
      if(result.error) throw result.error;
      renderEmergencyQrCard(rec);
      toast("Emergency QR created. Print it and attach it to the bracelet or wallet. Previous cards are revoked.");
    }catch(error){
      if(previousToken) nativeSecureSet(key, previousToken);
      else nativeSecureDel(key);
      throw error;
    }
  }

  async function revokeEmergencyQrCard(){
    if(!AUTH_USER || !supabaseClient) throw new Error("Sign in to revoke the Emergency QR card.");
    var result = await supabaseClient.rpc("revoke_my_emergency_qr_token");
    if(result.error) throw result.error;
    var db = await storeLoad();
    var rec = db[myId];
    if(rec && hasNativeSecureStorage()) nativeSecureDel(emergencyQrStorageKey(rec));
    if(rec) renderEmergencyQrCard(rec);
    toast("Emergency QR card revoked. Old printed copies will no longer open patient data.");
  }

"""
page = once(page, '  function renderMedCard(el, rec){', emergency_functions + '  function renderMedCard(el, rec){', "Emergency QR functions")
# Distinguish emergency cards from temporary one-time QR tokens.
parse_old = """  function parseQrToken(value){
    var raw = String(value || "").trim();
    if(raw.indexOf("MUNQIDH|2|") === 0) raw = raw.substring("MUNQIDH|2|".length);
    if(raw.length < 40 || raw.length > 200 || !/^[A-Za-z0-9_-]+$/.test(raw)) return "";
    return raw;
  }
"""
parse_new = """  function parseQrToken(value){
    var raw = String(value || "").trim();
    if(raw.indexOf("MUNQIDH|E|1|") === 0) raw = raw.substring("MUNQIDH|E|1|".length);
    else if(raw.indexOf("MUNQIDH|2|") === 0) raw = raw.substring("MUNQIDH|2|".length);
    if(raw.length < 40 || raw.length > 200 || !/^[A-Za-z0-9_-]+$/.test(raw)) return "";
    return raw;
  }
"""
page = once(page, parse_old, parse_new, "Emergency QR token parser")

page = once(
    page,
    '    var token = parseQrToken(raw);\n',
    '    var token = parseQrToken(raw);\n    var isEmergencyQr = String(raw || "").trim().indexOf("MUNQIDH|E|1|") === 0;\n',
    "emergency QR type detection"
)
page = once(
    page,
    '      var response = await supabaseClient.rpc("resolve_patient_qr_token", {p_token:token});',
    '      var response = await supabaseClient.rpc(isEmergencyQr ? "resolve_emergency_qr_token" : "resolve_patient_qr_token", {p_token:token});',
    "select secure emergency resolver"
)
page = once(
    page,
    '      if((role !== "doctor" && role !== "paramedic") || !patient.id || (role === "doctor" && !payload.access_session_id))\n        throw new Error("No patient access was granted.");',
    '      if((role !== "doctor" && role !== "paramedic") || !patient.id || (isEmergencyQr && payload.access_type !== "emergency_read_only") || (!isEmergencyQr && role === "doctor" && !payload.access_session_id))\n        throw new Error("No patient access was granted.");',
    "emergency response validation"
)
page = once(
    page,
    '      currentAccessSession = payload.access_session_id || null;',
    '      currentEmergencyAccess = isEmergencyQr;\n      currentAccessSession = isEmergencyQr ? null : (payload.access_session_id || null);',
    "read-only emergency access session"
)
page = once(
    page,
    '      clinicalAccessTimer = setTimeout(function(){',
    '      clinicalAccessTimer = setTimeout(function(){',
    "clinical access timeout anchor"
)
page = once(
    page,
    '        currentAccessSession = null; currentDoctorRecord = null; currentId = null;',
    '        currentAccessSession = null; currentDoctorRecord = null; currentId = null; currentEmergencyAccess = false;',
    "clear emergency view on timeout"
)
page = once(
    page,
    '      }, 10 * 60 * 1000);',
    '      }, isEmergencyQr ? (5 * 60 * 1000) : (10 * 60 * 1000));',
    "emergency display timeout"
)
page = once(
    page,
    '      $("pMeta").textContent = role === "doctor"\n        ? "Munqidh ID " + rec.munqidhId + " · Date of birth " + fmtDob(rec.dob)\n        : "Munqidh ID " + rec.munqidhId + " · Emergency view only";',
    '      $("pMeta").textContent = (!isEmergencyQr && role === "doctor")\n        ? "Munqidh ID " + rec.munqidhId + " · Date of birth " + fmtDob(rec.dob)\n        : "Munqidh ID " + rec.munqidhId + " · Emergency view only";',
    "do not show demographics in emergency view"
)
page = once(
    page,
    '      applyClinicianRole(role);\n      show("form");\n      toast("Patient QR verified. Access expires in 10 minutes.");',
    '''      applyClinicianRole(role);
      if(isEmergencyQr){
        $("clinicalViewTitle").textContent = "Emergency information · read only";
        $("clinicalViewSub").textContent = "Limited emergency summary. This view is automatically cleared after five minutes.";
        $("saveClinicalBtn").style.display = "none";
        ["inBlood","inAllergy","inChronic","inEcName","inEcPhone"].forEach(function(id){ $(id).disabled = true; });
      }
      show("form");
      toast(isEmergencyQr
        ? "Emergency QR verified. Only the emergency summary is shown; access closes in five minutes."
        : "Patient QR verified. Clinical access expires in ten minutes.");''',
    "emergency read-only interface"
)

# The UI is only a convenience; the server-side resolver is the actual authorization boundary.
page = once(
    page,
    '    if(currentClinicianRole !== "doctor") { toast("Only approved doctors can update clinical records.", true); return; }',
    '    if(currentEmergencyAccess) { toast("Emergency QR access is read-only. Scan a doctor-authorized temporary QR for clinical editing.", true); return; }\n    if(currentClinicianRole !== "doctor") { toast("Only approved doctors can update clinical records.", true); return; }',
    "block emergency edits"
)

# Print and owner management buttons.
page = once(
    page,
    '  $("lookupBtn").addEventListener("click", verifyAndOpenPatientQr);',
    '''  $("createEmergencyQrBtn").addEventListener("click", async function(){
    var button = this; button.disabled = true;
    try{ await createOrReplaceEmergencyQrCard(); }
    catch(error){ toast(authErrorMessage(error), true); }
    finally{ button.disabled = false; }
  });
  $("revokeEmergencyQrBtn").addEventListener("click", async function(){
    var button = this; button.disabled = true;
    try{ await revokeEmergencyQrCard(); }
    catch(error){ toast(authErrorMessage(error), true); }
    finally{ button.disabled = false; }
  });
  $("printEmergencyQrBtn").addEventListener("click", function(){
    if(!nativeSecureGet || !hasNativeSecureStorage()){
      toast("Open this card in the installed Munqidh Android app to print it.", true);
      return;
    }
    if(window.AndroidSecurity && typeof window.AndroidSecurity.printEmergencyQrCard === "function"){
      window.AndroidSecurity.printEmergencyQrCard();
    }else if(window.print){
      window.print();
    }else{
      toast("Printing is not supported on this device.", true);
    }
  });

  $("lookupBtn").addEventListener("click", verifyAndOpenPatientQr);''',
    "Emergency QR management and print handlers"
)

# Explain both QR types in the responder interface.
page = page.replace(
    "Use the camera to scan the patient's one-time Munqidh QR code",
    "Scan the patient's Emergency QR from a bracelet/card, or a temporary Munqidh QR",
)
page = page.replace(
    "Open camera and scan patient QR",
    "Scan Emergency Card / Patient QR",
)
page = page.replace(
    "Each QR token expires after five minutes and can be redeemed once. Clinical edits expire after ten minutes.",
    "Emergency QR cards can be reused until revoked; each scan is logged. Temporary patient QR tokens expire after five minutes and can be used once. Emergency summaries are read-only and close after five minutes.",
)
page = page.replace(
    "Only approved doctors and paramedics with two-factor verification can scan Emergency QR cards or temporary patient QR tokens.",
    "Only approved doctors and paramedics with two-factor verification can scan Emergency QR cards or temporary patient QR tokens.",
)
page = page.replace(
    "MUNQIDH|2|temporary-token",
    "Scan Emergency Card or temporary QR",
)

# Make the release identifier unique for this feature set.
gradle, code_count = re.subn(r'versionCode\s+\d+', 'versionCode 15', gradle, count=1)
gradle, name_count = re.subn(r'versionName\s+"[^"]+"', 'versionName "2.4"', gradle, count=1)
if code_count != 1 or name_count != 1:
    raise SystemExit("Could not set version 2.4 (versionCode 15)")

assert 'MUNQIDH|E|1|' in page
assert 'resolve_emergency_qr_token' in page
assert 'create_my_emergency_qr_token' in page
assert 'revoke_my_emergency_qr_token' in page
assert 'printEmergencyQrCard' in page
assert 'currentEmergencyAccess' in page
HTML.write_text(page, encoding="utf-8")
GRADLE.write_text(gradle, encoding="utf-8")
print("Added reusable, revocable Emergency QR cards for bracelets and wallets.")
print("Patient QR secrets are stored only in Android encrypted storage; only SHA-256 hashes are stored server-side.")
print("Emergency scans use an AAL2 + approved doctor/paramedic resolver, return read-only emergency fields, and are audited.")
print("Added native print/PDF workflow and updated app version to 2.4 (versionCode 15).")
