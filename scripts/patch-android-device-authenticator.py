#!/usr/bin/env python3
"""Add a device-bound TOTP authenticator stored only in Android Keystore-backed storage."""

from pathlib import Path
import re

PROJECT = Path("extracted/munqidh-android")
HTML = PROJECT / "app/src/main/assets/index.html"
GRADLE = PROJECT / "app/build.gradle"

if not HTML.is_file() or not GRADLE.is_file():
    raise SystemExit("Munqidh Android source files were not found.")

page = HTML.read_text(encoding="utf-8")

helpers = r'''  // One encrypted Authenticator slot belongs to the currently signed-in account.
  // Sign-out leaves it intact; signing in as a different account replaces it.
  var DEVICE_AUTHENTICATOR_KEY = "munqidh-device-authenticator-v1";

  function readDeviceAuthenticator(){
    if(!AUTH_USER || !AUTH_USER.id || !hasNativeSecureStorage()) return null;
    var raw = nativeSecureGet(DEVICE_AUTHENTICATOR_KEY);
    if(!raw) return null;
    try{
      var saved = JSON.parse(raw);
      if(saved && saved.version === 1 && saved.userId === AUTH_USER.id &&
         saved.factorId && saved.secret) return saved;
      // A different account has signed in. Delete the previous account's local key.
      nativeSecureDel(DEVICE_AUTHENTICATOR_KEY);
    }catch(error){
      nativeSecureDel(DEVICE_AUTHENTICATOR_KEY);
    }
    return null;
  }

  function saveDeviceAuthenticator(factorId, secret){
    if(!AUTH_USER || !AUTH_USER.id || !hasNativeSecureStorage() ||
       !factorId || !secret) return false;
    var saved = {
      version:1,
      userId:AUTH_USER.id,
      factorId:factorId,
      secret:String(secret).replace(/\s+/g,"").toUpperCase(),
      savedAt:Date.now()
    };
    try{
      return nativeSecureSet(DEVICE_AUTHENTICATOR_KEY, JSON.stringify(saved));
    }catch(error){ return false; }
  }

  function clearDeviceAuthenticator(){
    if(!hasNativeSecureStorage()) return false;
    return nativeSecureDel(DEVICE_AUTHENTICATOR_KEY);
  }

  function decodeTotpBase32(secret){
    var alphabet = "ABCDEFGHIJKLMNOPQRSTUVWXYZ234567";
    var clean = String(secret || "").replace(/=+$/,"").replace(/\s+/g,"").toUpperCase();
    var output = [], buffer = 0, bits = 0;
    for(var i=0;i<clean.length;i++){
      var value = alphabet.indexOf(clean.charAt(i));
      if(value < 0) throw new Error("The saved device Authenticator key is invalid.");
      buffer = (buffer << 5) | value;
      bits += 5;
      if(bits >= 8){
        bits -= 8;
        output.push((buffer >> bits) & 255);
        buffer &= (1 << bits) - 1;
      }
    }
    if(!output.length) throw new Error("The saved device Authenticator key is empty.");
    return new Uint8Array(output);
  }

  async function generateDeviceTotpCode(secret){
    if(!window.crypto || !window.crypto.subtle) throw new Error("Secure on-device Authenticator is unavailable.");
    var rawKey = decodeTotpBase32(secret);
    var key = await window.crypto.subtle.importKey(
      "raw", rawKey, {name:"HMAC", hash:{name:"SHA-1"}}, false, ["sign"]
    );
    var counter = Math.floor(Date.now() / 30000);
    var message = new Uint8Array(8);
    for(var i=7;i>=0;i--){
      message[i] = counter & 255;
      counter = Math.floor(counter / 256);
    }
    var digest = new Uint8Array(await window.crypto.subtle.sign("HMAC", key, message));
    var offset = digest[digest.length - 1] & 15;
    var binary = ((digest[offset] & 127) << 24) |
      ((digest[offset + 1] & 255) << 16) |
      ((digest[offset + 2] & 255) << 8) |
      (digest[offset + 3] & 255);
    return ("000000" + (binary % 1000000)).slice(-6);
  }

  function showAccountMfaPrompt(factorId, challengeId, mode, secret, instructions, showSetup){
    pendingMfa = {
      factorId:factorId,
      challengeId:challengeId || null,
      mode:mode,
      secret:secret || null
    };
    $("mfaTitle").textContent = showSetup ? "Set up your device Authenticator" : "Verify your account";
    $("mfaInstructions").textContent = instructions;
    $("inMfaCode").value = "";
    $("f-mfa-code").classList.remove("invalid");
    if(showSetup && secret){
      $("mfaQrWrap").style.display = "block";
      $("mfaSecretLabel").style.display = "block";
      $("mfaSecretLabel").textContent = "Authenticator setup key — keep it private";
      $("mfaSecret").style.display = "block";
      $("mfaSecret").textContent = secret;
      var uri = "otpauth://totp/Munqidh?secret=" + encodeURIComponent(secret) +
        "&issuer=Munqidh&algorithm=SHA1&digits=6&period=30";
      var qr = qrcode(0, "M"); qr.addData(uri); qr.make();
      $("mfaQrBox").innerHTML = qr.createSvgTag({cellSize:4, margin:0, scalable:true});
    }else{
      $("mfaQrWrap").style.display = "none";
      $("mfaSecretLabel").style.display = "none";
      $("mfaSecret").style.display = "none";
      $("mfaSecret").textContent = "";
      $("mfaQrBox").textContent = "";
    }
    show("mfa");
  }

  async function verifyDeviceAuthenticatorFactor(factorId, secret){
    var challenge = await supabaseClient.auth.mfa.challenge({factorId:factorId});
    if(challenge.error) throw challenge.error;
    var code = await generateDeviceTotpCode(secret);
    var result = await supabaseClient.auth.mfa.verify({
      factorId:factorId,
      challengeId:challenge.data.id,
      code:code
    });
    if(result.error) throw result.error;
    var assurance = await supabaseClient.auth.mfa.getAuthenticatorAssuranceLevel();
    if(assurance.error) throw assurance.error;
    if(!assurance.data || assurance.data.currentLevel !== "aal2"){
      throw new Error("The device Authenticator did not complete AAL2 verification.");
    }
    return true;
  }

  async function enrollDeviceAuthenticator(showManualFallback){
    if(!supabaseClient || !AUTH_USER || !hasNativeSecureStorage()) return false;
    var enrollment = await supabaseClient.auth.mfa.enroll({
      factorType:"totp",
      friendlyName:"Munqidh device Authenticator"
    });
    if(enrollment.error) throw enrollment.error;
    var factorId = enrollment.data && enrollment.data.id;
    var secret = enrollment.data && enrollment.data.totp && enrollment.data.totp.secret;
    if(!factorId || !secret) throw new Error("Supabase did not return the device Authenticator setup key.");

    if(!saveDeviceAuthenticator(factorId, secret)){
      if(showManualFallback){
        showAccountMfaPrompt(
          factorId, null, "enroll", secret,
          "Munqidh could not save the Authenticator securely on this phone. Scan this QR with your Authenticator app and enter its six-digit code.",
          true
        );
        return false;
      }
      try{ await supabaseClient.auth.mfa.unenroll({factorId:factorId}); }catch(ignore){}
      return false;
    }

    try{
      await verifyDeviceAuthenticatorFactor(factorId, secret);
      return true;
    }catch(error){
      if(showManualFallback){
        showAccountMfaPrompt(
          factorId, null, "enroll", secret,
          "Your device Authenticator could not be activated automatically. Scan this QR with an Authenticator app, then enter the six-digit code.",
          true
        );
        return false;
      }
      clearDeviceAuthenticator();
      try{ await supabaseClient.auth.mfa.unenroll({factorId:factorId}); }catch(ignore){}
      return false;
    }
  }
'''

