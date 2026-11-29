from pathlib import Path

HTML = Path("extracted/munqidh-android/app/src/main/assets/index.html")
page = HTML.read_text(encoding="utf-8")

# Preserve a derived, non-sensitive interaction sample while the login form
# transitions to the MFA screen. The previous implementation discarded the
# live capture on every screen change, so the post-MFA enrollment saw no data.
anchor = '    var enabled = readConsent();\n    var capturing = false;\n    var capture = null;'
replacement = '    var enabled = readConsent();\n    var capturing = false;\n    var capture = null;\n    var pendingSample = null; // derived timing/gesture metrics only; never raw text or coordinates'
if anchor in page:
    page = page.replace(anchor, replacement, 1)
elif 'var pendingSample = null;' not in page:
    raise SystemExit("Could not locate behavioral capture state declarations")

old_finish = '''    function finishCapture(){
      capturing = false;
      if(!capture) return {};
      var features = extractFeatures();
      capture.pointer = null;
      return features;
    }
    function processSuccessfulSignIn(email){
      if(!enabled) return null;
      var sample = finishCapture();
'''
new_finish = '''    function finishCapture(){
      capturing = false;
      if(!capture) return pendingSample || {};
      var features = extractFeatures();
      capture.pointer = null;
      return features;
    }
    function processSuccessfulSignIn(email){
      if(!enabled) return null;
      // A successful MFA transition may already have stopped live capture.
      // Use the derived sample collected just before the MFA screen appeared.
      var sample = pendingSample || finishCapture();
      pendingSample = null;
'''
if old_finish in page:
    page = page.replace(old_finish, new_finish, 1)
elif 'A successful MFA transition may already have stopped live capture.' not in page:
    raise SystemExit("Could not patch behavior sample completion")

old_enabled = '''    function setEnabled(value){
      enabled = !!value;
      writeConsent(enabled);
      if(!enabled){ capturing=false; capture=null; }
      else if(document.getElementById("screen-login") && document.getElementById("screen-login").classList.contains("active")) beginCapture();
      return enabled;
    }
    function beginCapture(){
      if(!enabled) return;
      resetCapture(); capturing=true;
    }
    function enterScreen(name){
      if(name === "login" && enabled) beginCapture();
      else { capturing=false; capture=null; }
    }
'''
new_enabled = '''    function setEnabled(value){
      enabled = !!value;
      writeConsent(enabled);
      if(!enabled){ capturing=false; capture=null; pendingSample=null; }
      else if(document.getElementById("screen-login") && document.getElementById("screen-login").classList.contains("active")) beginCapture();
      return enabled;
    }
    function beginCapture(){
      if(!enabled) return;
      pendingSample = null;
      resetCapture(); capturing=true;
    }
    function enterScreen(name){
      if(name === "login" && enabled){
        beginCapture();
      }else{
        // Capture the derived metrics before leaving login for MFA.
        // Never persist keystrokes, password/email contents or touch coordinates.
        if(name === "mfa" && enabled && capturing && capture){
          pendingSample = extractFeatures();
        }
        capturing=false;
        capture=null;
      }
    }
'''
if old_enabled in page:
    page = page.replace(old_enabled, new_enabled, 1)
elif "Capture the derived metrics before leaving login for MFA." not in page:
    raise SystemExit("Could not patch the login-to-MFA transition")

HTML.write_text(page, encoding="utf-8")
print("Behavioral sample now survives the login-to-MFA screen transition.")
print("Only derived timing and gesture metrics remain in memory; raw text and touch coordinates are not stored.")
