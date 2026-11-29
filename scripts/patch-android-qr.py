from pathlib import Path
import re
import xml.etree.ElementTree as ET

PROJECT = Path("extracted/munqidh-android")
APP = PROJECT / "app"
ANDROID_NS = "http://schemas.android.com/apk/res/android"
ET.register_namespace("android", ANDROID_NS)

# 1) Add the embedded ZXing scanner dependency.
gradle = APP / "build.gradle"
gradle_text = gradle.read_text(encoding="utf-8")
if "zxing-android-embedded" not in gradle_text:
    gradle_text, count = re.subn(
        r"(dependencies\s*\{)",
        r"\1\n    implementation 'com.journeyapps:zxing-android-embedded:4.3.0'",
        gradle_text,
        count=1,
    )
    if count != 1:
        raise SystemExit("Could not add ZXing to the Android dependencies block")
    gradle.write_text(gradle_text, encoding="utf-8")

# 2) Declare camera permission and hardware acceleration.
manifest = APP / "src/main/AndroidManifest.xml"
tree = ET.parse(manifest)
root = tree.getroot()
camera = root.find("uses-permission[@{" + ANDROID_NS + "}name='android.permission.CAMERA']")
if camera is None:
    camera = ET.Element("uses-permission")
    camera.set("{" + ANDROID_NS + "}name", "android.permission.CAMERA")
    application = root.find("application")
    if application is None:
        raise SystemExit("AndroidManifest.xml has no application element")
    root.insert(list(root).index(application), camera)
application = root.find("application")
application.set("{" + ANDROID_NS + "}hardwareAccelerated", "true")
ET.indent(tree, space="    ")
tree.write(manifest, encoding="utf-8", xml_declaration=True)

# 3) Add a native ZXing camera scanner and a minimal JavaScript bridge.
activity = APP / "src/main/java/com/munqidh/app/MainActivity.java"
java = activity.read_text(encoding="utf-8")
if "com.google.zxing.integration.android.IntentIntegrator" not in java:
    marker = "import android.webkit.WebView;"
    if java.count(marker) != 1:
        raise SystemExit("Could not locate WebView imports in MainActivity")
    java = java.replace(
        marker,
        marker + "\n\nimport com.google.zxing.integration.android.IntentIntegrator;\n"
                "import com.google.zxing.integration.android.IntentResult;",
        1,
    )

if "dispatchQrScanResult(String contents)" not in java:
    marker = "    @Override\n    public void onBackPressed() {"
    methods = """    @Override
    protected void onActivityResult(int requestCode, int resultCode, Intent data) {
        super.onActivityResult(requestCode, resultCode, data);
        IntentResult result = IntentIntegrator.parseActivityResult(requestCode, resultCode, data);
        if (result == null) return;
        if (result.getContents() == null) {
            dispatchQrScanCancelled();
        } else {
            dispatchQrScanResult(result.getContents());
        }
    }

    private void startQrScanner() {
        IntentIntegrator scanner = new IntentIntegrator(this);
        scanner.setDesiredBarcodeFormats(java.util.Collections.singletonList("QR_CODE"));
        scanner.setPrompt("Place the patient's Munqidh QR inside the frame");
        scanner.setBeepEnabled(false);
        scanner.setOrientationLocked(false);
        scanner.initiateScan();
    }

    private void dispatchQrScanResult(String contents) {
        if (webView == null || contents == null) return;
        final String value = org.json.JSONObject.quote(contents);
        webView.post(() -> webView.evaluateJavascript(
                "(function(){if(window.onMunqidhQrScanned){window.onMunqidhQrScanned(" + value + ");}})();",
                null
        ));
    }

    private void dispatchQrScanCancelled() {
        if (webView == null) return;
        webView.post(() -> webView.evaluateJavascript(
                "(function(){if(window.onMunqidhQrScanCancelled){window.onMunqidhQrScanCancelled();}})();",
                null
        ));
    }

"""
    if java.count(marker) != 1:
        raise SystemExit("Could not find MainActivity insertion point for scan callbacks")
    java = java.replace(marker, methods + marker, 1)

if "public void startQrScan()" not in java:
    marker = "    private class StorageBridge {"
    bridge = """    private class StorageBridge {
        @JavascriptInterface
        public void startQrScan() {
            runOnUiThread(() -> {
                try {
                    startQrScanner();
                } catch (Exception error) {
                    dispatchQrScanCancelled();
                }
            });
        }

"""
    if java.count(marker) != 1:
        raise SystemExit("Could not find AndroidStorage bridge")
    java = java.replace(marker, bridge, 1)
activity.write_text(java, encoding="utf-8")

# 4) Connect the existing Doctor Portal scan button to the native camera.
html = APP / "src/main/assets/index.html"
page = html.read_text(encoding="utf-8")
page = page.replace(
    "Scan the patient's QR with your authorized scanner, then paste the token below",
    "Use the camera to scan the patient's one-time Munqidh QR code",
)
page = page.replace(
    "Enter scanned QR token",
    "Open camera and scan patient QR",
)
old_click = '$("simulateBtn").addEventListener("click", function(){ $("inLookup").focus(); });'
new_click = """$("simulateBtn").addEventListener("click", function(){
    if(window.AndroidStorage && typeof window.AndroidStorage.startQrScan === "function"){
      window.AndroidStorage.startQrScan();
    }else{
      toast("Camera scanning is available in the Android app. You can also paste the QR token below.", true);
      $("inLookup").focus();
    }
  });

  window.onMunqidhQrScanned = function(contents){
    var value = String(contents || "").trim();
    if(!parseQrToken(value)){
      $("inLookup").value = value;
      toast("This QR is not a valid Munqidh patient access code.", true);
      return;
    }
    $("inLookup").value = value;
    verifyAndOpenPatientQr();
  };
  window.onMunqidhQrScanCancelled = function(){
    toast("QR scanning was cancelled. You can try again or paste the token manually.");
  };"""
if old_click in page:
    page = page.replace(old_click, new_click, 1)
elif "window.onMunqidhQrScanned" not in page:
    raise SystemExit("Could not find the existing manual QR entry button")
page = page.replace(
    'aria-hidden="true">\n        <div class="scan-frame">',
    'aria-hidden="false">\n        <div class="scan-frame">',
    1,
)
html.write_text(page, encoding="utf-8")

print("Native ZXing QR scanner installed.")
print("The decoded QR string is passed to resolve_patient_qr_token through the existing secure path.")
print("Manual token entry remains available as a fallback.")
