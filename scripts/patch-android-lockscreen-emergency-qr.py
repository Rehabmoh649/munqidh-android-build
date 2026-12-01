from pathlib import Path
import re
import xml.etree.ElementTree as ET

PROJECT = Path("extracted/munqidh-android")
APP = PROJECT / "app"
JAVA_DIR = APP / "src/main/java/com/munqidh/app"
MAIN_JAVA = JAVA_DIR / "MainActivity.java"
HTML = APP / "src/main/assets/index.html"
MANIFEST = APP / "src/main/AndroidManifest.xml"
ANDROID_NS = "http://schemas.android.com/apk/res/android"
ET.register_namespace("android", ANDROID_NS)

java = MAIN_JAVA.read_text(encoding="utf-8")
page = HTML.read_text(encoding="utf-8")
manifest_tree = ET.parse(MANIFEST)
manifest_root = manifest_tree.getroot()

def once(src, old, new, label):
    count = src.count(old)
    if count != 1:
        raise SystemExit(f"{label}: expected exactly one match, found {count}")
    return src.replace(old, new, 1)

# MainActivity stores a duplicate of the active emergency secret using the same
# AES-GCM Android Keystore-backed secure storage. It never writes the QR token
# to a plain preference, notification text, or log.
bridge_anchor = "    private class SecurityBridge {\n"
bridge_methods = r'''    private class SecurityBridge {
        @JavascriptInterface public void activateEmergencyQr(String token) {
            runOnUiThread(() -> {
                if (token == null || !token.matches("[A-Za-z0-9_-]{40,200}")) {
                    Toast.makeText(MainActivity.this, "Invalid Emergency QR. Recreate the code.", Toast.LENGTH_LONG).show();
                    return;
                }
                if (!encryptAndStore("emergency_qr_lock_screen", token, SECURE_PREFIX, BIOMETRIC_KEY_ALIAS)) {
                    Toast.makeText(MainActivity.this, "Could not securely prepare the lock-screen emergency code.", Toast.LENGTH_LONG).show();
                    return;
                }
                if (android.os.Build.VERSION.SDK_INT >= 33 &&
                        checkSelfPermission(android.Manifest.permission.POST_NOTIFICATIONS) != android.content.pm.PackageManager.PERMISSION_GRANTED) {
                    requestPermissions(new String[]{android.Manifest.permission.POST_NOTIFICATIONS}, 7412);
                    Toast.makeText(MainActivity.this, "Allow Munqidh notifications so the Emergency QR shortcut can appear on your lock screen.", Toast.LENGTH_LONG).show();
                    return;
                }
                if (!EmergencyQrNotification.show(MainActivity.this)) {
                    Toast.makeText(MainActivity.this, "Enable Munqidh notifications in Android Settings to use the lock-screen shortcut.", Toast.LENGTH_LONG).show();
                }
            });
        }

        @JavascriptInterface public void revokeEmergencyQr() {
            runOnUiThread(() -> {
                deleteStored("emergency_qr_lock_screen", SECURE_PREFIX);
                EmergencyQrNotification.cancel(MainActivity.this);
                Toast.makeText(MainActivity.this, "Lock-screen Emergency QR shortcut removed.", Toast.LENGTH_SHORT).show();
            });
        }
'''
if "activateEmergencyQr(String token)" not in java:
    java = once(java, bridge_anchor, bridge_methods, "emergency notification bridge")
if "onRequestPermissionsResult(int requestCode, int[] grantResults)" not in java:
    callback_anchor = "    private class SecurityBridge {\n"
    callback = r'''    @Override
    public void onRequestPermissionsResult(int requestCode, String[] permissions, int[] grantResults) {
        super.onRequestPermissionsResult(requestCode, permissions, grantResults);
        if (requestCode == 7412) {
            if (grantResults.length > 0 && grantResults[0] == android.content.pm.PackageManager.PERMISSION_GRANTED) {
                if (EmergencyQrNotification.show(this)) {
                    Toast.makeText(this, "Emergency QR shortcut is now available on the lock screen.", Toast.LENGTH_LONG).show();
                }
            } else {
                Toast.makeText(this, "Notifications were not allowed. You can still show the QR inside Munqidh, but the lock-screen shortcut will remain unavailable.", Toast.LENGTH_LONG).show();
            }
        }
    }

'''
    java = once(java, callback_anchor, callback + callback_anchor, "notification permission callback")

