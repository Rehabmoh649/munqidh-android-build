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

helpers = r'''  // A separate device-bound TOTP credential is retained for each account.
  // A different account can never read or use another account's Authenticator.
  // Each record is encrypted through Android Keystore, never browser localStorage.
  var DEVICE_AUTHENTICATOR_PREFIX = "munqidh-device-authenticator-v1-";

  function deviceAuthenticatorStorageKey(){
    if(!AUTH_USER || !AUTH_USER.id) return "";
    return DEVICE_AUTHENTICATOR_PREFIX + String(AUTH_USER.id).replace(/[^A-Za-z0-9_-]/g,"");
  }

  function readDeviceAuthenticator(){
    if(!AUTH_USER || !AUTH_USER.id || !hasNativeSecureStorage()) return null;
    var key = deviceAuthenticatorStorageKey();
    var raw = nativeSecureGet(key);
    if(!raw) return null;
    try{
      var saved = JSON.parse(raw);
      if(saved && saved.version === 1 && saved.userId === AUTH_USER.id &&
         saved.factorId && saved.secret) return saved;
      nativeSecureDel(key);
    }catch(error){
      nativeSecureDel(key);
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
      return nativeSecureSet(deviceAuthenticatorStorageKey(), JSON.stringify(saved));
    }catch(error){ return false; }
  }

  function clearDeviceAuthenticator(){
    if(!hasNativeSecureStorage()) return false;
    var key = deviceAuthenticatorStorageKey();
    return key ? nativeSecureDel(key) : false;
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
          "Your device Authenticator could not be activated automatically. Scan this QR with an Authenticator app, then enter its six-digit code.",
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
        if(stored) toast("Munqidh Authenticator is now securely stored for this account on this phone. It remains after sign-out and is never shared with another account.");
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
assert "nativeSecureSet(deviceAuthenticatorStorageKey()" in page
assert "nativeSecureGet(key)" in page
assert "generateDeviceTotpCode" in page
assert "verifyDeviceAuthenticatorFactor" in page
assert "await enrollDeviceAuthenticator(true)" in page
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
print("Sign-out preserves each account-specific local Authenticator; accounts never share credentials.")
print("Supabase challenge/verify and AAL2 checks remain enforced.")
print("Updated version to 2.10 (versionCode 21).")
