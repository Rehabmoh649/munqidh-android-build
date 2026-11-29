from pathlib import Path
import re

P = Path('extracted/munqidh-android')
J = P / 'app/src/main/java/com/munqidh/app/MainActivity.java'
H = P / 'app/src/main/assets/index.html'
G = P / 'app/build.gradle'
M = P / 'app/src/main/AndroidManifest.xml'
java, html, gradle, manifest = (p.read_text(encoding='utf-8') for p in (J, H, G, M))

def once(src, old, new, label):
    n = src.count(old)
    if n != 1:
        raise SystemExit(f'{label}: expected one match, found {n}')
    return src.replace(old, new, 1)

# Native biometric/device-credential host.
java = java.replace('import android.app.Activity;\n', '', 1)
java = once(java, 'import android.content.SharedPreferences;\n', '''import android.content.SharedPreferences;
import android.app.KeyguardManager;
import android.graphics.Color;
import android.graphics.drawable.GradientDrawable;
import android.view.Gravity;
import android.view.View;
import android.widget.Button;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.TextView;
import android.widget.Toast;
import androidx.biometric.BiometricManager;
import androidx.biometric.BiometricPrompt;
import androidx.core.content.ContextCompat;
import androidx.fragment.app.FragmentActivity;
''', 'imports')
java = java.replace('import java.util.Arrays;\n', 'import java.util.Arrays;\nimport java.util.concurrent.Executor;\n', 1)
java = once(java, 'public class MainActivity extends Activity {', 'public class MainActivity extends FragmentActivity {', 'activity superclass')
java = once(java, '    private static final String APP_URL = "https://appassets.androidplatform.net/assets/index.html";\n', '''    private static final String APP_URL = "https://appassets.androidplatform.net/assets/index.html";
    private static final String APP_LOCK_PREF = "munqidh_app_locked";
''', 'lock preference key')
java = once(java, '    private WebView webView;\n', '''    private WebView webView;
    private FrameLayout rootLayout;
    private LinearLayout lockOverlay;
    private boolean appLocked = false;
    private boolean unlockPromptShowing = false;
''', 'activity fields')
java = once(java, '''        getSharedPreferences(PREFS, Context.MODE_PRIVATE).edit()
                .remove("munqidh-profiles")
                .remove("munqidh-session")
                .apply();
''', '''        getSharedPreferences(PREFS, Context.MODE_PRIVATE).edit()
                .remove("munqidh-profiles")
                .remove("munqidh-session")
                .apply();
        appLocked = getSharedPreferences(PREFS, Context.MODE_PRIVATE)
                .getBoolean(APP_LOCK_PREF, false);
''', 'stored lock restore')
java = once(java, '        webView.addJavascriptInterface(new StorageBridge(), "AndroidStorage");\n', '''        webView.addJavascriptInterface(new StorageBridge(), "AndroidStorage");
        webView.addJavascriptInterface(new SecurityBridge(), "AndroidSecurity");
''', 'security bridge registration')
java = once(java, '''                pageReady = true;
                dispatchPendingAuthCallback();
''', '''                pageReady = true;
                dispatchPendingAuthCallback();
                if (appLocked) showUnlockPrompt();
''', 'auto prompt after restore')
java = once(java, '''        setContentView(webView);
        acceptAuthCallback(getIntent() == null ? null : getIntent().getData());
        webView.loadUrl(APP_URL);
''', '''        rootLayout = new FrameLayout(this);
        rootLayout.setBackgroundColor(Color.rgb(7, 38, 42));
        rootLayout.addView(webView, new FrameLayout.LayoutParams(
                FrameLayout.LayoutParams.MATCH_PARENT, FrameLayout.LayoutParams.MATCH_PARENT));
        lockOverlay = createLockOverlay();
        rootLayout.addView(lockOverlay, new FrameLayout.LayoutParams(
                FrameLayout.LayoutParams.MATCH_PARENT, FrameLayout.LayoutParams.MATCH_PARENT));
        lockOverlay.setVisibility(appLocked ? View.VISIBLE : View.GONE);
        setContentView(rootLayout);
        acceptAuthCallback(getIntent() == null ? null : getIntent().getData());
        webView.loadUrl(APP_URL);
''', 'native overlay layout')
java = once(java, '''    public void onBackPressed() {
        if (webView != null && webView.canGoBack()) webView.goBack();
        else super.onBackPressed();
    }
''', '''    public void onBackPressed() {
        if (appLocked) return;
        if (webView != null && webView.canGoBack()) webView.goBack();
        else super.onBackPressed();
    }
''', 'back navigation guard')