# Secure read helper for a dedicated, minimal lock-screen activity.
secure_store_java = r'''package com.munqidh.app;

import android.content.Context;
import android.util.Base64;

import java.nio.charset.StandardCharsets;
import java.security.KeyStore;
import java.util.Arrays;

import javax.crypto.Cipher;
import javax.crypto.SecretKey;
import javax.crypto.spec.GCMParameterSpec;

/** Reads the lock-screen QR copy from the same AES-GCM Android Keystore store. */
final class EmergencyQrSecureStore {
    private static final String PREFS = "munqidh_storage";
    private static final String STORAGE_KEY = "secure:emergency_qr_lock_screen";
    private static final String KEY_ALIAS = "munqidh_behavior_aes_gcm_v1";

    private EmergencyQrSecureStore() {}

    static String readToken(Context context) {
        try {
            String packedValue = context.getApplicationContext()
                    .getSharedPreferences(PREFS, Context.MODE_PRIVATE)
                    .getString(STORAGE_KEY, null);
            if (packedValue == null || packedValue.isEmpty()) return "";
            byte[] packed = Base64.decode(packedValue, Base64.NO_WRAP);
            if (packed.length <= 12 + 16) return "";
            byte[] iv = Arrays.copyOfRange(packed, 0, 12);
            byte[] ciphertext = Arrays.copyOfRange(packed, 12, packed.length);
            KeyStore keyStore = KeyStore.getInstance("AndroidKeyStore");
            keyStore.load(null);
            SecretKey key = (SecretKey) keyStore.getKey(KEY_ALIAS, null);
            if (key == null) return "";
            Cipher cipher = Cipher.getInstance("AES/GCM/NoPadding");
            cipher.init(Cipher.DECRYPT_MODE, key, new GCMParameterSpec(128, iv));
            cipher.updateAAD(STORAGE_KEY.getBytes(StandardCharsets.UTF_8));
            String token = new String(cipher.doFinal(ciphertext), StandardCharsets.UTF_8);
            return token.matches("[A-Za-z0-9_-]{40,200}") ? token : "";
        } catch (Exception ignored) {
            return "";
        }
    }
}
'''
secure_store_path = JAVA_DIR / "EmergencyQrSecureStore.java"
secure_store_path.write_text(secure_store_java, encoding="utf-8")

