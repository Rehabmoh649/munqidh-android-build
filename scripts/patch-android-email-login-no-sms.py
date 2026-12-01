#!/usr/bin/env python3
"""Munqidh v2.13: use built-in Supabase email/password Auth; remove SMS/Phone Auth dependency."""

from pathlib import Path
import re

PROJECT = Path("extracted/munqidh-android")
HTML = PROJECT / "app/src/main/assets/index.html"
GRADLE = PROJECT / "app/build.gradle"

if not HTML.is_file() or not GRADLE.is_file():
    raise SystemExit("Munqidh Android source files were not found.")

page = HTML.read_text(encoding="utf-8")

def replace_function(src, name, replacement):
    pattern = rf"  (?:async )?function {re.escape(name)}\([^)]*\)\{{.*?\n  \}}"
    updated, count = re.subn(pattern, lambda _m: replacement.rstrip(), src, count=1, flags=re.S)
    if count != 1:
        raise SystemExit(f"Could not safely replace function {name}; matches={count}")
    return updated

# Keep email as the only Auth identifier in both signup and sign-in.
new_mode = r'''  function setAuthMode(signup){
    signupMode = signup;
    $("loginTitle").textContent = signup ? "Create your account" : "Welcome back";
    $("loginSub").textContent = signup
      ? "Create your Munqidh account with your email address and password. Confirm your email to activate it."
      : "Sign in with your registered email address and password. No SMS provider is used.";
    $("loginBtn").textContent = signup ? "Create account" : "Log in";
    $("switchAuthBtn").textContent = signup
      ? "Already have an account? Log in"
      : "New to Munqidh? Create an account";
    $("f-email").style.display = "";
    if($("f-phone")) $("f-phone").style.display = "none";
    $("inPass").setAttribute("autocomplete", signup ? "new-password" : "current-password");
    $("inPass").placeholder = signup ? "At least 12 characters" : "Your password";
    ["f-email","f-phone","f-pass"].forEach(function(id){
      var field = $(id); if(field) field.classList.remove("invalid");
    });
  }'''
page = replace_function(page, "setAuthMode", new_mode)

# Validation always checks email, and sign-in always calls email/password.
if 'var usePhone = !signupMode;' in page:
    page = page.replace('var usePhone = !signupMode;', 'var usePhone = false;', 1)
elif 'var usePhone = false;' not in page:
    raise SystemExit("Could not find the v2.12 phone/email login selector.")
phone_signin = 'var signin = await supabaseClient.auth.signInWithPassword({phone:phone,password:pass});'
if phone_signin in page:
    page = page.replace(
        phone_signin,
        'var signin = await supabaseClient.auth.signInWithPassword({email:email,password:pass});',
        1
    )
elif 'signInWithPassword({email:email,password:pass})' not in page:
    raise SystemExit("Could not find the phone/password sign-in request to replace.")

# The account gate now requires only a confirmed email. A phone number is not
# a login credential, is not required, and is never sent to Supabase Auth.
new_gate = r'''  function requireAccountSetup(){
    if(!AUTH_USER) return false;
    if(!hasConfirmedAccountEmail(AUTH_USER)){
      phoneNumberRequired = true;
      var screen = $("screen-phone-link");
      if(screen){
        var title = screen.querySelector(".screen-title");
        var subtitle = screen.querySelector(".screen-sub");
        if(title) title.textContent = "Confirm your email address";
        if(subtitle) subtitle.textContent = "Open the confirmation link sent to your registered email address, then sign in again. No phone number or SMS provider is required.";
      }
      $("linkPhone").value = "";
      $("f-link-phone").style.display = "none";
      $("f-link-phone-code").style.display = "none";
      $("sendPhoneLinkBtn").style.display = "none";
      $("verifyPhoneLinkBtn").style.display = "none";
      $("cancelPhoneLinkBtn").style.display = "none";
      show("phone-link");
      toast("Confirm your registered email address before continuing.", true);
      return false;
    }
    phoneNumberRequired = false;
    return true;
  }'''
gate_pattern = r"  function requireAccountSetup\(\)\{.*?\n  \}\n\n  function updatePhoneLinkCard"
page, count = re.subn(
    gate_pattern,
    lambda _m: new_gate + "\n\n  function updatePhoneLinkCard",
    page, count=1, flags=re.S
)
if count != 1:
    raise SystemExit(f"Could not replace account setup gate; matches={count}")

# Remove the phone-login management card from the home screen.
new_phone_card = r'''  function updatePhoneLinkCard(){
    var card = $("phoneLinkCard");
    if(card) card.style.display = "none";
  }'''
page = replace_function(page, "updatePhoneLinkCard", new_phone_card)

# There is no phone-link, SMS OTP, or phone-change operation in this release.
new_begin_phone = r'''  async function beginPhoneLinkOtpAfterAal2(){
    throw new Error("Phone sign-in has been removed. Use your confirmed email address and password.");
  }'''
page = replace_function(page, "beginPhoneLinkOtpAfterAal2", new_begin_phone)