if "var DEVICE_AUTHENTICATOR_KEY" not in page:
    anchor = "  async function ensureAccountMfa(action){"
    if page.count(anchor) != 1:
        raise SystemExit("Could not locate ensureAccountMfa() insertion point.")
    page = page.replace(anchor, helpers + "\n" + anchor, 1)

new_ensure = r'''  async function ensureAccountMfa(action){
    if(!supabaseClient || !AUTH_USER) throw new Error("Please sign in again.");
    var assurance = await supabaseClient.auth.mfa.getAuthenticatorAssuranceLevel();
    if(assurance.error) throw assurance.error;
    if(assurance.data && assurance.data.currentLevel === "aal2"){
      pendingMfaAction = null;
      return true;
    }
    pendingMfaAction = action || null;

    var factors = await supabaseClient.auth.mfa.listFactors();
    if(factors.error) throw factors.error;
    var totpFactors = factors.data && factors.data.totp ? factors.data.totp : [];
    var verified = totpFactors.filter(function(f){ return f.status === "verified"; });
    var savedDeviceFactor = readDeviceAuthenticator();

    if(verified.length){
      var deviceFactor = savedDeviceFactor && verified.find(function(f){ return f.id === savedDeviceFactor.factorId; });
      if(deviceFactor){
        try{
          await verifyDeviceAuthenticatorFactor(deviceFactor.id, savedDeviceFactor.secret);
          pendingMfa = null;
          pendingMfaAction = null;
          return true;
        }catch(deviceError){
          // If another factor exists, use it as a recovery path and replace
          // the broken local registration after the user verifies manually.
          var backupFactor = verified.find(function(f){ return f.id !== deviceFactor.id; });
          if(backupFactor){
            clearDeviceAuthenticator();
            deviceFactor = backupFactor;
          }else{
            var retryChallenge = await supabaseClient.auth.mfa.challenge({factorId:deviceFactor.id});
            if(retryChallenge.error) throw retryChallenge.error;
            showAccountMfaPrompt(
              deviceFactor.id, retryChallenge.data.id, "device", savedDeviceFactor.secret,
              "Munqidh could not verify its saved Authenticator automatically. You can scan this QR with an Authenticator app and enter the six-digit code to restore it.",
              true
            );
            return false;
          }
        }
      }else if(savedDeviceFactor){
        // The factor was removed or changed on the account. Do not keep a stale
        // local secret associated with this device.
        clearDeviceAuthenticator();
      }

      var selectedFactor = deviceFactor || verified[0];
      var challenge = await supabaseClient.auth.mfa.challenge({factorId:selectedFactor.id});
      if(challenge.error) throw challenge.error;
      showAccountMfaPrompt(
        selectedFactor.id, challenge.data.id, "challenge", null,
        "Your account has an Authenticator registered. Enter its current six-digit code to verify this sign-in. Munqidh will securely remember an Authenticator on this phone after verification.",
        false
      );
      return false;
    }

    // Remove abandoned, unverified enrollments so the user can safely restart setup.
    var unverified = totpFactors.filter(function(f){ return f.status !== "verified"; });
    for(var i=0;i<unverified.length;i++){
      try{ await supabaseClient.auth.mfa.unenroll({factorId:unverified[i].id}); }catch(ignore){}
    }
    if(savedDeviceFactor) clearDeviceAuthenticator();

    // Keep the standard first-time enrollment so the user can retain a backup
    // in a separate Authenticator app. After verification, the same TOTP seed
    // is also stored encrypted on this phone for automatic future sign-ins.
    var enrollment = await supabaseClient.auth.mfa.enroll({factorType:"totp", friendlyName:"Munqidh account"});
    if(enrollment.error) throw enrollment.error;
    showAccountMfaPrompt(
      enrollment.data.id, null, "enroll", enrollment.data.totp.secret,
      "Use an authenticator app to scan this QR code, then enter the six-digit code. This step is required before opening medical records.",
      true
    );
    return false;
  }'''

