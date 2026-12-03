#!/usr/bin/env python3
"""Enable Android WebView file selection for clinician application documents."""
from pathlib import Path

JAVA = Path("extracted/munqidh-android/app/src/main/java/com/munqidh/app/MainActivity.java")
if not JAVA.is_file():
    raise SystemExit("MainActivity.java was not found.")

source = JAVA.read_text(encoding="utf-8")

def once(old, new, label):
    global source
    count = source.count(old)
    if count != 1:
        raise SystemExit(f"{label}: expected one match, found {count}")
    source = source.replace(old, new, 1)

# Add the WebView file chooser APIs without requesting broad storage permissions.
if "import android.webkit.WebChromeClient;" not in source:
    marker = "import android.webkit.WebView;"
    once(marker, marker + "\nimport android.webkit.WebChromeClient;\nimport android.webkit.ValueCallback;\nimport android.net.Uri;", "WebView imports")

if "FILE_CHOOSER_REQUEST_CODE" not in source:
    marker = "    private WebView webView;"
    once(marker, marker + """
    private static final int FILE_CHOOSER_REQUEST_CODE = 7041;
    private ValueCallback<Uri[]> filePathCallback;
""", "file chooser fields")

# Attach a WebChromeClient to bridge HTML input[type=file] to Android's document picker.
if "onShowFileChooser" not in source:
    marker = '        webView.addJavascriptInterface(new StorageBridge(), "AndroidStorage");'
    chrome = r'''        webView.setWebChromeClient(new WebChromeClient() {
            @Override
            public boolean onShowFileChooser(
                    WebView view,
                    ValueCallback<Uri[]> callback,
                    FileChooserParams params) {
                if (filePathCallback != null) {
                    filePathCallback.onReceiveValue(null);
                }
                filePathCallback = callback;
                try {
                    Intent chooserIntent = params.createIntent();
                    startActivityForResult(chooserIntent, FILE_CHOOSER_REQUEST_CODE);
                    return true;
                } catch (Exception error) {
                    filePathCallback = null;
                    callback.onReceiveValue(null);
                    Toast.makeText(MainActivity.this,
                            "Unable to open the document picker.", Toast.LENGTH_LONG).show();
                    return false;
                }
            }
        });
'''
    once(marker, marker + "\n" + chrome, "WebChromeClient insertion")

# The QR patch already provides this callback; deliver selected URIs before QR handling.
if "requestCode == FILE_CHOOSER_REQUEST_CODE" not in source:
    marker = "        IntentResult result = IntentIntegrator.parseActivityResult(requestCode, resultCode, data);"
    handler = '''        if (requestCode == FILE_CHOOSER_REQUEST_CODE) {
            if (filePathCallback != null) {
                Uri[] selected = WebChromeClient.FileChooserParams.parseResult(resultCode, data);
                filePathCallback.onReceiveValue(selected);
                filePathCallback = null;
            }
            return;
        }
'''
    once(marker, handler + marker, "file chooser activity result")

# Ensure the existing Android QR callback remains in place.
if "IntentIntegrator.parseActivityResult(requestCode, resultCode, data)" not in source:
    raise SystemExit("Expected QR onActivityResult callback was not found.")
if "onShowFileChooser" not in source or "FILE_CHOOSER_REQUEST_CODE" not in source:
    raise SystemExit("Android WebView file chooser validation failed.")

JAVA.write_text(source, encoding="utf-8")
print("Android WebView file chooser enabled.")
print("HTML file inputs now open the Android document picker and return selected content URIs.")
