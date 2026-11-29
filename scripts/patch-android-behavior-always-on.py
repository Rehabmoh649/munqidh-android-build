from pathlib import Path
import re

# Keep this patch deterministic across rebuilds; signing identity is restored by Actions cache.

PROJECT = Path("extracted/munqidh-android")
HTML = PROJECT / "app/src/main/assets/index.html"
page = HTML.read_text(encoding="utf-8")

# Always-on sign-in behavioral analysis: transparent notice, no opt-out control.
old_consent = '''      <label class="behavior-consent" for="behaviorConsent">
        <input type="checkbox" id="behaviorConsent">
        <span>
          <b>Enable behavioral sign-in protection</b>
          <small>Optional: compares typing rhythm and touch gestures. It never saves typed text or passwords. Patterns stay on this device; Android stores them encrypted.</small>
        </span>
      </label>'''
new_consent = '''      <div class="behavior-consent" role="note" aria-label="Always-on behavioral sign-in protection">
        <span class="behavior-lock-icon" aria-hidden="true">●</span>
        <span>
          <b>Behavioral sign-in protection is always on</b>
          <small>Typing and touch timing are analyzed locally on this device. Munqidh never saves the characters you type, password contents, or raw touch coordinates. The derived profile is encrypted on Android.</small>
        </span>
      </div>'''
if old_consent in page:
    page = page.replace(old_consent, new_consent, 1)
elif "Behavioral sign-in protection is always on" not in page:
    raise SystemExit("Could not locate login behavioral opt-in block")

old_actions = '''        <div class="behavior-actions">
          <button class="btn btn-ghost" id="behaviorToggleBtn" type="button">Enable protection</button>
          <button class="btn btn-outline" id="behaviorResetBtn" type="button">Reset profile</button>
        </div>
        <p class="behavior-footnote">Behavioral analysis is an optional secondary signal only. It is not proof of identity and never replaces your password or clinician approval.</p>'''
new_actions = '''        <p class="behavior-footnote">Always enabled as an additional risk signal. It does not replace your password, authenticator verification, or clinician approval, and it never blocks access by itself.</p>'''
if old_actions in page:
    page = page.replace(old_actions, new_actions, 1)
elif 'id="behaviorToggleBtn"' in page:
    raise SystemExit("Could not remove home behavioral opt-out controls")

page = page.replace("    var enabled = readConsent();", "    var enabled = true;", 1)
old_read = '''    function readConsent(){
      var value = "0";
      try{ value = window.localStorage.getItem(CONSENT_KEY) || "0"; }catch(e){}
      return value === "1";
    }
    function writeConsent(value){
      var text = value ? "1" : "0";
      try{ window.localStorage.setItem(CONSENT_KEY, text); }catch(e){}
    }'''
new_read = '''    function readConsent(){ return true; }
    function writeConsent(value){
      // Retain an always-on marker for forward compatibility; there is no opt-out.
      try{ window.localStorage.setItem(CONSENT_KEY, "1"); }catch(e){}
    }'''
if old_read in page:
    page = page.replace(old_read, new_read, 1)
elif "function readConsent(){ return true; }" not in page:
    raise SystemExit("Could not force behavioral protection to always-on")

old_set = '''    function setEnabled(value){
      enabled = !!value;
      writeConsent(enabled);
      if(!enabled){ capturing=false; capture=null; pendingSample=null; }
      else if(document.getElementById("screen-login") && document.getElementById("screen-login").classList.contains("active")) beginCapture();
      return enabled;
    }'''
new_set = '''    function setEnabled(value){
      // Compatibility shim for old saved UI code: this module cannot be disabled.
      enabled = true;
      writeConsent(true);
      if(document.getElementById("screen-login") && document.getElementById("screen-login").classList.contains("active")) beginCapture();
      return true;
    }'''
if old_set in page:
    page = page.replace(old_set, new_set, 1)
elif "Compatibility shim for old saved UI code" not in page:
    raise SystemExit("Could not replace behavior enable/disable function")

start = page.find("  function updateBehaviorPanel(email){")
end = page.find("\n  function mapPatientRow(row){", start)
if start < 0 or end < 0:
    raise SystemExit("Could not locate behavior panel renderer")