notification_java = r'''package com.munqidh.app;

import android.Manifest;
import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.os.Build;

final class EmergencyQrNotification {
    static final int NOTIFICATION_ID = 7412;
    static final String CHANNEL_ID = "munqidh_emergency_qr_lock_screen";

    private EmergencyQrNotification() {}

    static boolean show(Context context) {
        if (EmergencyQrSecureStore.readToken(context).isEmpty()) return false;
        if (Build.VERSION.SDK_INT >= 33 &&
                context.checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED) {
            return false;
        }

        NotificationManager manager = (NotificationManager) context.getSystemService(Context.NOTIFICATION_SERVICE);
        if (manager == null) return false;

        if (Build.VERSION.SDK_INT >= 26) {
            NotificationChannel channel = new NotificationChannel(
                    CHANNEL_ID,
                    "Munqidh Emergency QR",
                    NotificationManager.IMPORTANCE_LOW
            );
            channel.setDescription("Tap to display the patient's emergency QR without unlocking the phone.");
            channel.setLockscreenVisibility(Notification.VISIBILITY_PUBLIC);
            channel.setShowBadge(false);
            channel.setSound(null, null);
            channel.enableVibration(false);
            manager.createNotificationChannel(channel);
        }

        Intent showIntent = new Intent(context, EmergencyQrActivity.class);
        showIntent.setAction("com.munqidh.app.SHOW_EMERGENCY_QR");
        showIntent.addFlags(Intent.FLAG_ACTIVITY_CLEAR_TOP | Intent.FLAG_ACTIVITY_SINGLE_TOP);
        int pendingFlags = PendingIntent.FLAG_UPDATE_CURRENT;
        if (Build.VERSION.SDK_INT >= 23) pendingFlags |= PendingIntent.FLAG_IMMUTABLE;
        PendingIntent contentIntent = PendingIntent.getActivity(
                context, NOTIFICATION_ID, showIntent, pendingFlags
        );

        Notification.Builder builder = Build.VERSION.SDK_INT >= 26
                ? new Notification.Builder(context, CHANNEL_ID)
                : new Notification.Builder(context);
        Notification notification = builder
                .setSmallIcon(android.R.drawable.ic_lock_idle_lock)
                .setContentTitle("Munqidh · Emergency QR")
                .setContentText("Tap to show the emergency code — no phone unlock needed.")
                .setCategory(Notification.CATEGORY_STATUS)
                .setVisibility(Notification.VISIBILITY_PUBLIC)
                .setOngoing(true)
                .setOnlyAlertOnce(true)
                .setAutoCancel(false)
                .setContentIntent(contentIntent)
                .setPriority(Notification.PRIORITY_LOW)
                .build();
        notification.flags |= Notification.FLAG_NO_CLEAR;
        manager.notify(NOTIFICATION_ID, notification);
        return true;
    }

    static void cancel(Context context) {
        NotificationManager manager = (NotificationManager) context.getSystemService(Context.NOTIFICATION_SERVICE);
        if (manager != null) manager.cancel(NOTIFICATION_ID);
    }
}
'''
notification_path = JAVA_DIR / "EmergencyQrNotification.java"
notification_path.write_text(notification_java, encoding="utf-8")