anchor = '''    /**
     * WebView bridge. Auth refresh tokens and behavior templates are encrypted
'''
methods = r'''    private int dp(float value) {
        return (int) (value * getResources().getDisplayMetrics().density + 0.5f);
    }

    private LinearLayout createLockOverlay() {
        LinearLayout overlay = new LinearLayout(this);
        overlay.setOrientation(LinearLayout.VERTICAL);
        overlay.setGravity(Gravity.CENTER);
        overlay.setClickable(true);
        overlay.setFocusableInTouchMode(true);
        overlay.setPadding(dp(30), dp(32), dp(30), dp(32));
        overlay.setBackground(new GradientDrawable(GradientDrawable.Orientation.TOP_BOTTOM,
                new int[]{Color.rgb(11, 63, 68), Color.rgb(5, 31, 36)}));

        TextView icon = new TextView(this);
        icon.setText("\uD83D\uDD12"); icon.setTextSize(42); icon.setGravity(Gravity.CENTER);
        overlay.addView(icon, new LinearLayout.LayoutParams(-1, -2));

        TextView title = new TextView(this);
        title.setText("Munqidh is locked"); title.setTextColor(Color.WHITE); title.setTextSize(25);
        title.setTypeface(android.graphics.Typeface.DEFAULT, android.graphics.Typeface.BOLD);
        title.setGravity(Gravity.CENTER);
        LinearLayout.LayoutParams titleParams = new LinearLayout.LayoutParams(-1, -2);
        titleParams.topMargin = dp(18); overlay.addView(title, titleParams);

        TextView description = new TextView(this);
        description.setText("Unlock with your fingerprint or your phone's screen lock PIN, pattern, or password.");
        description.setTextColor(Color.rgb(218, 239, 236)); description.setTextSize(15);
        description.setGravity(Gravity.CENTER); description.setLineSpacing(dp(4), 1f);
        LinearLayout.LayoutParams descParams = new LinearLayout.LayoutParams(-1, -2);
        descParams.topMargin = dp(12); overlay.addView(description, descParams);

        Button unlock = new Button(this);
        unlock.setText("Unlock Munqidh"); unlock.setTextColor(Color.WHITE);
        unlock.setTextSize(16); unlock.setAllCaps(false);
        GradientDrawable buttonBg = new GradientDrawable();
        buttonBg.setColor(Color.rgb(19, 157, 151)); buttonBg.setCornerRadius(dp(16));
        unlock.setBackground(buttonBg); unlock.setPadding(dp(28), dp(12), dp(28), dp(12));
        LinearLayout.LayoutParams buttonParams = new LinearLayout.LayoutParams(-1, -2);
        buttonParams.topMargin = dp(28); overlay.addView(unlock, buttonParams);
        unlock.setOnClickListener(v -> showUnlockPrompt());

        TextView note = new TextView(this);
        note.setText("Your secure sign-in session stays saved. Lock App does not sign you out.");
        note.setTextColor(Color.rgb(180, 211, 208)); note.setTextSize(12); note.setGravity(Gravity.CENTER);
        LinearLayout.LayoutParams noteParams = new LinearLayout.LayoutParams(-1, -2);
        noteParams.topMargin = dp(22); overlay.addView(note, noteParams);
        return overlay;
    }

    private void setAppLocked(boolean locked) {
        appLocked = locked;
        getSharedPreferences(PREFS, Context.MODE_PRIVATE).edit().putBoolean(APP_LOCK_PREF, locked).apply();
        if (lockOverlay != null) {
            lockOverlay.setVisibility(locked ? View.VISIBLE : View.GONE);
            if (locked) { lockOverlay.bringToFront(); lockOverlay.requestFocus(); }
        }
    }

    private void requestAppLock() {
        runOnUiThread(() -> {
            KeyguardManager kg = (KeyguardManager) getSystemService(KEYGUARD_SERVICE);
            if (kg == null || !kg.isDeviceSecure()) {
                Toast.makeText(this, "Set a phone PIN, pattern, or password first, then enable fingerprint if desired.", Toast.LENGTH_LONG).show();
                return;
            }
            setAppLocked(true);
            showUnlockPrompt();
        });
    }

    private void showUnlockPrompt() {
        if (!appLocked || unlockPromptShowing || isFinishing()) return;
        KeyguardManager kg = (KeyguardManager) getSystemService(KEYGUARD_SERVICE);
        if (kg == null || !kg.isDeviceSecure()) {
            Toast.makeText(this, "A secure phone screen lock is required. Set a PIN, pattern, or password in Android Settings.", Toast.LENGTH_LONG).show();
            return;
        }
        unlockPromptShowing = true;
        Executor executor = ContextCompat.getMainExecutor(this);
        BiometricPrompt prompt = new BiometricPrompt(this, executor, new BiometricPrompt.AuthenticationCallback() {
            @Override public void onAuthenticationSucceeded(BiometricPrompt.AuthenticationResult result) {
                super.onAuthenticationSucceeded(result);
                unlockPromptShowing = false;
                setAppLocked(false);
            }
            @Override public void onAuthenticationFailed() {
                super.onAuthenticationFailed();
                Toast.makeText(MainActivity.this, "Not recognized. Try again or use your phone PIN.", Toast.LENGTH_SHORT).show();
            }
            @Override public void onAuthenticationError(int code, CharSequence message) {
                super.onAuthenticationError(code, message);
                unlockPromptShowing = false;
                if (appLocked) Toast.makeText(MainActivity.this,
                        "Munqidh remains locked. Tap Unlock Munqidh to try again.", Toast.LENGTH_SHORT).show();
            }
        });
        BiometricPrompt.PromptInfo.Builder info = new BiometricPrompt.PromptInfo.Builder()
                .setTitle("Unlock Munqidh")
                .setDescription("Confirm with your fingerprint or your phone's screen lock.");
        if (android.os.Build.VERSION.SDK_INT >= android.os.Build.VERSION_CODES.R) {
            info.setAllowedAuthenticators(BiometricManager.Authenticators.BIOMETRIC_STRONG |
                    BiometricManager.Authenticators.DEVICE_CREDENTIAL);
        } else {
            info.setDeviceCredentialAllowed(true);
        }
        prompt.authenticate(info.build());
    }

    private class SecurityBridge {
        @JavascriptInterface public void lockApp() { requestAppLock(); }
    }

'''
if 'private void showUnlockPrompt()' not in java:
    java = once(java, anchor, methods + anchor, 'native lock methods')