pattern = r"  async function ensureAccountMfa\(action\)\{.*?\n  \}\n\n  async function continueAccountMfa\(\)\{"
updated, count = re.subn(pattern, lambda match: new_ensure + "\n\n  async function continueAccountMfa(){", page, count=1, flags=re.S)
if count != 1:
    raise SystemExit(f"Could not safely replace ensureAccountMfa(); matches={count}")
page = updated

new_continue = r'''  async function continueAccountMfa(){
    if(!supabaseClient || !AUTH_USER){ toast("Please sign in again", true); show("login"); return; }
    var code = $("inMfaCode").value.trim();
    $("f-mfa-code").classList.toggle("invalid", !/^\d{6}$/.test(code));
    if(!/^\d{6}$/.test(code) || !pendingMfa) return;
    var button = $("verifyMfaBtn"); button.disabled = true;
    try{
      var currentMfa = pendingMfa;
      var challengeId = currentMfa.challengeId;
      if(currentMfa.mode === "enroll"){
        var challenge = await supabaseClient.auth.mfa.challenge({factorId:currentMfa.factorId});
        if(challenge.error) throw challenge.error;
        challengeId = challenge.data.id;
      }
      var verified = await supabaseClient.auth.mfa.verify({
        factorId:currentMfa.factorId, challengeId:challengeId, code:code
      });
      if(verified.error) throw verified.error;
      var assurance = await supabaseClient.auth.mfa.getAuthenticatorAssuranceLevel();
      if(assurance.error) throw assurance.error;
      if(!assurance.data || assurance.data.currentLevel !== "aal2") throw new Error("Two-factor verification was not completed.");

      // Manual first-time enrollment stores its seed securely after the user
      // proves that the TOTP is working. The seed is never written to localStorage.
      var deviceAuthenticatorSaved = false;
      if((currentMfa.mode === "enroll" || currentMfa.mode === "device") && currentMfa.secret){
        if(hasNativeSecureStorage()){
          deviceAuthenticatorSaved = saveDeviceAuthenticator(currentMfa.factorId, currentMfa.secret);
          if(!deviceAuthenticatorSaved){
            toast("Authenticator verification succeeded, but this phone could not save it securely. You may need the code again next time.", true);
          }
        }
      }

      pendingMfa = null;
      $("mfaSecret").textContent = "";
      $("mfaQrBox").textContent = "";
      var action = pendingMfaAction;
      pendingMfaAction = null;

      // Existing users verify their current external Authenticator once. Then
      // Munqidh enrolls a second, device-bound TOTP factor and keeps the original
      // factor available as a recovery method.
      if(currentMfa.mode === "challenge" && hasNativeSecureStorage() && !readDeviceAuthenticator()){
        var stored = false;
        try{ stored = await enrollDeviceAuthenticator(false); }catch(deviceError){ stored = false; }
        if(stored){ deviceAuthenticatorSaved = true; }
        else toast("Your existing Authenticator remains active. Munqidh could not save a device Authenticator, so a code may still be required next time.", true);
      }

      if(action === "updatePassword"){
        await applyPasswordUpdateAfterAal2();
        return;
      }
      if(action === "linkPhone"){
        await beginPhoneLinkOtpAfterAal2();
        return;
      }
      completeAuthenticatedEntry();
      if(deviceAuthenticatorSaved){
        toast("Authenticator saved securely on this phone. Future sign-ins to this account will verify automatically.");
      }else{
        toast("Two-factor authentication completed. Medical-record access is enabled.");
      }
    }catch(error){ toast(authErrorMessage(error), true); }
    finally{ button.disabled = false; }
  }'''

pattern = r"  async function continueAccountMfa\(\)\{.*?\n  \}\n\n  \$\(\"goDoctor\"\)"
updated, count = re.subn(pattern, lambda match: new_continue + "\n\n  $(\"goDoctor\")", page, count=1, flags=re.S)
if count != 1:
    raise SystemExit(f"Could not safely replace continueAccountMfa(); matches={count}")
page = updated

# The saved TOTP factor is deliberately not touched by sign-out. It is cleared
# only when the next authenticated account has a different Supabase user ID.
assert "function readDeviceAuthenticator()" in page
assert "saved.userId === AUTH_USER.id" in page
assert "nativeSecureSet(DEVICE_AUTHENTICATOR_KEY" in page
assert "nativeSecureGet(DEVICE_AUTHENTICATOR_KEY)" in page
assert "generateDeviceTotpCode" in page
assert "verifyDeviceAuthenticatorFactor" in page
assert 'friendlyName:"Munqidh account"' in page
assert 'currentMfa.mode === "challenge"' in page
assert 'currentMfa.mode === "enroll"' in page
assert 'supabaseClient.auth.signOut({scope:"local"})' in page
assert "clearDeviceAuthenticator();" in page
assert 'id="mfaQrWrap"' in page
assert 'function logout()' in page

# Increment version for an in-place update.
gradle = GRADLE.read_text(encoding="utf-8")
gradle, code_count = re.subn(r"versionCode\s+\d+", "versionCode 21", gradle, count=1)
gradle, name_count = re.subn(r'versionName\s+"[^"]+"', 'versionName "2.10"', gradle, count=1)
if code_count != 1 or name_count != 1:
    raise SystemExit("Could not set Munqidh versionCode 21 / versionName 2.10.")

HTML.write_text(page, encoding="utf-8")
GRADLE.write_text(gradle, encoding="utf-8")

print("Munqidh v2.10 device-bound Authenticator patch applied.")
print("A new Android installation enrolls an internal TOTP factor and verifies it with Supabase.")
print("Existing accounts use their current Authenticator once, then enroll a device-bound factor.")
print("The local TOTP secret is stored only through encrypted Android Keystore storage.")
print("Sign-out preserves the current account Authenticator; signing in as a different account clears and replaces it.")
print("Supabase challenge/verify and AAL2 checks remain enforced.")
print("Updated version to 2.10 (versionCode 21).")