activity_java = r'''package com.munqidh.app;

import android.app.Activity;
import android.graphics.Bitmap;
import android.graphics.Color;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.view.Gravity;
import android.view.WindowManager;
import android.widget.Button;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.TextView;

import com.google.zxing.BarcodeFormat;
import com.google.zxing.EncodeHintType;
import com.google.zxing.qrcode.QRCodeWriter;
import com.google.zxing.qrcode.decoder.ErrorCorrectionLevel;

import java.util.EnumMap;
import java.util.Map;

/**
 * Displays only the encrypted Emergency QR token above the keyguard.
 * It does not dismiss the lock screen, start MainActivity, or reveal patient data.
 */
public final class EmergencyQrActivity extends Activity {
    private static final long DISPLAY_MS = 60_000L;
    private final Handler handler = new Handler(Looper.getMainLooper());
    private final Runnable autoClose = this::finish;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        configureLockScreenWindow();
        renderCode();
        restartAutoClose();
    }

    @Override
    protected void onNewIntent(android.content.Intent intent) {
        super.onNewIntent(intent);
        setIntent(intent);
        renderCode();
        restartAutoClose();
    }

    private void configureLockScreenWindow() {
        if (Build.VERSION.SDK_INT >= 27) {
            setShowWhenLocked(true);
            setTurnScreenOn(true);
        } else {
            getWindow().addFlags(
                    WindowManager.LayoutParams.FLAG_SHOW_WHEN_LOCKED |
                    WindowManager.LayoutParams.FLAG_TURN_SCREEN_ON
            );
        }
        // Protect the QR from screenshots and screen recording; do not dismiss keyguard.
        getWindow().addFlags(
                WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON |
                WindowManager.LayoutParams.FLAG_SECURE
        );
        getWindow().setStatusBarColor(Color.rgb(6, 49, 54));
        getWindow().setNavigationBarColor(Color.rgb(6, 49, 54));
    }

    private void renderCode() {
        String token = EmergencyQrSecureStore.readToken(this);

        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setGravity(Gravity.CENTER);
        root.setPadding(dp(26), dp(24), dp(26), dp(24));
        root.setBackgroundColor(Color.rgb(7, 38, 42));

        TextView brand = new TextView(this);
        brand.setText("MUNQIDH · EMERGENCY ACCESS");
        brand.setTextColor(Color.rgb(134, 226, 217));
        brand.setTextSize(14);
        brand.setGravity(Gravity.CENTER);
        brand.setTypeface(android.graphics.Typeface.DEFAULT, android.graphics.Typeface.BOLD);
        root.addView(brand, new LinearLayout.LayoutParams(-1, -2));

        TextView heading = new TextView(this);
        heading.setText(token.isEmpty() ? "Emergency code unavailable" : "Scan this emergency QR");
        heading.setTextColor(Color.WHITE);
        heading.setTextSize(23);
        heading.setGravity(Gravity.CENTER);
        heading.setTypeface(android.graphics.Typeface.DEFAULT, android.graphics.Typeface.BOLD);
        LinearLayout.LayoutParams headingParams = new LinearLayout.LayoutParams(-1, -2);
        headingParams.topMargin = dp(18);
        root.addView(heading, headingParams);

        if (!token.isEmpty()) {
            ImageView qrView = new ImageView(this);
            qrView.setAdjustViewBounds(true);
            qrView.setScaleType(ImageView.ScaleType.FIT_CENTER);
            qrView.setBackgroundColor(Color.WHITE);
            qrView.setPadding(dp(12), dp(12), dp(12), dp(12));
            LinearLayout.LayoutParams qrParams = new LinearLayout.LayoutParams(dp(288), dp(288));
            qrParams.topMargin = dp(22);
            qrParams.bottomMargin = dp(20);
            try {
                qrView.setImageBitmap(createQrBitmap("MUNQIDH|E|1|" + token, 720));
                root.addView(qrView, qrParams);
            } catch (Exception error) {
                token = "";
            }
        }

        TextView hint = new TextView(this);
        hint.setText(token.isEmpty()
                ? "This emergency QR is not available on this device. Return to Munqidh and recreate it."
                : "Show this screen to an approved Munqidh doctor or paramedic. The phone remains locked.");
        hint.setTextColor(Color.rgb(224, 240, 238));
        hint.setTextSize(15);
        hint.setGravity(Gravity.CENTER);
        hint.setLineSpacing(dp(4), 1f);
        root.addView(hint, new LinearLayout.LayoutParams(-1, -2));

        TextView repeat = new TextView(this);
        repeat.setText("This display closes after 60 seconds. The lock-screen notification stays available — tap it again to show the same QR.");
        repeat.setTextColor(Color.rgb(173, 208, 204));
        repeat.setTextSize(12);
        repeat.setGravity(Gravity.CENTER);
        repeat.setLineSpacing(dp(3), 1f);
        LinearLayout.LayoutParams repeatParams = new LinearLayout.LayoutParams(-1, -2);
        repeatParams.topMargin = dp(18);
        root.addView(repeat, repeatParams);

        Button close = new Button(this);
        close.setText("Close QR");
        close.setAllCaps(false);
        close.setOnClickListener(v -> finish());
        LinearLayout.LayoutParams closeParams = new LinearLayout.LayoutParams(-1, -2);
        closeParams.topMargin = dp(18);
        root.addView(close, closeParams);

        setContentView(root);
    }

    private Bitmap createQrBitmap(String contents, int size) throws Exception {
        Map<EncodeHintType, Object> hints = new EnumMap<>(EncodeHintType.class);
        hints.put(EncodeHintType.MARGIN, 2);
        hints.put(EncodeHintType.ERROR_CORRECTION, ErrorCorrectionLevel.M);
        com.google.zxing.common.BitMatrix matrix =
                new QRCodeWriter().encode(contents, BarcodeFormat.QR_CODE, size, size, hints);
        int[] pixels = new int[size * size];
        for (int y = 0; y < size; y++) {
            for (int x = 0; x < size; x++) {
                pixels[y * size + x] = matrix.get(x, y) ? Color.BLACK : Color.WHITE;
            }
        }
        return Bitmap.createBitmap(pixels, size, size, Bitmap.Config.ARGB_8888);
    }

    private int dp(float value) {
        return (int) (value * getResources().getDisplayMetrics().density + 0.5f);
    }

    private void restartAutoClose() {
        handler.removeCallbacks(autoClose);
        handler.postDelayed(autoClose, DISPLAY_MS);
    }

    @Override
    protected void onDestroy() {
        handler.removeCallbacks(autoClose);
        super.onDestroy();
    }
}
'''
activity_path = JAVA_DIR / "EmergencyQrActivity.java"
activity_path.write_text(activity_java, encoding="utf-8")

