#!/usr/bin/env python3
"""Hide the patient-profile creation option when the signed-in user already has a patient QR profile."""

from pathlib import Path
import re

PROJECT = Path("extracted/munqidh-android")
HTML = PROJECT / "app/src/main/assets/index.html"
GRADLE = PROJECT / "app/build.gradle"

if not HTML.is_file() or not GRADLE.is_file():
    raise SystemExit("Munqidh Android source files were not found.")

page = HTML.read_text(encoding="utf-8")

# Keep the patient entry hidden until the account's existing patient record
# has been checked. This prevents the creation option flashing on screen.
old_button = '<button class="role-card" id="goCreate">'
new_button = '<button class="role-card" id="goCreate" style="display:none">'
if old_button in page:
    page = page.replace(old_button, new_button, 1)
elif new_button not in page:
    raise SystemExit("Could not find the I'm a patient home button.")

old_function = re.search(
    r"  async function updateResumeButton\\(\\)\\{.*?\\n  \\}",
    page,
    flags=re.S,
)
new_function = '''  async function updateResumeButton(){
    var createOption = $("goCreate");
    // Fail closed: do not offer profile creation until the server confirms
    // that this account does not already own a patient profile.
    if(createOption) createOption.style.display = "none";
    try{
      var db = await storeLoad();
      var rec = myId && db[myId];
      if(rec){
        $("resumeBtn").classList.add("visible");
        $("resumeName").textContent = rec.fullName + " · " + rec.munqidhId;
        if(createOption) createOption.style.display = "none";
        return true;
      }
      $("resumeBtn").classList.remove("visible");
      $("resumeName").textContent = "";
      if(createOption) createOption.style.display = "";
      return false;
    }catch(error){
      $("resumeBtn").classList.remove("visible");
      $("resumeName").textContent = "";
      if(createOption) createOption.style.display = "none";
      toast("Could not check your patient QR profile. Check your connection and try again.", true);
      return false;
    }
  }'''
if old_function:
    page = page[:old_function.start()] + new_function + page[old_function.end():]
elif "Could not check your patient QR profile." not in page:
    raise SystemExit("Could not locate updateResumeButton() for a safe replacement.")

# Clear the patient-create option when signing out or clearing account state.
clear_anchor = '    if($("resumeName")) $("resumeName").textContent = "";'
if clear_anchor in page and 'if($("goCreate")) $("goCreate").style.display = "none";' not in page:
    page = page.replace(
        clear_anchor,
        clear_anchor + '\\n    if($("goCreate")) $("goCreate").style.display = "none";',
        1,
    )

# As soon as a profile is successfully created, remove the create option.
create_anchor = '      $("resumeBtn").classList.add("visible");\\n      $("resumeName").textContent = rec.fullName + " · " + rec.munqidhId;'
if create_anchor in page:
    page = page.replace(
        create_anchor,
        create_anchor + '\\n      if($("goCreate")) $("goCreate").style.display = "none";',
        1,
    )
elif 'if($("goCreate")) $("goCreate").style.display = "none";' not in page:
    raise SystemExit("Could not find successful patient-profile creation handler.")

assert 'id="goCreate" style="display:none"' in page
assert 'async function updateResumeButton()' in page
assert 'var rec = myId && db[myId];' in page
assert 'Could not check your patient QR profile.' in page
assert 'if(createOption) createOption.style.display = "";' in page
assert 'if(createOption) createOption.style.display = "none";' in page
assert 'id="editBtn"' in page

# Bump the Android package version so this build installs as an update.
gradle = GRADLE.read_text(encoding="utf-8")
gradle, code_count = re.subn(r"versionCode\\s+\\d+", "versionCode 20", gradle, count=1)
gradle, name_count = re.subn(r'versionName\\s+"[^"]+"', 'versionName "2.9"', gradle, count=1)
if code_count != 1 or name_count != 1:
    raise SystemExit("Could not set Munqidh versionCode 20 / versionName 2.9.")

HTML.write_text(page, encoding="utf-8")
GRADLE.write_text(gradle, encoding="utf-8")

print("Munqidh v2.9 patient QR visibility patch applied.")
print("Existing patient profile: hide I'm a patient; show Open my QR pass.")
print("No profile: show I'm a patient only after the server check confirms absence.")
print("Profile lookup failure: keep creation hidden to avoid duplicate patient records.")
print("Existing Edit basic info flow remains available from the patient QR pass.")
print("Updated version to 2.9 (versionCode 20).")
