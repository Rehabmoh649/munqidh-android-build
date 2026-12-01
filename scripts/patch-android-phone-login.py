from pathlib import Path
import re

PROJECT = Path('extracted/munqidh-android')
APP = PROJECT / 'app'
HTML = APP / 'src/main/assets/index.html'
MAIN = APP / 'src/main/java/com/munqidh/app/MainActivity.java'
GRADLE = APP / 'build.gradle'

page = HTML.read_text(encoding='utf-8')
java = MAIN.read_text(encoding='utf-8')
gradle = GRADLE.read_text(encoding='utf-8')


def once(source: str, old: str, new: str, label: str) -> str:
    count = source.count(old)
    if count != 1:
        raise SystemExit(f'{label}: expected exactly one match, found {count}')
    return source.replace(old, new, 1)


# Phone/password becomes the default login. Email remains available for
# accounts created before their phone number has been verified.
if 'id="inPhone"' not in page:
    page = once(
        page,
        '''        <div class="field" id="f-email" style="margin-top:0">''',
        '''        <div class="field" id="f-phone" style="margin-top:0">
          <label for="inPhone">Phone number</label>
          <input id="inPhone" type="tel" inputmode="tel" autocomplete="tel" placeholder="+967 7XX XXX XXX">
          <div class="err" role="alert">Enter a valid phone number with its country code.</div>
          <button class="btn btn-ghost" id="choosePhoneBtn" type="button" style="margin-top:6px">Choose number from this phone</button>
        </div>
        <div class="field" id="f-email" style="margin-top:0;display:none">''',
        'phone login field',
    )

if 'id="loginIdentifierBtn"' not in page:
    page = once(
        page,
        '''      <button class="btn btn-primary" id="loginBtn" style="margin-top:16px">Log in</button>''',
        '''      <button class="btn btn-primary" id="loginBtn" style="margin-top:16px">Log in</button>
      <button class="btn btn-ghost" id="loginIdentifierBtn" type="button">Use email instead</button>''',
        'login identifier toggle',
    )

if 'Phone sign-in requires a verified number.' not in page:
    page = page.replace(
        '      <p class="footnote">Secure sign-in is provided by your organization\'s Munqidh identity service. Email verification is required.</p>',
        '      <p class="footnote">Phone sign-in requires a verified number. Existing accounts can use email login until a phone number is linked and verified.</p>',
        1,
    )

phone_screen = '''
    <!-- ============ LINK PHONE NUMBER ============ -->
    <section class="screen" id="screen-phone-link" aria-label="Link phone number">
      <h1 class="screen-title">Link your phone number</h1>
      <p class="screen-sub">Verify a phone number to use it for future sign-ins with your existing password.</p>
      <div class="card" style="margin-top:20px">
        <div class="field" id="f-link-phone" style="margin-top:0">
          <label for="linkPhone">Phone number</label>
          <input id="linkPhone" type="tel" inputmode="tel" autocomplete="tel" placeholder="+967 7XX XXX XXX">
          <div class="err" role="alert">Enter a valid phone number with its country code.</div>
          <button class="btn btn-ghost" id="chooseLinkPhoneBtn" type="button" style="margin-top:6px">Choose number from this phone</button>
        </div>
        <div class="field" id="f-link-phone-code" style="display:none">
          <label for="linkPhoneCode">SMS verification code</label>
          <input id="linkPhoneCode" type="text" inputmode="numeric" autocomplete="one-time-code" maxlength="6" placeholder="000000">
          <div class="err" role="alert">Enter the six-digit code sent to your phone.</div>
        </div>
      </div>
      <button class="btn btn-primary" id="sendPhoneLinkBtn" style="margin-top:18px">Send verification code</button>
      <button class="btn btn-primary" id="verifyPhoneLinkBtn" style="margin-top:18px;display:none">Verify and link phone</button>
      <button class="btn btn-ghost" id="cancelPhoneLinkBtn">Cancel</button>
      <p class="footnote">Your current email login remains available until this phone number is verified. SMS delivery must be enabled by the Munqidh authentication administrator.</p>
    </section>
'''
if 'id="screen-phone-link"' not in page:
    page = once(
        page,
        '    <!-- ============ CLINICIAN MFA ============ -->',
        phone_screen + '\n    <!-- ============ CLINICIAN MFA ============ -->',
        'phone linking screen',
    )