receiver_java = r'''package com.munqidh.app;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.os.Build;
import android.content.pm.PackageManager;

/** Recreates the persistent emergency shortcut after the phone restarts. */
public final class EmergencyQrBootReceiver extends BroadcastReceiver {
    @Override
    public void onReceive(Context context, Intent intent) {
        if (intent == null || !Intent.ACTION_BOOT_COMPLETED.equals(intent.getAction())) return;
        if (Build.VERSION.SDK_INT >= 33 &&
                context.checkSelfPermission(android.Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED) {
            return;
        }
        EmergencyQrNotification.show(context);
    }
}
'''
receiver_path = JAVA_DIR / "EmergencyQrBootReceiver.java"
receiver_path.write_text(receiver_java, encoding="utf-8")

# Register notification permission, the non-exported lock-screen activity,
# and reboot restoration. No full-screen-intent or lock-dismissal permission.
def add_permission(name):
    for element in manifest_root.findall("uses-permission"):
        if element.get("{" + ANDROID_NS + "}name") == name:
            return
    element = ET.Element("uses-permission")
    element.set("{" + ANDROID_NS + "}name", name)
    app = manifest_root.find("application")
    manifest_root.insert(list(manifest_root).index(app), element)

add_permission("android.permission.POST_NOTIFICATIONS")
add_permission("android.permission.RECEIVE_BOOT_COMPLETED")

application = manifest_root.find("application")
if application is None:
    raise SystemExit("AndroidManifest.xml has no application element")

if not any(a.get("{" + ANDROID_NS + "}name") == ".EmergencyQrActivity" for a in application.findall("activity")):
    activity = ET.SubElement(application, "activity", {
        "{" + ANDROID_NS + "}name": ".EmergencyQrActivity",
        "{" + ANDROID_NS + "}exported": "false",
        "{" + ANDROID_NS + "}excludeFromRecents": "true",
        "{" + ANDROID_NS + "}launchMode": "singleTop",
        "{" + ANDROID_NS + "}showWhenLocked": "true",
        "{" + ANDROID_NS + "}turnScreenOn": "true",
        "{" + ANDROID_NS + "}theme": "@android:style/Theme.Material.Light.NoActionBar"
    })

if not any(r.get("{" + ANDROID_NS + "}name") == ".EmergencyQrBootReceiver" for r in application.findall("receiver")):
    receiver = ET.SubElement(application, "receiver", {
        "{" + ANDROID_NS + "}name": ".EmergencyQrBootReceiver",
        "{" + ANDROID_NS + "}enabled": "true",
        "{" + ANDROID_NS + "}exported": "false"
    })
    intent_filter = ET.SubElement(receiver, "intent-filter")
    ET.SubElement(intent_filter, "action", {
        "{" + ANDROID_NS + "}name": "android.intent.action.BOOT_COMPLETED"
    })

ET.indent(manifest_tree, space="    ")
manifest_tree.write(MANIFEST, encoding="utf-8", xml_declaration=True)