new_send_phone = r'''  async function sendPhoneLinkOtp(){
    toast("Phone sign-in has been removed. Use your confirmed email address and password.", true);
  }'''
page = replace_function(page, "sendPhoneLinkOtp", new_send_phone)

new_verify_phone = r'''  async function verifyPhoneLink(){
    toast("SMS verification is not used by Munqidh. Sign in with your confirmed email address and password.", true);
  }'''
page = replace_function(page, "verifyPhoneLink", new_verify_phone)

# Remove the obsolete MFA post-action that launched phone linking.
page = page.replace(
'''      if(action === "linkPhone"){
        await beginPhoneLinkOtpAfterAal2();
        return;
      }
''',
    ""
)

# Email is always visible on login, so password recovery can work directly.
forgot_pattern = r'  \$\("forgotPasswordBtn"\)\.addEventListener\("click", async function\(\)\{.*?\n  \}\);'
new_forgot = r'''  $("forgotPasswordBtn").addEventListener("click", async function(){
    if(!authConfigReady || !supabaseClient){ toast("Authentication service is not configured", true); return; }
    var email = $("inEmail").value.trim().toLowerCase();
    $("f-email").classList.toggle("invalid", !validEmail(email));
    if(!validEmail(email)){ toast("Enter your account email address first.", true); return; }
    try{
      var result = await supabaseClient.auth.resetPasswordForEmail(email, {redirectTo:AUTH_REDIRECT});
      if(result.error) throw result.error;
      setPendingPasswordRecovery(true);
      toast("If the account exists, a password reset link has been sent to its email address.");
    }catch(error){ toast(authErrorMessage(error), true); }
  });'''
page, count = re.subn(forgot_pattern, lambda _m: new_forgot, page, count=1, flags=re.S)
if count != 1:
    raise SystemExit(f"Could not replace password recovery handler; matches={count}")

# Update onboarding and recovery messages so they no longer mention phone setup.
replacements = {
    "Account created. Verify your email address. The app will then ask you to add a phone number before access. No SMS is sent.":
        "Account created. Check your email and open the confirmation link. Then sign in with your email address and password.",
    "Email verified. Now add a phone number to activate phone-only sign-in.":
        "Email verified. You can now sign in with your email address and password.",
    "Confirm your email address to activate your account. Sign in with your phone number and password; Authenticator provides additional protection.":
        "Sign in with your confirmed email address and password. Authenticator provides additional account protection.",
    "Create your account with your email address and confirm it. Then add a phone number to use for future sign-ins.":
        "Create your account with your email address and confirm it. Sign in with the same email address and password.",
    "Sign in with your phone number and password. Your confirmed email is kept for account recovery.":
        "Sign in with your confirmed email address and password.",
    "Add a phone number to activate phone-and-password sign-in.":
        "Use your confirmed email address and password to sign in.",
    "The phone number is saved as a sign-in identifier and is not independently verified.":
        "Phone number sign-in is not used by this version.",
    "Your phone number is saved as a sign-in identifier and is not independently verified.":
        "Phone number sign-in is not used by this version.",
}
for old, new in replacements.items():
    page = page.replace(old, new)

# Ensure the old phone-login and phone-provider APIs are not reachable in the UI code.
for forbidden in (
    'signInWithPassword({phone:',
    'signInWithOtp({phone:',
    'verifyOtp({phone:',
    'updateUser({phone:',
):
    if forbidden in page:
        raise SystemExit(f"Phone Auth API call remains in app: {forbidden}")

if 'signInWithPassword({email:email,password:pass})' not in page:
    raise SystemExit("Email/password sign-in call is missing.")
if 'auth.signUp({' not in page or 'email:email' not in page:
    raise SystemExit("Email/password registration path is missing.")
if 'email_confirmed_at' not in page:
    raise SystemExit("Confirmed-email requirement was unexpectedly removed.")
if 'function ensureAccountMfa(' not in page:
    raise SystemExit("Account MFA flow is missing.")
if 'currentLevel !== "aal2"' not in page and 'currentLevel === "aal2"' not in page:
    raise SystemExit("Supabase AAL2 enforcement appears to be missing.")

HTML.write_text(page, encoding="utf-8")

gradle = GRADLE.read_text(encoding="utf-8")
gradle, code_count = re.subn(r"versionCode\s+\d+", "versionCode 24", gradle, count=1)
gradle, name_count = re.subn(r'versionName\s+"[^"]+"', 'versionName "2.13"', gradle, count=1)
if code_count != 1 or name_count != 1:
    raise SystemExit("Could not set Munqidh versionCode 24 / versionName 2.13.")
GRADLE.write_text(gradle, encoding="utf-8")

print("Munqidh v2.13: sign-in now uses the built-in Supabase email/password flow.")
print("No Phone Auth provider, SMS provider, SMS OTP, or phone confirmation is used.")
print("Existing users retain their email/password accounts and can sign in using their confirmed email.")
print("Email confirmation, password recovery, Authenticator TOTP, and AAL2 checks remain enabled.")
print("Updated app version to 2.13 (versionCode 24).")