# Munqidh v2.11: phone-only login. Keep email in Auth.users for signup/recovery.
page = HTML.read_text(encoding="utf-8")

def p_once(src, old, new, label):
    n = src.count(old)
    if n != 1:
        raise SystemExit(f"{label}: expected one match, found {n}")
    return src.replace(old, new, 1)

page = page.replace(
    '      <button class="btn btn-ghost" id="loginIdentifierBtn" type="button">Use email instead</button>\n',
    ''
)
if 'id="loginIdentifierBtn"' in page:
    raise SystemExit("Email login toggle remains.")

old_mode = '''  function setAuthMode(signup){
    signupMode = signup;
    var useEmail = signup || loginIdentifierMode === "email";
    $("loginTitle").textContent = signup ? "Create your account" : "Welcome back";
    $("loginSub").textContent = signup
      ? "Create your secure Munqidh identity. Verify your email to continue."
      : (useEmail ? "Sign in with your registered email and password." : "Sign in with your phone number and password.");
    $("loginBtn").textContent = signup ? "Create account" : "Log in";
    $("switchAuthBtn").textContent = signup
      ? "Already have an account? Log in"
      : "New to Munqidh? Create an account";
    $("f-email").style.display = useEmail ? "" : "none";
    $("f-phone").style.display = useEmail ? "none" : "";
    $("loginIdentifierBtn").style.display = signup ? "none" : "";
    $("loginIdentifierBtn").textContent = useEmail ? "Use phone number instead" : "Use email instead";
    $("inPass").setAttribute("autocomplete", signup ? "new-password" : "current-password");
    $("inPass").placeholder = signup ? "At least 12 characters" : "Your password";
    ["f-email","f-phone","f-pass"].forEach(function(f){ $(f).classList.remove("invalid"); });
  }
'''
new_mode = '''  function setAuthMode(signup){
    signupMode = signup;
    $("loginTitle").textContent = signup ? "Create your account" : "Welcome back";
    $("loginSub").textContent = signup
      ? "Create your secure Munqidh identity with your email. A verified phone number is required before using the app."
      : "Sign in with your verified phone number and password.";
    $("loginBtn").textContent = signup ? "Create account" : "Log in";
    $("switchAuthBtn").textContent = signup
      ? "Already have an account? Log in"
      : "New to Munqidh? Create an account";
    $("f-email").style.display = signup ? "" : "none";
    $("f-phone").style.display = signup ? "none" : "";
    $("inPass").setAttribute("autocomplete", signup ? "new-password" : "current-password");
    $("inPass").placeholder = signup ? "At least 12 characters" : "Your password";
    ["f-email","f-phone","f-pass"].forEach(function(f){ $(f).classList.remove("invalid"); });
  }
'''
if old_mode in page:
    page=page.replace(old_mode,new_mode,1)
elif 'Sign in with your verified phone number and password.' not in page:
    raise SystemExit("Could not replace login mode renderer.")

page=page.replace('''  function setLoginIdentifierMode(mode){
    loginIdentifierMode = mode === "email" ? "email" : "phone";
    setAuthMode(false);
  }

''',"")
page=page.replace(
    'return loginIdentifierMode === "phone" ? "Phone number or password is incorrect." : "Email or password is incorrect."; ',
    'return "Phone number or password is incorrect.";'
)
page=page.replace(
    'return "An account already exists for this email. Please log in.";',
    'return "An account already exists for this email. Log in with its verified phone number.";'
)
page=page.replace(
    ' : "Link and verify your phone number to use it with your existing password. Until then, use email sign-in."; ',
    ' : "A verified phone number is required before you can use Munqidh. Add and verify your number now."; '
)
page=page.replace(
    'Your current email login remains available until this phone number is verified. SMS delivery must be enabled by the Munqidh authentication administrator.',
    'Your email remains saved on your account for recovery and account notices. Phone verification is required to continue. SMS delivery must be enabled by the Munqidh authentication administrator.'
)

page=page.replace('var usePhone = !signupMode && loginIdentifierMode === "phone";','var usePhone = !signupMode;')
old_signin='''          var signin = usePhone
            ? await supabaseClient.auth.signInWithPassword({phone:phone,password:pass})
            : await supabaseClient.auth.signInWithPassword({email:email,password:pass});'''
new_signin='''          // Email remains stored on the account, but is never accepted for login.
          var signin = await supabaseClient.auth.signInWithPassword({phone:phone,password:pass});'''
if old_signin in page:
    page=page.replace(old_signin,new_signin,1)
elif 'signInWithPassword({email:email,password:pass})' in page:
    raise SystemExit("Email/password sign-in remains.")

# Strip the old password-recovery toggle that temporarily exposed email login.
legacy_recovery_toggle = '''    if(!signupMode && loginIdentifierMode === "phone"){
      setLoginIdentifierMode("email");
      toast("Password recovery currently uses your registered email. Enter it to receive a reset link.");
      return;
    }
'''
page = page.replace(legacy_recovery_toggle, "")

old_forgot='''  $("forgotPasswordBtn").addEventListener("click", async function(){
    if(!authConfigReady || !supabaseClient){ toast("Authentication service is not configured", true); return; }
    var email = $("inEmail").value.trim().toLowerCase();
    if(!validEmail(email)){ $("f-email").classList.add("invalid"); toast("Enter your account email first", true); return; }
    try{
      var result = await supabaseClient.auth.resetPasswordForEmail(email, {redirectTo:AUTH_REDIRECT});
      if(result.error) throw result.error;
      setPendingPasswordRecovery(true);
      toast("If the account exists, a password reset link has been sent.");
    }catch(error){ toast(authErrorMessage(error), true); }
  });'''
