#!/usr/bin/env python3
"""Munqidh v2.14: initialize the first login screen in email mode (not phone mode)."""

from pathlib import Path
import re

HTML = Path("extracted/munqidh-android/app/src/main/assets/index.html")
GRADLE = Path("extracted/munqidh-android/app/build.gradle")
if not HTML.is_file() or not GRADLE.is_file():
    raise SystemExit("Munqidh Android source files were not found.")

page = HTML.read_text(encoding="utf-8")

# Fix the static HTML before JavaScript runs. The v2.13 auth-mode function
# was correct, but it was not called on first launch; the inherited markup
# therefore kept showing the old phone-first form.
page, phone_count = re.subn(
    r'(<div class="field" id="f-phone"[^>]*style="margin-top:0)(?=">)',
    r'\1;display:none',
    page,
    count=1
)
if phone_count != 1:
    raise SystemExit(f"Could not hide the initial phone field; matches={phone_count}")

page, email_count = re.subn(
    r'(<div class="field" id="f-email"[^>]*style="margin-top:0);display:none(">)',
    r'\1\2',
    page,
    count=1
)
if email_count != 1:
    raise SystemExit(f"Could not show the initial email field; matches={email_count}")

page, subtitle_count = re.subn(
    r'(<p[^>]*id="loginSub">)[^<]*(</p>)',
    r'\1Sign in with your registered email address and password. No SMS provider is required.\2',
    page,
    count=1
)
if subtitle_count != 1:
    raise SystemExit(f"Could not update the initial login subtitle; matches={subtitle_count}")

# Explicitly initialize auth mode after its definition instead of relying on
# a later signup/logout interaction to switch the inherited phone-first UI.
anchor = '''  function authErrorMessage(error){'''
if page.count(anchor) != 1:
    raise SystemExit("Could not find the point after setAuthMode() for initial login setup.")
page = page.replace(
    anchor,
    '''  // Make the first screen email-first before any user interaction.
  setAuthMode(false);
  
''' + anchor,
    1
)

# Keep recovery and error messages consistent with email-only login.
page = page.replace('var loginIdentifierMode = "phone";', 'var loginIdentifierMode = "email";')
page = page.replace('loginIdentifierMode = "phone";', 'loginIdentifierMode = "email";')
page = page.replace(
    'return loginIdentifierMode === "phone" ? "Phone number or password is incorrect." : "Email or password is incorrect."; ',
    'return "Email or password is incorrect.";'
)
page = page.replace(
    'return "An account already exists for this email. Log in with its phone number."; ',
    'return "An account already exists for this email. Log in with its email address.";'
)
page = page.replace(
    'The administrator must enable the Phone provider in Supabase Auth.',
    'Check that Email authentication is enabled in Supabase Auth.'
)
page = page.replace(
    'This phone number is not available for sign-in. Contact the Munqidh administrator.',
    'Use the email address registered to this Munqidh account.'
)

# The hidden phone field must not be enabled for autofill or behavioral capture.
page = page.replace(
    'if($("inPhone")) $("f-phone").style.display = "none";',
    'if($("inPhone")) { $("f-phone").style.display = "none"; $("inPhone").disabled = true; $("inPhone").value = ""; }',
    1
)
if 'id="f-phone" style="margin-top:0;display:none"' not in page:
    raise SystemExit("The first-render phone field is still visible.")
if 'id="f-email" style="margin-top:0"' not in page:
    raise SystemExit("The first-render email field is still hidden.")
if 'setAuthMode(false);' not in page:
    raise SystemExit("Email login mode is not initialized.")
if 'signInWithPassword({email:email,password:pass})' not in page:
    raise SystemExit("Email/password sign-in is missing.")
if 'signInWithPassword({phone:' in page:
    raise SystemExit("A phone/password login call remains.")

HTML.write_text(page, encoding="utf-8")

gradle = GRADLE.read_text(encoding="utf-8")
gradle, code_count = re.subn(r"versionCode\s+\d+", "versionCode 25", gradle, count=1)
gradle, name_count = re.subn(r'versionName\s+"[^"]+"', 'versionName "2.14"', gradle, count=1)
if code_count != 1 or name_count != 1:
    raise SystemExit("Could not set Munqidh versionCode 25 / versionName 2.14.")
GRADLE.write_text(gradle, encoding="utf-8")

print("Munqidh v2.14: email/password login is visible on the first launch.")
print("Phone input is hidden and disabled; email input is visible before interaction.")
print("The initial auth mode is explicitly set to email.")
print("No Phone Auth or SMS provider is used.")