phone_card = '''
      <div class="card" id="phoneLinkCard" style="margin-top:16px">
        <b id="phoneLinkStatus">Phone sign-in is not set up</b>
        <p class="footnote" id="phoneLinkDescription">Link and verify your phone number to use it with your existing password.</p>
        <button class="btn btn-outline" id="managePhoneBtn" style="margin-top:12px">Link phone number</button>
      </div>
'''
if 'id="phoneLinkCard"' not in page:
    page = once(
        page,
        '      <button class="resume" id="resumeBtn">',
        phone_card + '\n      <button class="resume" id="resumeBtn">',
        'home phone linking card',
    )

# Android Phone Number Hint is user-initiated and permissionless; manual entry
# remains available when Play Services cannot supply a number.
if 'function requestMunqidhPhoneHint' not in page:
    anchor = r'  function validEmail(v){ return /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(v); }'
    helpers = r'''  var loginIdentifierMode = "phone";
  var pendingPhoneChange = "";
  var pendingPhoneHintTarget = "inPhone";

  function normalizeMunqidhPhone(raw){
    var value = String(raw || "").trim().replace(/[\s().-]/g, "");
    if(value.indexOf("00") === 0) value = "+" + value.substring(2);
    if(value.charAt(0) !== "+"){
      var digits = value.replace(/\D/g, "");
      if(digits.indexOf("967") === 0) value = "+" + digits;
      else {
        if(digits.charAt(0) === "0") digits = digits.substring(1);
        value = "+967" + digits;
      }
    }
    return /^\+[1-9]\d{7,14}$/.test(value) ? value : "";
  }

  function requestMunqidhPhoneHint(targetId){
    pendingPhoneHintTarget = targetId;
    if(window.AndroidPhoneHint && typeof window.AndroidPhoneHint.requestPhoneNumberHint === "function"){
      window.AndroidPhoneHint.requestPhoneNumberHint();
    }else{
      toast("Automatic number selection is available in the Android app. Enter the number manually if it is unavailable.", true);
      var input = $(targetId); if(input) input.focus();
    }
  }

  window.onMunqidhPhoneHint = function(phone){
    var input = $(pendingPhoneHintTarget);
    if(!input) return;
    input.value = String(phone || "");
    input.dispatchEvent(new Event("input", {bubbles:true}));
    toast(input.value ? "Phone number selected. Confirm it before continuing." : "No phone number was supplied. Enter it manually.", !input.value);
  };
  window.onMunqidhPhoneHintUnavailable = function(){
    var input = $(pendingPhoneHintTarget); if(input) input.focus();
    toast("Android could not provide a phone number. Enter it manually, including the country code.", true);
  };

  function currentBehaviorIdentity(){
    return AUTH_USER ? (AUTH_USER.email || AUTH_USER.phone || AUTH_USER.id || "") : "";
  }

  function updatePhoneLinkCard(){
    var status = $("phoneLinkStatus"), description = $("phoneLinkDescription"), button = $("managePhoneBtn");
    if(!status || !description || !button) return;
    var user = AUTH_USER || {};
    var verified = !!(user.phone && user.phone_confirmed_at);
    status.textContent = verified ? "Phone number verified" : "Phone sign-in is not set up";
    description.textContent = verified
      ? ("Verified number: " + user.phone + ". You can update it after confirming the new number.")
      : "Link and verify your phone number to use it with your existing password. Until then, use email sign-in.";
    button.textContent = verified ? "Change phone number" : "Link phone number";
  }

  function setLoginIdentifierMode(mode){
    loginIdentifierMode = mode === "email" ? "email" : "phone";
    setAuthMode(false);
  }

'''
    page = once(page, anchor, helpers + anchor, 'phone login helpers')