new_forgot='''  $("forgotPasswordBtn").addEventListener("click", async function(){
    if(!authConfigReady || !supabaseClient){ toast("Authentication service is not configured", true); return; }
    if(!signupMode && $("f-email").style.display === "none"){
      $("f-email").style.display = "";
      $("inEmail").placeholder = "Email used when you created your account";
      $("inEmail").focus();
      toast("Enter your saved account email, then press Forgot password again.");
      return;
    }
    var email = $("inEmail").value.trim().toLowerCase();
    if(!validEmail(email)){ $("f-email").classList.add("invalid"); toast("Enter your account email first", true); return; }
    try{
      var result = await supabaseClient.auth.resetPasswordForEmail(email, {redirectTo:AUTH_REDIRECT});
      if(result.error) throw result.error;
      setPendingPasswordRecovery(true);
      toast("If the account exists, a password reset link has been sent.");
    }catch(error){ toast(authErrorMessage(error), true); }
    finally{ if(!signupMode) $("f-email").style.display = "none"; }
  });'''
if old_forgot in page:
    page=page.replace(old_forgot,new_forgot,1)
elif 'setLoginIdentifierMode("email")' in page:
    raise SystemExit("Recovery can still switch to email login.")

if 'var phoneNumberRequired = false;' not in page:
    page=p_once(page,'  var AUTH_USER = null;\n','  var AUTH_USER = null;\n  var phoneNumberRequired = false;\n','phone gate state')
page=p_once(
    page,
    '  function show(name){\n    var screens = document.querySelectorAll(".screen");',
    '  function show(name){\n    if(phoneNumberRequired && name !== "phone-link" && name !== "mfa") name = "phone-link";\n    var screens = document.querySelectorAll(".screen");',
    'navigation phone gate'
)

gate='''  function hasVerifiedPhone(user){
    return !!(user && user.phone && user.phone_confirmed_at);
  }
  function requireVerifiedPhone(){
    if(hasVerifiedPhone(AUTH_USER)){
      phoneNumberRequired = false;
      $("cancelPhoneLinkBtn").style.display = "";
      $("sendPhoneLinkBtn").textContent = "Send verification code";
      return true;
    }
    phoneNumberRequired = true;
    var screen = $("screen-phone-link");
    if(screen){
      var title = screen.querySelector(".screen-title");
      var subtitle = screen.querySelector(".screen-sub");
      if(title) title.textContent = "Phone number required";
      if(subtitle) subtitle.textContent = "Add and verify your phone number to continue. You cannot access Munqidh until this step is complete.";
    }
    $("linkPhone").value = AUTH_USER && AUTH_USER.phone ? AUTH_USER.phone : "";
    $("linkPhoneCode").value = "";
    $("f-link-phone-code").style.display = "none";
    $("verifyPhoneLinkBtn").style.display = "none";
    $("sendPhoneLinkBtn").style.display = "";
    $("sendPhoneLinkBtn").textContent = "Continue with phone verification";
    $("cancelPhoneLinkBtn").style.display = "none";
    show("phone-link");
    toast("A verified phone number is required before using Munqidh.", true);
    return false;
  }

'''
if 'function requireVerifiedPhone()' not in page:
    page=p_once(page,'  function updatePhoneLinkCard(){',gate+'  function updatePhoneLinkCard(){','mandatory phone gate helper')
page=p_once(
    page,
    '  function completeAuthenticatedEntry(){\n    var identity = currentBehaviorIdentity();',
    '  function completeAuthenticatedEntry(){\n    if(!requireVerifiedPhone()) return;\n    var identity = currentBehaviorIdentity();',
    'authenticated entry phone gate'
)

old_signup='''        if(signup.data && signup.data.session){
          AUTH_USER = signup.data.user;
          pendingBehaviorOnCompletion = true;
          var readyAfterSignup = await ensureAccountMfa();
          if(readyAfterSignup){ completeAuthenticatedEntry(); toast("Account created and securely verified"); }
        }else{
          toast("Account created. Check your email and verify the address, then log in.");
          setAuthMode(false);
        }'''
new_signup='''        if(signup.data && signup.data.session){
          AUTH_USER = signup.data.user;
          pendingBehaviorOnCompletion = true;
          if(!requireVerifiedPhone()) return;
          var readyAfterSignup = await ensureAccountMfa();
          if(readyAfterSignup){ completeAuthenticatedEntry(); toast("Account created and securely verified"); }
        }else{
          toast("Account created. Verify your email address. The app will then require you to add and verify a phone number before access.");
          setAuthMode(false);
        }'''
if old_signup in page:
    page=page.replace(old_signup,new_signup,1)
elif 'The app will then require you to add and verify a phone number before access.' not in page:
    raise SystemExit("Could not update signup phone onboarding.")

page=p_once(
    page,
    '        AUTH_USER = signin.data.user;\n        pendingBehaviorOnCompletion = true;\n        var readyAfterSignin = await ensureAccountMfa();',
    '        AUTH_USER = signin.data.user;\n        pendingBehaviorOnCompletion = true;\n        if(!requireVerifiedPhone()) return;\n        var readyAfterSignin = await ensureAccountMfa();',
    'phone gate after login'
)

old_callback='''      setPendingPasswordRecovery(false);
      await supabaseClient.auth.signOut({scope:"local"});
      AUTH_USER = null;
      show("login"); toast("Email verified. You can now sign in.");'''
new_callback='''      setPendingPasswordRecovery(false);
      pendingBehaviorOnCompletion = true;
      if(!requireVerifiedPhone()){
        toast("Email verified. Now add and verify your phone number to activate phone-only sign-in.");
        return;
      }
      phoneNumberRequired = false;
      await supabaseClient.auth.signOut({scope:"local"});
      AUTH_USER = null;
      show("login"); toast("Email verified. You can now sign in with your phone number.");'''
if old_callback in page:
    page=page.replace(old_callback,new_callback,1)
elif 'activate phone-only sign-in' not in page:
    raise SystemExit("Could not update email-confirmation callback.")