if "androidx.biometric:biometric" not in gradle:
    gradle = once(gradle, 'dependencies {\n', "dependencies {\n    implementation 'androidx.biometric:biometric:1.1.0'\n", 'biometric dependency')
manifest = once(manifest, '    <uses-permission android:name="android.permission.INTERNET" />\n', '    <uses-permission android:name="android.permission.INTERNET" />\n    <uses-permission android:name="android.permission.USE_BIOMETRIC" />\n', 'biometric manifest permission')
gradle, c = re.subn(r'versionCode\s+\d+', 'versionCode 13', gradle, count=1)
gradle, v = re.subn(r'versionName\s+"[^"]+"', 'versionName "2.2"', gradle, count=1)
if c != 1 or v != 1: raise SystemExit('Could not set version 2.2')

logout_html = '      <button class="btn btn-outline" id="logoutBtn" style="margin-top:16px">Log out</button>'
if 'id="lockAppBtn"' not in html:
    html = once(html, logout_html, '''      <button class="btn btn-outline" id="lockAppBtn" style="margin-top:16px">Lock App</button>
      <button class="btn btn-outline" id="logoutBtn" style="margin-top:10px">Log out</button>''', 'home Lock App button')
if '$("lockAppBtn").addEventListener' not in html:
    html = once(html, '  $("logoutBtn").addEventListener("click", logout);\n', '''  $("lockAppBtn").addEventListener("click", function(){
    if(window.AndroidSecurity && typeof window.AndroidSecurity.lockApp === "function"){
      window.AndroidSecurity.lockApp();
    }else{
      toast("Lock App is available in the installed Android app only.", true);
    }
  });
  $("logoutBtn").addEventListener("click", logout);
''', 'Lock App event listener')

J.write_text(java, encoding='utf-8')
H.write_text(html, encoding='utf-8')
G.write_text(gradle, encoding='utf-8')
M.write_text(manifest, encoding='utf-8')
assert 'extends FragmentActivity' in java and 'new SecurityBridge()' in java
assert 'BiometricManager.Authenticators.DEVICE_CREDENTIAL' in java
assert 'androidx.biometric:biometric:1.1.0' in gradle
assert 'android.permission.USE_BIOMETRIC' in manifest
assert 'id="lockAppBtn"' in html and '$("lockAppBtn").addEventListener' in html
assert 'versionCode 13' in gradle and 'versionName "2.2"' in gradle
print('Added native Android Lock App with fingerprint and phone PIN/pattern/password authentication.')
print('Lock state survives restarts; encrypted Supabase/AAL2 session and the separate Log out action are unchanged.')
print('Updated app version to 2.2 (versionCode 13).')