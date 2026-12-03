#!/usr/bin/env python3
"""Adds a separate, read-only scan-monitor modal to the existing admin screen."""
from pathlib import Path

html = Path("extracted/munqidh-android/app/src/main/assets/index.html")
page = html.read_text(encoding="utf-8")
if "munqidh-scan-monitor-v1" in page:
    print("Scan Monitor patch already applied.")
    raise SystemExit(0)
anchor = '<div id="clinicianAdminRequestList"></div>'
if page.count(anchor) != 1:
    raise SystemExit("Expected administrator application-list anchor not found; no changes made.")
button = '<button class="btn btn-outline" id="openMunqidhScanMonitor" type="button" style="margin:12px 0">Open Intelligent Scan Monitor</button>\n      '
page = page.replace(anchor, button + anchor, 1)
css = """
.munqidh-monitor-backdrop{position:fixed;inset:0;z-index:10020;background:rgba(3,20,22,.82);display:none;align-items:flex-start;justify-content:center;padding:12px;overflow:auto}
.munqidh-monitor-panel{width:min(900px,100%);margin:12px auto;background:var(--bg,#fff);color:var(--ink,#10292A);border-radius:18px;padding:18px;max-height:none}
.munqidh-monitor-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px;margin:14px 0}
.munqidh-monitor-stat,.munqidh-monitor-item{padding:14px;border:1px solid var(--hairline);border-radius:14px;background:var(--card,rgba(13,115,119,.05))}
.munqidh-monitor-stat b{display:block;font-size:24px;margin-top:5px}.munqidh-monitor-stat small{color:var(--ink-soft)}
.munqidh-monitor-item{margin:10px 0}.munqidh-monitor-item header{display:flex;justify-content:space-between;gap:8px;align-items:center}
.munqidh-monitor-pill{font-size:11px;font-weight:800;border-radius:999px;padding:5px 9px;background:rgba(13,115,119,.12)}
.munqidh-monitor-pill.high{background:rgba(190,55,55,.14);color:#b83232}.munqidh-monitor-pill.review{background:rgba(190,135,30,.16);color:#9a6812}
.munqidh-monitor-meta,.munqidh-monitor-reasons{font-size:12px;line-height:1.6;color:var(--ink-soft);margin-top:8px;overflow-wrap:anywhere}
@media(min-width:600px){.munqidh-monitor-grid{grid-template-columns:repeat(4,minmax(0,1fr))}}
"""
if page.count("</style>") != 1: raise SystemExit("Unique style closing tag not found.")
page = page.replace("</style>", css + "\n</style>", 1)
js = r"""
/* munqidh-scan-monitor-v1: independent admin-only analytics; does not modify emergency workflows. */
(function(){
  function el(id){return document.getElementById(id);}
  function status(message,bad){var n=el("munqidhMonitorStatus");if(n){n.textContent=message;n.style.color=bad?"#b83232":"";}}
  function render(data){
    var rows=Array.isArray(data.records)?data.records:[],high=rows.filter(function(r){return r.risk_level==="high";}).length,review=rows.filter(function(r){return r.risk_level==="review";}).length;
    var scans=rows.reduce(function(s,r){return s+Number(r.scans_24h||0);},0),stats=el("munqidhMonitorStats");stats.innerHTML="";stats.hidden=false;
    [["Clinicians monitored",rows.length],["Emergency scans · 24h",scans],["High-priority patterns",high],["Needs review",review]].forEach(function(v){var c=document.createElement("div");c.className="munqidh-monitor-stat";var small=document.createElement("small");small.textContent=v[0];var b=document.createElement("b");b.textContent=String(v[1]);c.append(small,b);stats.appendChild(c);});
    var list=el("munqidhMonitorResults");list.innerHTML="";
    if(!rows.length){var empty=document.createElement("div");empty.className="munqidh-monitor-item";empty.textContent="No emergency QR access events in the last 24 hours.";list.appendChild(empty);return;}
    rows.forEach(function(r){var card=document.createElement("article");card.className="munqidh-monitor-item";var h=document.createElement("header");var who=document.createElement("b");who.textContent=(r.clinician_role||"clinician")+" · "+String(r.clinician_id||"").slice(0,8)+"…";var pill=document.createElement("span");pill.className="munqidh-monitor-pill "+r.risk_level;
      pill.textContent=(r.risk_level||"normal").toUpperCase()+" · "+Number(r.anomaly_score||0)+"/100";h.append(who,pill);card.appendChild(h);
      var meta=document.createElement("div");meta.className="munqidh-monitor-meta";meta.textContent=Number(r.scans_10m||0)+" scans / 10 min · "+Number(r.scans_24h||0)+" scans / 24 h · "+Number(r.distinct_patients_24h||0)+" patients · Last: "+new Date(r.last_scan_at).toLocaleString();card.appendChild(meta);
      var reasons=document.createElement("div");reasons.className="munqidh-monitor-reasons";reasons.textContent=(r.reasons&&r.reasons.length)?"Signals: "+r.reasons.join(" · "):"No explicit threshold signal; score is model-derived.";card.appendChild(reasons);list.appendChild(card);});
  }
  async function refresh(){var b=el("munqidhMonitorRefresh");if(b)b.disabled=true;status("Running anomaly analysis…");try{
    var client=window.__MUNQIDH_SCAN_MONITOR_GET_CLIENT&&window.__MUNQIDH_SCAN_MONITOR_GET_CLIENT();
    if(!client)throw new Error("Supabase session unavailable. Please sign in again.");
    var admin=await client.rpc("is_munqidh_admin_member");if(admin.error||admin.data!==true)throw new Error("Administrator permission required.");
    var session=await client.auth.getSession();var access=session.data&&session.data.session&&session.data.session.access_token;if(!access)throw new Error("Sign in again to continue.");
    var payload=access.split(".")[1].replace(/-/g,"+").replace(/_/g,"/");
    while(payload.length%4)payload+="=";
    var claims=JSON.parse(decodeURIComponent(Array.prototype.map.call(atob(payload),function(c){return "%"+("00"+c.charCodeAt(0).toString(16)).slice(-2);}).join("")));if(claims.aal!=="aal2")throw new Error("Authenticator verification (AAL2) is required.");
    var result=await client.functions.invoke("munqidh-intelligent-scan-monitor",{body:{}});if(result.error)throw result.error;if(!result.data||!Array.isArray(result.data.records))throw new Error((result.data&&result.data.error)||"Invalid monitor response.");
    render(result.data);status("Analysis completed · "+new Date(result.data.generated_at).toLocaleString()+" · "+result.data.model+" · synthetic baseline");
  }catch(e){status(e&&e.message?e.message:"Unable to load scan analysis.",true);}finally{if(b)b.disabled=false;}}
  function open(){el("munqidhMonitorBackdrop").style.display="flex";refresh();}
  document.addEventListener("click",function(e){if(e.target&&e.target.id==="openMunqidhScanMonitor")open();if(e.target&&e.target.id==="closeMunqidhScanMonitor")el("munqidhMonitorBackdrop").style.display="none";if(e.target&&e.target.id==="munqidhMonitorRefresh")refresh();});
  var modal=document.createElement("div");modal.id="munqidhMonitorBackdrop";modal.className="munqidh-monitor-backdrop";modal.innerHTML='<section class="munqidh-monitor-panel" role="dialog" aria-modal="true" aria-label="Intelligent Scan Monitor"><div style="display:flex;justify-content:space-between;gap:10px;align-items:center;flex-wrap:wrap"><div><h2 style="margin:0">Munqidh Intelligent Scan Monitor</h2><p class="footnote">Last 24 hours · Isolation Forest anomaly detection</p></div><button class="btn btn-ghost" id="closeMunqidhScanMonitor" type="button">Close</button></div><div id="munqidhMonitorStatus" class="clinician-request-status">Waiting…</div><div id="munqidhMonitorStats" class="munqidh-monitor-grid" hidden></div><div id="munqidhMonitorResults"></div><button class="btn btn-outline" id="munqidhMonitorRefresh" type="button">Refresh analysis</button><p class="footnote">Anomaly scores are advisory, not proof of misuse. This module never blocks QR access. Only aggregate clinician activity is shown; patient identifiers and clinical details are excluded.</p></section>';
  document.body.appendChild(modal);
})();
"""
if page.count("</body>") != 1: raise SystemExit("Unique body closing tag not found.")
# The main app creates Supabase inside a private IIFE. Expose only a getter so
# the isolated monitor can reuse the authenticated client without leaking auth state.
auth_anchor = '  /* ---------------- authenticated cloud data access ----------------'
if page.count(auth_anchor) != 1:
    raise SystemExit("Supabase client scope anchor not found; no changes made.")
page = page.replace(auth_anchor, '  window.__MUNQIDH_SCAN_MONITOR_GET_CLIENT = function(){ return supabaseClient; };\\n\\n' + auth_anchor, 1)
page = page.replace("</body>", "<script>\n" + js + "\n</script>\n</body>", 1)
html.write_text(page, encoding="utf-8")
print("Added isolated admin-only scan monitor modal. Existing patient and emergency UI/handlers are unchanged.")