old_verify='''      AUTH_USER = result.data && result.data.user ? result.data.user : (await supabaseClient.auth.getUser()).data.user;
      pendingPhoneChange = "";
      $("f-link-phone-code").style.display = "none";'''
new_verify='''      AUTH_USER = result.data && result.data.user ? result.data.user : (await supabaseClient.auth.getUser()).data.user;
      if(!hasVerifiedPhone(AUTH_USER)) throw new Error("Supabase has not confirmed this phone number yet. Enter the SMS code sent to the number.");
      pendingPhoneChange = "";
      phoneNumberRequired = false;
      $("cancelPhoneLinkBtn").style.display = "";
      $("sendPhoneLinkBtn").textContent = "Send verification code";
      var phoneScreen = $("screen-phone-link");
      if(phoneScreen){
        var phoneTitle = phoneScreen.querySelector(".screen-title");
        var phoneSubtitle = phoneScreen.querySelector(".screen-sub");
        if(phoneTitle) phoneTitle.textContent = "Link your phone number";
        if(phoneSubtitle) phoneSubtitle.textContent = "Verify a phone number to use it for future sign-ins with your existing password.";
      }
      $("f-link-phone-code").style.display = "none";'''
if old_verify in page:
    page=page.replace(old_verify,new_verify,1)
elif 'Supabase has not confirmed this phone number yet.' not in page:
    raise SystemExit("Could not enforce confirmed phone after OTP.")

page=page.replace(
    '''      var ready = await ensureAccountMfa();
      if(ready){ show("home"); updatePhoneLinkCard(); }
      toast("Phone number verified and linked to your existing Munqidh account.");''',
    '''      var ready = await ensureAccountMfa();
      if(ready){ completeAuthenticatedEntry(); updatePhoneLinkCard(); }
      toast("Phone number verified and linked to your existing Munqidh account.");''',
    1
)
page=page.replace(
    '''  $("cancelPhoneLinkBtn").addEventListener("click", function(){ pendingPhoneChange = ""; show("home"); });''',
    '''  $("cancelPhoneLinkBtn").addEventListener("click", function(){
    if(phoneNumberRequired){ toast("Add and verify your phone number before continuing.", true); return; }
    pendingPhoneChange = ""; show("home");
  });''',
    1
)
page=page.replace(
    '''  $("loginIdentifierBtn").addEventListener("click", function(){
    setLoginIdentifierMode(loginIdentifierMode === "phone" ? "email" : "phone");
  });
''',
    ""
)
page=page.replace(
    '''  $("cancelMfaBtn").addEventListener("click", async function(){
    pendingMfa = null; pendingMfaAction = null; pendingBehaviorOnCompletion = false;
    try{ if(supabaseClient) await supabaseClient.auth.signOut({scope:"local"}); }catch(ignore){}
    AUTH_USER = null; clearSensitiveViewState(); show("login");
  });''',
    '''  $("cancelMfaBtn").addEventListener("click", async function(){
    pendingMfa = null; pendingMfaAction = null; pendingBehaviorOnCompletion = false;
    if(phoneNumberRequired){
      show("phone-link");
      toast("Complete Authenticator verification to link your phone number.", true);
      return;
    }
    try{ if(supabaseClient) await supabaseClient.auth.signOut({scope:"local"}); }catch(ignore){}
    phoneNumberRequired = false;
    AUTH_USER = null; clearSensitiveViewState(); show("login");
  });''',
    1
)
page=p_once(
    page,
    '      if(AUTH_USER){\n        pendingBehaviorOnCompletion = false;\n        lastActivityAt = Date.now();\n        scheduleIdleTimeout();\n        var readyAfterRestore = await ensureAccountMfa();',
    '      if(AUTH_USER){\n        pendingBehaviorOnCompletion = false;\n        lastActivityAt = Date.now();\n        scheduleIdleTimeout();\n        if(!requireVerifiedPhone()) return;\n        var readyAfterRestore = await ensureAccountMfa();',
    'restored session phone gate'
)

if 'setLoginIdentifierMode' in page or 'signInWithPassword({email:' in page:
    raise SystemExit("Email login path remains.")
if 'signInWithPassword({phone:phone,password:pass})' not in page:
    raise SystemExit("Phone login call missing.")

# Version bump after prior v2.10 patch.
gradle = GRADLE.read_text(encoding="utf-8")
gradle, code_count = re.subn(r"versionCode\s+\d+", "versionCode 22", gradle, count=1)
gradle, name_count = re.subn(r'versionName\s+"[^"]+"', 'versionName "2.11"', gradle, count=1)
if code_count != 1 or name_count != 1:
    raise SystemExit("Could not set Munqidh version 2.11.")

HTML.write_text(page, encoding="utf-8")
GRADLE.write_text(gradle, encoding="utf-8")
print("Munqidh v2.11: phone-only sign-in and mandatory verified phone gate applied.")
print("Email column and existing account email values are unchanged.")
print("Verified phone required on sign-in, signup, restored sessions and email-confirmation callbacks.")
print("Updated version to 2.11 (versionCode 22).")


# Munqidh v2.12: email confirmation + no-SMS phone linking.
# Email ownership is required; a phone number is stored as a login identifier
# but is not presented as independently verified by the app.
page = HTML.read_text(encoding="utf-8")
script = page

def replace_js_function(src, name, next_name, replacement):
    pattern = rf"  async function {re.escape(name)}\([^)]*\)\{{.*?(?=\n  (?:async )?function {re.escape(next_name)}\()"
    updated, count = re.subn(pattern, lambda _m: replacement.rstrip() + "\n\n", src, count=1, flags=re.S)
    if count != 1:
        raise SystemExit(f"Could not safely replace JavaScript function {name}; matches={count}")
    return updated