old_mode = '''  function setAuthMode(signup){
    signupMode = signup;
    $("loginTitle").textContent = signup ? "Create your account" : "Welcome back";
    $("loginSub").textContent = signup
      ? "Create your secure Munqidh identity. Verify your email to continue."
      : "Sign in to your Munqidh medical identity.";
    $("loginBtn").textContent = signup ? "Create account" : "Log in";
    $("switchAuthBtn").textContent = signup
      ? "Already have an account? Log in"
      : "New to Munqidh? Create an account";
    $("inPass").setAttribute("autocomplete", signup ? "new-password" : "current-password");
    $("inPass").placeholder = signup ? "At least 12 characters" : "Your password";
    ["f-email","f-pass"].forEach(function(f){ $(f).classList.remove("invalid"); });
  }
'''
new_mode = '''  function setAuthMode(signup){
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
if old_mode in page:
    page = page.replace(old_mode, new_mode, 1)
elif 'var useEmail = signup || loginIdentifierMode === "email";' not in page:
    raise SystemExit('setAuthMode block not found')

if 'Phone sign-in is not enabled on the Munqidh authentication server' not in page:
    page = once(
        page,
        '    if(/invalid login credentials/i.test(message)) return "Email or password is incorrect.";\n',
        '''    if(/phone.*not enabled|phone provider.*disabled|phone signups are disabled|sms provider/i.test(message)) return "Phone sign-in is not enabled on the Munqidh authentication server yet. The administrator must enable Phone authentication and configure SMS delivery.";
    if(/phone not confirmed|phone.*not confirmed/i.test(message)) return "Verify your phone number before signing in.";
    if(/invalid login credentials/i.test(message)) return loginIdentifierMode === "phone" ? "Phone number or password is incorrect." : "Email or password is incorrect.";
''',
        'phone auth error messages',
    )

old_auth_start = '''    var email = $("inEmail").value.trim().toLowerCase();
    var pass = $("inPass").value;
    var ok = true;
    $("f-email").classList.toggle("invalid", !validEmail(email));
    if(!validEmail(email)) ok = false;
'''
new_auth_start = '''    var usePhone = !signupMode && loginIdentifierMode === "phone";
    var email = $("inEmail").value.trim().toLowerCase();
    var phone = normalizeMunqidhPhone($("inPhone").value);
    var pass = $("inPass").value;
    var ok = true;
    if(usePhone){
      $("f-phone").classList.toggle("invalid", !phone);
      if(!phone) ok = false;
    }else{
      $("f-email").classList.toggle("invalid", !validEmail(email));
      if(!validEmail(email)) ok = false;
    }
'''
if old_auth_start in page:
    page = page.replace(old_auth_start, new_auth_start, 1)
elif 'var usePhone = !signupMode && loginIdentifierMode === "phone";' not in page:
    raise SystemExit('Login validation block not found')

old_signin = '          var signin = await supabaseClient.auth.signInWithPassword({email:email,password:pass});'
new_signin = '''          var signin = usePhone
            ? await supabaseClient.auth.signInWithPassword({phone:phone,password:pass})
            : await supabaseClient.auth.signInWithPassword({email:email,password:pass});'''
if old_signin in page:
    page = page.replace(old_signin, new_signin, 1)
elif 'signInWithPassword({phone:phone,password:pass})' not in page:
    raise SystemExit('Email sign-in call not found')

if 'async function beginPhoneLinkOtpAfterAal2' not in page:
    phone_functions = r'''  async function beginPhoneLinkOtpAfterAal2(){
    if(!AUTH_USER || !supabaseClient) throw new Error("Please sign in again.");
    if(!pendingPhoneChange) throw new Error("Enter the phone number first.");
    var result = await supabaseClient.auth.updateUser({phone:pendingPhoneChange});
    if(result.error) throw result.error;
    show("phone-link");
    $("f-link-phone-code").style.display = "";
    $("sendPhoneLinkBtn").style.display = "none";
    $("verifyPhoneLinkBtn").style.display = "";
    $("linkPhoneCode").value = "";
    toast("A verification code was requested. Enter the SMS code to link this number.");
  }

  async function sendPhoneLinkOtp(){
    if(!AUTH_USER || !supabaseClient){ toast("Sign in before linking a phone number.", true); show("login"); return; }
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
  }

  async function verifyPhoneLink(){
    if(!pendingPhoneChange || !supabaseClient || !AUTH_USER){ toast("Request a new verification code first.", true); return; }
    var code = $("linkPhoneCode").value.trim();
    $("f-link-phone-code").classList.toggle("invalid", !/^\d{6}$/.test(code));
    if(!/^\d{6}$/.test(code)){ toast("Enter the six-digit SMS code.", true); return; }
    var button = $("verifyPhoneLinkBtn"); button.disabled = true;
    try{
      var result = await supabaseClient.auth.verifyOtp({phone:pendingPhoneChange,token:code,type:"phone_change"});
      if(result.error) throw result.error;
      AUTH_USER = result.data && result.data.user ? result.data.user : (await supabaseClient.auth.getUser()).data.user;
      pendingPhoneChange = "";
      $("f-link-phone-code").style.display = "none";
      $("verifyPhoneLinkBtn").style.display = "none";
      $("sendPhoneLinkBtn").style.display = "";
      updatePhoneLinkCard();
      var ready = await ensureAccountMfa();
      if(ready){ show("home"); updatePhoneLinkCard(); }
      toast("Phone number verified and linked to your existing Munqidh account.");
    }catch(error){ toast(authErrorMessage(error), true); }
    finally{ button.disabled = false; }
  }