new_panel = '''  function updateBehaviorPanel(email){
    var badge = $("behaviorBadge"), samples = $("behaviorSamples"), score = $("behaviorScore");
    var message = $("behaviorMessage");
    if(!badge || !samples || !score || !message) return;
    var state = BehaviorBiometrics.snapshot(email), count = state.sampleCount || 0;
    samples.textContent = count >= 4 ? "Active" : (count + " / 4");
    score.textContent = state.lastScore === null ? "—" : (state.lastScore + " / 100");
    badge.className = "behavior-badge";
    if(state.lastAssessment === "low-signal"){
      badge.classList.add("paused");
      badge.textContent = "More input needed";
      message.textContent = "The last sign-in did not contain enough timing data to count as a sample. On the next sign-in, type your email and password normally instead of using autofill or paste. The typed characters are never stored.";
    }else if(count < 4){
      badge.textContent = count ? "Learning" : "Always on · ready to learn";
      message.textContent = count
        ? ("Enrollment is in progress: " + count + " of 4 usable sign-in samples recorded. Future successful sign-ins add samples automatically.")
        : "Protection is running. The first usable sample is recorded after a successful password and authenticator sign-in.";
    }else if(state.lastAssessment === "review"){
      badge.classList.add("alert"); badge.textContent = "Review signal";
      message.textContent = "The latest interaction pattern differed substantially from the enrolled baseline. Confirm the user's identity using your normal trusted process; access is not automatically blocked.";
    }else if(state.lastAssessment === "unusual"){
      badge.classList.add("alert"); badge.textContent = "Pattern changed";
      message.textContent = "The latest interaction pattern changed. The profile was not updated from this attempt, so a one-off change will not shift the baseline.";
    }else{
      badge.textContent = "Active";
      message.textContent = "Your local baseline is active. Low-deviation sign-ins are used to adapt gradually; unusual samples are not used to update it.";
    }
    if(!state.secure){
      message.textContent += " Secure Android storage is unavailable; do not use this browser preview for real medical data.";
    }
  }
'''
page = page[:start] + new_panel + page[end:]

old_listeners = '''  $("behaviorConsent").addEventListener("change", function(){
    BehaviorBiometrics.setEnabled(this.checked);
    toast(this.checked ? "Behavioral sign-in protection enabled" : "Behavioral sign-in protection paused");
  });
  $("behaviorToggleBtn").addEventListener("click", function(){
    var enabledNow = BehaviorBiometrics.setEnabled(!BehaviorBiometrics.isEnabled());
    updateBehaviorPanel(AUTH_USER && AUTH_USER.email);
    toast(enabledNow ? "Protection enabled for your next sign-in" : "Protection paused");
  });
  $("behaviorResetBtn").addEventListener("click", function(){
    var email = AUTH_USER && AUTH_USER.email;
    if(!email){ toast("Sign in before resetting the behavior profile", true); return; }
    if(!window.confirm("Reset the locally stored behavioral profile for this account? You will need four new sign-ins to enroll again.")) return;
    var ok = BehaviorBiometrics.reset(email);
    updateBehaviorPanel(email);
    toast(ok ? "Behavior profile reset" : "Could not reset the profile", !ok);
  });
'''
if old_listeners in page:
    page = page.replace(old_listeners, "  // Behavioral sign-in protection is mandatory; no enable/pause/reset controls are exposed.\n", 1)
elif '$("behaviorConsent").addEventListener' in page or '$("behaviorToggleBtn").addEventListener' in page:
    raise SystemExit("Could not remove legacy behavioral UI listeners")

page = page.replace('      $("behaviorConsent").checked = BehaviorBiometrics.isEnabled();\n', '', 1)
old_complete = '''    if(behavior && behavior.status === "review") toast("Behavior pattern changed. Your account was still verified with two-factor authentication.", true);
    else if(behavior && behavior.status === "enrolling") toast("Behavior profile enrollment: " + behavior.sampleCount + " of 4 samples");'''
new_complete = '''    if(behavior && behavior.status === "review") toast("Behavior pattern changed. Your account was still verified with two-factor authentication.", true);
    else if(behavior && behavior.status === "enrolling") toast("Behavior profile enrollment: " + behavior.sampleCount + " of 4 samples");
    else if(behavior && behavior.status === "low-signal") toast("Sign-in succeeded, but not enough typing timing was captured. Type both fields normally next time; avoid autofill or paste during enrollment.", true);'''
if old_complete in page:
    page = page.replace(old_complete, new_complete, 1)
elif "not enough typing timing was captured" not in page:
    raise SystemExit("Could not add low-signal enrollment feedback")

HTML.write_text(page, encoding="utf-8")
print("Behavioral protection is mandatory and always enabled.")
print("Removed login/home opt-out and profile-reset controls.")
print("Added visible low-signal diagnostics and post-login feedback.")