email_phone_gate = r'''  function hasConfirmedAccountEmail(user){
    return !!(user && user.email && user.email_confirmed_at);
  }
  function hasAccountPhone(user){
    return !!(user && user.phone);
  }
  function requireAccountSetup(){
    if(!AUTH_USER) return false;
    if(!hasConfirmedAccountEmail(AUTH_USER)){
      phoneNumberRequired = true;
      var emailScreen = $("screen-phone-link");
      if(emailScreen){
        var emailTitle = emailScreen.querySelector(".screen-title");
        var emailSubtitle = emailScreen.querySelector(".screen-sub");
        if(emailTitle) emailTitle.textContent = "Confirm your email address";
        if(emailSubtitle) emailSubtitle.textContent = "Confirm the email address registered to this account before adding a phone number or opening Munqidh.";
      }
      $("linkPhone").value = "";
      $("f-link-phone-code").style.display = "none";
      $("verifyPhoneLinkBtn").style.display = "none";
      $("sendPhoneLinkBtn").style.display = "none";
      $("cancelPhoneLinkBtn").style.display = "none";
      show("phone-link");
      toast("Confirm your account email before continuing.", true);
      return false;
    }
    if(hasAccountPhone(AUTH_USER)){
      phoneNumberRequired = false;
      $("cancelPhoneLinkBtn").style.display = "";
      $("sendPhoneLinkBtn").textContent = "Save phone number";
      return true;
    }
    phoneNumberRequired = true;
    var screen = $("screen-phone-link");
    if(screen){
      var title = screen.querySelector(".screen-title");
      var subtitle = screen.querySelector(".screen-sub");
      if(title) title.textContent = "Add your phone number";
      if(subtitle) subtitle.textContent = "Your email has been confirmed. Add a phone number to use as your sign-in identifier. The number itself is not independently verified.";
    }
    $("linkPhone").value = AUTH_USER.phone || "";
    $("linkPhoneCode").value = "";
    $("f-link-phone-code").style.display = "none";
    $("verifyPhoneLinkBtn").style.display = "none";
    $("sendPhoneLinkBtn").style.display = "";
    $("sendPhoneLinkBtn").textContent = "Save phone number";
    $("cancelPhoneLinkBtn").style.display = "none";
    show("phone-link");
    toast("Add a phone number to activate phone-and-password sign-in.", true);
    return false;
  }

'''
gate_pattern = r"  function hasVerifiedPhone\(user\)\{.*?\n  \}\n\n  function updatePhoneLinkCard"
script2, n = re.subn(gate_pattern, lambda _m: email_phone_gate + "  function updatePhoneLinkCard", script, count=1, flags=re.S)
if n != 1:
    raise SystemExit(f"Could not replace legacy verified-phone gate; matches={n}")
script = script2

new_card = r'''  function updatePhoneLinkCard(){
    var status = $("phoneLinkStatus"), description = $("phoneLinkDescription"), button = $("managePhoneBtn");
    if(!status || !description || !button) return;
    var user = AUTH_USER || {};
    var hasPhone = !!user.phone;
    status.textContent = hasPhone ? "Phone number added" : "Phone number not added";
    description.textContent = hasPhone
      ? ("Sign-in number: " + user.phone + ". This number is an account identifier and is not independently verified.")
      : "Add a phone number to sign in with your phone and password. Your confirmed email remains the account recovery address.";
    button.textContent = hasPhone ? "Change phone number" : "Add phone number";
  }
'''
script2, n = re.subn(r"  function updatePhoneLinkCard\(\)\{.*?\n  \}\n\n  function validEmail", lambda _m: new_card + "\n  function validEmail", script, count=1, flags=re.S)
if n != 1:
    raise SystemExit(f"Could not replace phone status card; matches={n}")
script = script2

# Every route into the authenticated app now requires a confirmed email and a
# phone value; it intentionally does not inspect phone_confirmed_at.
script, n = re.subn(r"requireVerifiedPhone\(\)", "requireAccountSetup()", script)
if n < 3:
    raise SystemExit(f"Expected to replace the legacy account gate at least 3 times; found {n}")

new_begin = r'''  async function beginPhoneLinkOtpAfterAal2(){
    if(!AUTH_USER || !supabaseClient) throw new Error("Please sign in again.");
    if(!hasConfirmedAccountEmail(AUTH_USER)) throw new Error("Confirm your email address before saving a phone number.");
    if(!pendingPhoneChange) throw new Error("Enter the phone number first.");
    var result = await supabaseClient.auth.updateUser({phone:pendingPhoneChange});
    if(result.error) throw result.error;
    var refreshed = await supabaseClient.auth.getUser();
    if(refreshed.error) throw refreshed.error;
    AUTH_USER = refreshed.data && refreshed.data.user ? refreshed.data.user : result.data.user;
    if(!AUTH_USER || AUTH_USER.phone !== pendingPhoneChange){
      throw new Error("The phone number was not saved. Make sure Supabase Phone authentication is enabled and phone confirmation is disabled.");
    }
    pendingPhoneChange = "";
    phoneNumberRequired = false;
    $("f-link-phone-code").style.display = "none";
    $("verifyPhoneLinkBtn").style.display = "none";
    $("sendPhoneLinkBtn").style.display = "";
    $("sendPhoneLinkBtn").textContent = "Save phone number";
    $("cancelPhoneLinkBtn").style.display = "";
    var phoneScreen = $("screen-phone-link");
    if(phoneScreen){
      var title = phoneScreen.querySelector(".screen-title");
      var subtitle = phoneScreen.querySelector(".screen-sub");
      if(title) title.textContent = "Phone number added";
      if(subtitle) subtitle.textContent = "Your email is confirmed. Your phone number is saved as a sign-in identifier, not as independently verified identity information.";
    }
    updatePhoneLinkCard();
    completeAuthenticatedEntry();
    toast("Phone number added. Use it with your password on future sign-ins. The email address remains your confirmed recovery address.");
  }'''
script = replace_js_function(script, "beginPhoneLinkOtpAfterAal2", "sendPhoneLinkOtp", new_begin)