'''
    page = once(
        page,
        '  async function handleAuth(){',
        phone_functions + '  async function handleAuth(){',
        'phone link functions',
    )

old_mfa_action = '''      if(action === "updatePassword"){
        await applyPasswordUpdateAfterAal2();
        return;
      }
      completeAuthenticatedEntry();'''
new_mfa_action = '''      if(action === "updatePassword"){
        await applyPasswordUpdateAfterAal2();
        return;
      }
      if(action === "linkPhone"){
        await beginPhoneLinkOtpAfterAal2();
        return;
      }
      completeAuthenticatedEntry();'''
if old_mfa_action in page:
    page = page.replace(old_mfa_action, new_mfa_action, 1)
elif 'if(action === "linkPhone")' not in page:
    raise SystemExit('post-MFA action continuation not found')

# Treat the phone field like the old email field in the local interaction
# sample. The user's typed characters and coordinates are never stored.
page = page.replace(
    '      return target && (target.id === "inEmail" || target.id === "inPass") ? target.id : null;',
    '      if(target && target.id === "inPhone") return "inEmail";\n      return target && (target.id === "inEmail" || target.id === "inPass") ? target.id : null;',
    1,
)
page = page.replace(
    'type your email and password normally instead of using autofill or paste.',
    'type your phone number or email and password normally instead of using autofill or paste.',
)
page = page.replace(
    'Type both fields normally next time; avoid autofill or paste during enrollment.',
    'Type your phone number or email and password normally next time; avoid autofill or paste during enrollment.',
)
page = page.replace(
    'updateBehaviorPanel(AUTH_USER && AUTH_USER.email);',
    'updateBehaviorPanel(currentBehaviorIdentity());',
)
page = page.replace(
    'updateBehaviorPanel(AUTH_USER.email);',
    'updateBehaviorPanel(currentBehaviorIdentity());',
)

old_behavior_entry = '''  function completeAuthenticatedEntry(){
    var email = AUTH_USER && AUTH_USER.email ? AUTH_USER.email : "";
    var behavior = null;
    if(pendingBehaviorOnCompletion && email){
      behavior = BehaviorBiometrics.processSuccessfulSignIn(email);
    }
    pendingBehaviorOnCompletion = false;
    show("home");
    updateBehaviorPanel(email);'''
new_behavior_entry = '''  function completeAuthenticatedEntry(){
    var identity = currentBehaviorIdentity();
    var behavior = null;
    if(pendingBehaviorOnCompletion && identity){
      behavior = BehaviorBiometrics.processSuccessfulSignIn(identity);
    }
    pendingBehaviorOnCompletion = false;
    show("home");
    updateBehaviorPanel(identity);
    updatePhoneLinkCard();'''
if old_behavior_entry in page:
    page = page.replace(old_behavior_entry, new_behavior_entry, 1)
elif 'var identity = currentBehaviorIdentity();' not in page:
    raise SystemExit('completeAuthenticatedEntry block not found')

old_forgot = '''  $("forgotPasswordBtn").addEventListener("click", async function(){
    if(!authConfigReady || !supabaseClient){ toast("Authentication service is not configured", true); return; }
    var email = $("inEmail").value.trim().toLowerCase();'''
new_forgot = '''  $("forgotPasswordBtn").addEventListener("click", async function(){
    if(!signupMode && loginIdentifierMode === "phone"){
      setLoginIdentifierMode("email");
      toast("Password recovery currently uses your registered email. Enter it to receive a reset link.");
      return;
    }
    if(!authConfigReady || !supabaseClient){ toast("Authentication service is not configured", true); return; }
    var email = $("inEmail").value.trim().toLowerCase();'''
if old_forgot in page:
    page = page.replace(old_forgot, new_forgot, 1)
elif 'Password recovery currently uses your registered email' not in page:
    raise SystemExit('forgot password handler not found')

if '$("choosePhoneBtn").addEventListener' not in page:
    page = once(
        page,
        '  $("switchAuthBtn").addEventListener("click", function(){ setAuthMode(!signupMode); });',
        '''  $("switchAuthBtn").addEventListener("click", function(){ setAuthMode(!signupMode); });
  $("loginIdentifierBtn").addEventListener("click", function(){
    setLoginIdentifierMode(loginIdentifierMode === "phone" ? "email" : "phone");
  });
  $("choosePhoneBtn").addEventListener("click", function(){ requestMunqidhPhoneHint("inPhone"); });
  $("inPhone").addEventListener("keydown", function(e){ if(e.key === "Enter") handleAuth(); });
  $("managePhoneBtn").addEventListener("click", function(){
    pendingPhoneChange = "";
    $("linkPhone").value = AUTH_USER && AUTH_USER.phone ? AUTH_USER.phone : "";
    $("linkPhoneCode").value = "";
    $("f-link-phone-code").style.display = "none";
    $("verifyPhoneLinkBtn").style.display = "none";
    $("sendPhoneLinkBtn").style.display = "";
    show("phone-link");
  });
  $("chooseLinkPhoneBtn").addEventListener("click", function(){ requestMunqidhPhoneHint("linkPhone"); });
  $("sendPhoneLinkBtn").addEventListener("click", sendPhoneLinkOtp);
  $("verifyPhoneLinkBtn").addEventListener("click", verifyPhoneLink);
  $("linkPhoneCode").addEventListener("keydown", function(e){ if(e.key === "Enter") verifyPhoneLink(); });
  $("cancelPhoneLinkBtn").addEventListener("click", function(){ pendingPhoneChange = ""; show("home"); });''',
        'phone action handlers',
    )

page = page.replace(
    '          updateBehaviorPanel(currentBehaviorIdentity());\n          await updateResumeButton();',
    '          updateBehaviorPanel(currentBehaviorIdentity());\n          updatePhoneLinkCard();\n          await updateResumeButton();',
    1,
)

page = page.replace(
    'var backTarget = { create:"home", pass:"home", scan:"home", form:"scan", reset:"login" };',
    'var backTarget = { create:"home", pass:"home", scan:"home", form:"scan", reset:"login", "phone-link":"home" };',
    1,
)
page = page.replace(
    '    $("inEmail").value = ""; $("inPass").value = "";',
    '''    $("inEmail").value = ""; $("inPhone").value = ""; $("inPass").value = "";
    loginIdentifierMode = "phone";''',
    1,
)

assert 'signInWithPassword({phone:phone,password:pass})' in page
assert 'signInWithPassword({email:email,password:pass})' in page
assert 'verifyOtp({phone:pendingPhoneChange,token:code,type:"phone_change"})' in page
assert 'updateUser({phone:pendingPhoneChange})' in page
assert 'id="screen-phone-link"' in page
assert 'id="choosePhoneBtn"' in page and 'id="loginIdentifierBtn"' in page
assert 'currentBehaviorIdentity()' in page

# Android system Phone Number Hint. The system presents the available number
# to the user; the app never requests READ_PHONE_NUMBERS or READ_SMS.
if 'play-services-auth:22.0.0' not in gradle:
    gradle = once(
        gradle,
        'dependencies {\n',
        "dependencies {\n    implementation 'com.google.android.gms:play-services-auth:22.0.0'\n",
        'Phone Number Hint dependency',
    )

imports_anchor = 'import android.webkit.WebView;'
if 'GetPhoneNumberHintIntentRequest' not in java:
    java = once(
        java,
        imports_anchor,
        imports_anchor + '''

import com.google.android.gms.auth.api.identity.GetPhoneNumberHintIntentRequest;
import com.google.android.gms.auth.api.identity.Identity;''',
        'Phone Number Hint imports',
    )

if 'PHONE_HINT_REQUEST_CODE' not in java:
    java = once(
        java,
        '    private static final String APP_URL = "https://appassets.androidplatform.net/assets/index.html";\n',
        '    private static final String APP_URL = "https://appassets.androidplatform.net/assets/index.html";\n    private static final int PHONE_HINT_REQUEST_CODE = 7413;\n',
        'Phone Number Hint request code',
    )

if 'new PhoneHintBridge()' not in java:
    java = once(
        java,
        '        webView.addJavascriptInterface(new StorageBridge(), "AndroidStorage");\n',
        '        webView.addJavascriptInterface(new StorageBridge(), "AndroidStorage");\n        webView.addJavascriptInterface(new PhoneHintBridge(), "AndroidPhoneHint");\n',
        'Phone Number Hint bridge registration',
    )

old_result = '''    protected void onActivityResult(int requestCode, int resultCode, Intent data) {
        super.onActivityResult(requestCode, resultCode, data);
        IntentResult result = IntentIntegrator.parseActivityResult(requestCode, resultCode, data);'''
new_result = '''    protected void onActivityResult(int requestCode, int resultCode, Intent data) {
        super.onActivityResult(requestCode, resultCode, data);
        if (requestCode == PHONE_HINT_REQUEST_CODE) {
            if (resultCode == RESULT_OK && data != null) {
                try {
                    String selectedPhone = Identity.getSignInClient(this).getPhoneNumberFromIntent(data);
                    dispatchPhoneNumberHint(selectedPhone);
                } catch (Exception error) {
                    dispatchPhoneNumberHintUnavailable();
                }
            } else {
                dispatchPhoneNumberHintUnavailable();
            }
            return;
        }
        IntentResult result = IntentIntegrator.parseActivityResult(requestCode, resultCode, data);'''
if old_result in java:
    java = java.replace(old_result, new_result, 1)
elif 'dispatchPhoneNumberHint(selectedPhone);' not in java:
    raise SystemExit('Existing QR onActivityResult method not found')

if 'private class PhoneHintBridge' not in java:
    methods = r'''    private void dispatchPhoneNumberHint(String phone) {
        if (webView == null) return;
        final String value = org.json.JSONObject.quote(phone == null ? "" : phone);
        webView.post(() -> webView.evaluateJavascript(
                "(function(){if(window.onMunqidhPhoneHint){window.onMunqidhPhoneHint(" + value + ");}})();",
                null
        ));
    }

    private void dispatchPhoneNumberHintUnavailable() {
        if (webView == null) return;
        webView.post(() -> webView.evaluateJavascript(
                "(function(){if(window.onMunqidhPhoneHintUnavailable){window.onMunqidhPhoneHintUnavailable();}})();",
                null
        ));
    }

    private class PhoneHintBridge {
        @JavascriptInterface
        public void requestPhoneNumberHint() {
            runOnUiThread(() -> {
                try {
                    GetPhoneNumberHintIntentRequest request =
                            GetPhoneNumberHintIntentRequest.builder().build();
                    Identity.getSignInClient(MainActivity.this)
                            .getPhoneNumberHintIntent(request)
                            .addOnSuccessListener(pendingIntent -> {
                                try {
                                    startIntentSenderForResult(
                                            pendingIntent.getIntentSender(),
                                            PHONE_HINT_REQUEST_CODE,
                                            null, 0, 0, 0
                                    );
                                } catch (Exception error) {
                                    dispatchPhoneNumberHintUnavailable();
                                }
                            })
                            .addOnFailureListener(error -> dispatchPhoneNumberHintUnavailable());
                } catch (Exception error) {
                    dispatchPhoneNumberHintUnavailable();
                }
            });
        }
    }

'''
    java = once(
        java,
        '    private class StorageBridge {',
        methods + '    private class StorageBridge {',
        'native Phone Number Hint methods',
    )

assert 'new PhoneHintBridge()' in java
assert 'getPhoneNumberFromIntent(data)' in java
assert 'startIntentSenderForResult(' in java
assert 'android.permission.READ_PHONE_NUMBERS' not in java

gradle, code_count = re.subn(r'versionCode\s+\d+', 'versionCode 18', gradle, count=1)
gradle, name_count = re.subn(r'versionName\s+"[^"]+"', 'versionName "2.7"', gradle, count=1)
if code_count != 1 or name_count != 1:
    raise SystemExit('Could not set version 2.7 (versionCode 18)')

HTML.write_text(page, encoding='utf-8')
MAIN.write_text(java, encoding='utf-8')
GRADLE.write_text(gradle, encoding='utf-8')

print('Munqidh v2.7 phone login patch applied.')
print('Default login: phone number + existing password; email fallback remains for legacy accounts.')
print('Added account phone linking with SMS phone_change verification and existing TOTP/AAL2 gate.')
print('Android Phone Number Hint uses the system selector, with manual entry fallback and no READ_PHONE_NUMBERS permission.')
print('Updated version to 2.7 (versionCode 18).')