# Synchronize the patient-owned emergency token with the encrypted lock-screen
# shortcut after the server accepts token creation. Restoring the existing
# patient-side secret also restores the notification; revoke removes both.
page = once(
    page,
    '    var token = nativeSecureGet(emergencyQrStorageKey(rec));\n    if(!token){',
    '    var token = nativeSecureGet(emergencyQrStorageKey(rec));\n    if(token && window.AndroidSecurity && typeof window.AndroidSecurity.activateEmergencyQr === "function") window.AndroidSecurity.activateEmergencyQr(token);\n    if(!token){',
    "restore persistent lock-screen notification"
)
page = once(
    page,
    '      if(result.error) throw result.error;\n      renderEmergencyQrCard(rec);',
    '      if(result.error) throw result.error;\n      if(window.AndroidSecurity && typeof window.AndroidSecurity.activateEmergencyQr === "function") window.AndroidSecurity.activateEmergencyQr(token);\n      renderEmergencyQrCard(rec);',
    "activate lock-screen shortcut after server creation"
)
page = once(
    page,
    '      if(previousToken) nativeSecureSet(key, previousToken);\n      else nativeSecureDel(key);\n      throw error;',
    '      if(previousToken){\n        nativeSecureSet(key, previousToken);\n        if(window.AndroidSecurity && typeof window.AndroidSecurity.activateEmergencyQr === "function") window.AndroidSecurity.activateEmergencyQr(previousToken);\n      }else{\n        nativeSecureDel(key);\n        if(window.AndroidSecurity && typeof window.AndroidSecurity.revokeEmergencyQr === "function") window.AndroidSecurity.revokeEmergencyQr();\n      }\n      throw error;',
    "restore old lock-screen shortcut after failed replacement"
)
page = once(
    page,
    '    if(rec && hasNativeSecureStorage()) nativeSecureDel(emergencyQrStorageKey(rec));\n    if(rec) renderEmergencyQrCard(rec);',
    '    if(rec && hasNativeSecureStorage()) nativeSecureDel(emergencyQrStorageKey(rec));\n    if(window.AndroidSecurity && typeof window.AndroidSecurity.revokeEmergencyQr === "function") window.AndroidSecurity.revokeEmergencyQr();\n    if(rec) renderEmergencyQrCard(rec);',
    "remove lock-screen shortcut when QR revoked"
)
page = page.replace(
    "The QR contains no medical details. It is reusable until you revoke or replace it. Only approved doctors and paramedics with an AAL2-verified Munqidh session can view the limited emergency summary. Every successful authorized access is recorded.",
    "The QR contains no medical details. It is reusable until revoked or replaced. Munqidh can place a persistent Emergency QR shortcut on the phone lock screen after notification permission is granted. Tap the notification to show the code for 60 seconds; close it or let it time out, then tap the same notification to show it again. Only approved doctors and paramedics with AAL2 verification can view the limited emergency summary."
)
HTML.write_text(page, encoding="utf-8")
MAIN_JAVA.write_text(java, encoding="utf-8")

# Assertions make the patch fail safely if any required component is missing.
assert "activateEmergencyQr(String token)" in java
assert "revokeEmergencyQr()" in java
assert "POST_NOTIFICATIONS" in manifest_root.find("application").attrib.get("android:name","") or any(e.get("{" + ANDROID_NS + "}name") == "android.permission.POST_NOTIFICATIONS" for e in manifest_root.findall("uses-permission"))
assert activity_path.exists() and receiver_path.exists() and secure_store_path.exists() and notification_path.exists()
assert "setShowWhenLocked(true)" in activity_java and "setTurnScreenOn(true)" in activity_java
assert "requestDismissKeyguard" not in activity_java and "FLAG_DISMISS_KEYGUARD" not in activity_java
assert "setOngoing(true)" in notification_java and "setContentIntent(contentIntent)" in notification_java
assert 'window.AndroidSecurity.activateEmergencyQr(token)' in page
assert 'window.AndroidSecurity.revokeEmergencyQr()' in page
print("Added persistent lock-screen Emergency QR notification.")
print("The notification opens a dedicated QR-only Activity over the keyguard; it never unlocks the phone or opens patient data.")
print("The QR screen auto-closes after 60 seconds; the same notification remains available for repeated display.")
print("The active token is duplicated only in AES-GCM Android Keystore-backed storage and restored after reboot when notification permission is allowed.")