new_send = r'''  async function sendPhoneLinkOtp(){
    if(!AUTH_USER || !supabaseClient){ toast("Sign in before adding a phone number.", true); show("login"); return; }
    if(!hasConfirmedAccountEmail(AUTH_USER)){ toast("Confirm your account email before adding a phone number.", true); return; }
    var phone = normalizeMunqidhPhone($("linkPhone").value);
    $("f-link-phone").classList.toggle("invalid", !phone);
    if(!phone){ toast("Enter a valid number. Numbers without a country code are treated as Yemen (+967).", true); return; }
    pendingPhoneChange = phone;
    var button = $("sendPhoneLinkBtn"); button.disabled = true;
    try{
      var ready = await ensureAccountMfa("linkPhone");
      if(ready) await beginPhoneLinkOtpAfterAal2();
    }catch(error){ toast(authErrorMessage(error), true); }
    finally{ button.disabled = false; }
  }'''
script = replace_js_function(script, "sendPhoneLinkOtp", "verifyPhoneLink", new_send)

new_verify = r'''  async function verifyPhoneLink(){
    toast("Phone numbers are added without SMS verification. Confirmed email and Authenticator are used for account protection.", true);
  }'''
script = replace_js_function(script, "verifyPhoneLink", "handleAuth", new_verify)

# The phone-link screen no longer displays any SMS instructions or OTP input.
script = script.replace(
    'Your email remains saved on your account for recovery and account notices. Phone verification is required to continue. SMS delivery must be enabled by the Munqidh authentication administrator.',
    'Your email address must be confirmed. Your phone number is saved as a sign-in identifier and is not independently verified.'
)
script = script.replace(
    'Your email remains saved on your account for recovery and account notices. Phone verification is required to continue.',
    'Your email address must be confirmed. Your phone number is saved as a sign-in identifier and is not independently verified.'
)
script = script.replace(
    'Add and verify your phone number to activate phone-only sign-in.',
    'Add your phone number to activate phone-only sign-in. No SMS is sent.'
)
script = script.replace(
    'Email verified. Now add and verify your phone number to activate phone-only sign-in.',
    'Email verified. Now add a phone number to activate phone-only sign-in.'
)
script = script.replace(
    'The app will then require you to add and verify a phone number before access.',
    'The app will then ask you to add a phone number before access. No SMS is sent.'
)
script = script.replace(
    'A verified phone number is required before using Munqidh.',
    'A phone number is required for phone-and-password sign-in.'
)
script = script.replace(
    'Continue with phone verification',
    'Save phone number'
)
script = script.replace(
    'Phone number verified',
    'Phone number added'
)
script = script.replace(
    'verified phone number',
    'phone number'
)
script = script.replace(
    'phone verification',
    'phone setup'
)
script = script.replace(
    'Create your secure Munqidh identity with your email. A phone number is required before using the app.',
    'Create your account with your email address and confirm it. Then add a phone number to use for future sign-ins.'
)
script = script.replace(
    'Sign in with your phone number and password.',
    'Sign in with your phone number and password. Your confirmed email is kept for account recovery.'
)
script = script.replace(
    'Phone sign-in requires a verified number. Existing accounts can use email login until a phone number is linked and verified.',
    'Confirm your email address to activate your account. Sign in with your phone number and password; Authenticator provides additional protection.'
)
script = script.replace(
    'Phone sign-in is not enabled on the Munqidh authentication server yet. The administrator must enable Phone authentication and configure SMS delivery.',
    'Phone sign-in is not enabled on the Munqidh authentication server. The administrator must enable the Phone provider in Supabase Auth.'
)
script = script.replace(
    'Verify your phone number before signing in.',
    'This phone number is not available for sign-in. Contact the Munqidh administrator.'
)

# Keep the email-only recovery control; normal sign-in still submits phone/password.
# Ensure the signup form remains email-based and the phone field is not shown there.
if 'signInWithPassword({phone:phone,password:pass})' not in script:
    raise SystemExit("Phone/password sign-in call is missing.")
if 'signInWithPassword({email:email,password:pass})' in script:
    raise SystemExit("Email/password login path unexpectedly remains.")
if 'signUp({email:email,password:pass' not in script and 'signUp({email:email,password:pass,' not in script:
    # The source may use an options object after the password; check a safe marker.
    if 'auth.signUp({' not in script or 'email:email' not in script:
        raise SystemExit("Email-based account registration is missing.")
if 'email_confirmed_at' not in script:
    raise SystemExit("Confirmed-email gate was not installed.")
if 'phone_confirmed_at' in script:
    raise SystemExit("App still references phone_confirmed_at; phone must not be represented as independently verified.")
if 'verifyOtp({phone:pendingPhoneChange' in script:
    raise SystemExit("SMS phone-change verification call remains.")
if 'updateUser({phone:pendingPhoneChange})' not in script:
    raise SystemExit("Phone number update call is missing.")

# Bump app version for the no-SMS phone-linking and confirmed-email requirement.
gradle = GRADLE.read_text(encoding="utf-8")
gradle, code_count = re.subn(r"versionCode\s+\d+", "versionCode 23", gradle, count=1)
gradle, name_count = re.subn(r'versionName\s+"[^"]+"', 'versionName "2.12"', gradle, count=1)
if code_count != 1 or name_count != 1:
    raise SystemExit("Could not set Munqidh versionCode 23 / versionName 2.12.")

HTML.write_text(script, encoding="utf-8")
GRADLE.write_text(gradle, encoding="utf-8")

print("Munqidh v2.12: email confirmation is required for account setup.")
print("Phone login remains phone + password; email login is not available.")
print("Phone numbers are added without SMS and are not represented as independently verified.")
print("Email remains stored in Supabase Auth and is used for recovery.")
print("TOTP Authenticator and AAL2 checks remain required.")
print("Updated version to 2.12 (versionCode 23).")
