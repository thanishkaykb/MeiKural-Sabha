// ------------------------------------------------------------------ Health camps → "My health reports" (Health ReportMate, in the portal)
// The medical-report functions of ReportMate, shown as a tab of the Health camps page (citizens only):
// upload a report (PDF / photo / text), plain-language explanation, family members, trends and questions.
// Backend: /api/hrm/* (backend/health_reportmate). Records are encrypted on the server and visible only to the citizen.
// Text comes from ReportMate's own translation packs (/api/hrm/pack/<lang>) plus HRM_EXTRA and HR_TX below.
const HR = { map: null, lang: null, members: [], member: null, view: "list", rid: null, chat: {}, status: null };
const HR_TX = {
  ta: { "Title (optional)": "தலைப்பு (விருப்பம்)", "Download original file": "அசல் கோப்பைப் பதிவிறக்கு", "Latest report": "சமீபத்திய அறிக்கை", "Report saved and explained.": "அறிக்கை சேமிக்கப்பட்டு விளக்கப்பட்டது.", "Enter your Health PIN to open your reports.": "உங்கள் அறிக்கைகளைத் திறக்க சுகாதார PIN-ஐ உள்ளிடவும்.", "Unlock": "திற", "Maximum file size": "அதிகபட்ச கோப்பு அளவு", "Only you can see your health reports. Panchayat officials cannot.": "உங்கள் சுகாதார அறிக்கைகளை நீங்கள் மட்டுமே பார்க்க முடியும். ஊராட்சி அலுவலர்களால் பார்க்க முடியாது." },
  hi: { "Title (optional)": "शीर्षक (वैकल्पिक)", "Download original file": "मूल फ़ाइल डाउनलोड करें", "Latest report": "नवीनतम रिपोर्ट", "Report saved and explained.": "रिपोर्ट सहेजी गई और समझाई गई।", "Enter your Health PIN to open your reports.": "अपनी रिपोर्ट खोलने के लिए स्वास्थ्य PIN डालें।", "Unlock": "खोलें", "Maximum file size": "अधिकतम फ़ाइल आकार", "Only you can see your health reports. Panchayat officials cannot.": "आपकी स्वास्थ्य रिपोर्ट केवल आप देख सकते हैं। पंचायत अधिकारी नहीं देख सकते।" },
  te: { "Title (optional)": "శీర్షిక (ఐచ్ఛికం)", "Download original file": "అసలు ఫైల్‌ను డౌన్‌లోడ్ చేయండి", "Latest report": "తాజా నివేదిక", "Report saved and explained.": "నివేదిక సేవ్ చేయబడింది, వివరించబడింది.", "Enter your Health PIN to open your reports.": "మీ నివేదికలు తెరవడానికి ఆరోగ్య PIN నమోదు చేయండి.", "Unlock": "తెరవండి", "Maximum file size": "గరిష్ఠ ఫైల్ పరిమాణం", "Only you can see your health reports. Panchayat officials cannot.": "మీ ఆరోగ్య నివేదికలను మీరు మాత్రమే చూడగలరు. పంచాయతీ అధికారులు చూడలేరు." },
  kn: { "Title (optional)": "ಶೀರ್ಷಿಕೆ (ಐಚ್ಛಿಕ)", "Download original file": "ಮೂಲ ಫೈಲ್ ಡೌನ್‌ಲೋಡ್ ಮಾಡಿ", "Latest report": "ಇತ್ತೀಚಿನ ವರದಿ", "Report saved and explained.": "ವರದಿ ಉಳಿಸಲಾಗಿದೆ ಮತ್ತು ವಿವರಿಸಲಾಗಿದೆ.", "Enter your Health PIN to open your reports.": "ನಿಮ್ಮ ವರದಿಗಳನ್ನು ತೆರೆಯಲು ಆರೋಗ್ಯ PIN ನಮೂದಿಸಿ.", "Unlock": "ತೆರೆಯಿರಿ", "Maximum file size": "ಗರಿಷ್ಠ ಫೈಲ್ ಗಾತ್ರ", "Only you can see your health reports. Panchayat officials cannot.": "ನಿಮ್ಮ ಆರೋಗ್ಯ ವರದಿಗಳನ್ನು ನೀವು ಮಾತ್ರ ನೋಡಬಹುದು. ಪಂಚಾಯತ್ ಅಧಿಕಾರಿಗಳು ನೋಡಲಾರರು." },
  ml: { "Title (optional)": "തലക്കെട്ട് (ഐച്ഛികം)", "Download original file": "യഥാർത്ഥ ഫയൽ ഡൗൺലോഡ് ചെയ്യുക", "Latest report": "ഏറ്റവും പുതിയ റിപ്പോർട്ട്", "Report saved and explained.": "റിപ്പോർട്ട് സേവ് ചെയ്ത് വിശദീകരിച്ചു.", "Enter your Health PIN to open your reports.": "റിപ്പോർട്ടുകൾ തുറക്കാൻ ആരോഗ്യ PIN നൽകുക.", "Unlock": "തുറക്കുക", "Maximum file size": "പരമാവധി ഫയൽ വലുപ്പം", "Only you can see your health reports. Panchayat officials cannot.": "നിങ്ങളുടെ ആരോഗ്യ റിപ്പോർട്ടുകൾ നിങ്ങൾക്ക് മാത്രമേ കാണാനാകൂ. പഞ്ചായത്ത് ഉദ്യോഗസ്ഥർക്ക് കാണാനാകില്ല." },
  bn: { "Title (optional)": "শিরোনাম (ঐচ্ছিক)", "Download original file": "মূল ফাইল ডাউনলোড করুন", "Latest report": "সর্বশেষ রিপোর্ট", "Report saved and explained.": "রিপোর্ট সংরক্ষিত ও ব্যাখ্যা করা হয়েছে।", "Enter your Health PIN to open your reports.": "রিপোর্ট খুলতে আপনার স্বাস্থ্য PIN দিন।", "Unlock": "খুলুন", "Maximum file size": "সর্বোচ্চ ফাইলের আকার", "Only you can see your health reports. Panchayat officials cannot.": "আপনার স্বাস্থ্য রিপোর্ট শুধু আপনিই দেখতে পারেন। পঞ্চায়েত কর্মকর্তারা পারেন না।" },
  mr: { "Title (optional)": "शीर्षक (ऐच्छिक)", "Download original file": "मूळ फाइल डाउनलोड करा", "Latest report": "नवीनतम अहवाल", "Report saved and explained.": "अहवाल जतन केला आणि समजावला.", "Enter your Health PIN to open your reports.": "तुमचे अहवाल उघडण्यासाठी आरोग्य PIN टाका.", "Unlock": "उघडा", "Maximum file size": "कमाल फाइल आकार", "Only you can see your health reports. Panchayat officials cannot.": "तुमचे आरोग्य अहवाल फक्त तुम्हीच पाहू शकता. पंचायत अधिकारी पाहू शकत नाहीत." },
  gu: { "Title (optional)": "શીર્ષક (વૈકલ્પિક)", "Download original file": "મૂળ ફાઇલ ડાઉનલોડ કરો", "Latest report": "નવીનતમ રિપોર્ટ", "Report saved and explained.": "રિપોર્ટ સાચવ્યો અને સમજાવ્યો.", "Enter your Health PIN to open your reports.": "તમારા રિપોર્ટ ખોલવા આરોગ્ય PIN દાખલ કરો.", "Unlock": "ખોલો", "Maximum file size": "મહત્તમ ફાઇલ કદ", "Only you can see your health reports. Panchayat officials cannot.": "તમારા આરોગ્ય રિપોર્ટ ફક્ત તમે જ જોઈ શકો છો. પંચાયત અધિકારીઓ જોઈ શકતા નથી." },
  pa: { "Title (optional)": "ਸਿਰਲੇਖ (ਵਿਕਲਪਿਕ)", "Download original file": "ਮੂਲ ਫ਼ਾਈਲ ਡਾਊਨਲੋਡ ਕਰੋ", "Latest report": "ਤਾਜ਼ਾ ਰਿਪੋਰਟ", "Report saved and explained.": "ਰਿਪੋਰਟ ਸੰਭਾਲੀ ਗਈ ਅਤੇ ਸਮਝਾਈ ਗਈ।", "Enter your Health PIN to open your reports.": "ਆਪਣੀਆਂ ਰਿਪੋਰਟਾਂ ਖੋਲ੍ਹਣ ਲਈ ਸਿਹਤ PIN ਦਰਜ ਕਰੋ।", "Unlock": "ਖੋਲ੍ਹੋ", "Maximum file size": "ਵੱਧ ਤੋਂ ਵੱਧ ਫ਼ਾਈਲ ਆਕਾਰ", "Only you can see your health reports. Panchayat officials cannot.": "ਤੁਹਾਡੀਆਂ ਸਿਹਤ ਰਿਪੋਰਟਾਂ ਸਿਰਫ਼ ਤੁਸੀਂ ਦੇਖ ਸਕਦੇ ਹੋ। ਪੰਚਾਇਤ ਅਧਿਕਾਰੀ ਨਹੀਂ ਦੇਖ ਸਕਦੇ।" },
  or: { "Title (optional)": "ଶୀର୍ଷକ (ଇଚ୍ଛାଧୀନ)", "Download original file": "ମୂଳ ଫାଇଲ ଡାଉନଲୋଡ କରନ୍ତୁ", "Latest report": "ସର୍ବଶେଷ ରିପୋର୍ଟ", "Report saved and explained.": "ରିପୋର୍ଟ ସଞ୍ଚୟ ହେଲା ଓ ବୁଝାଇ ଦିଆଗଲା।", "Enter your Health PIN to open your reports.": "ଆପଣଙ୍କ ରିପୋର୍ଟ ଖୋଲିବାକୁ ସ୍ୱାସ୍ଥ୍ୟ PIN ଦିଅନ୍ତୁ।", "Unlock": "ଖୋଲନ୍ତୁ", "Maximum file size": "ସର୍ବାଧିକ ଫାଇଲ ଆକାର", "Only you can see your health reports. Panchayat officials cannot.": "ଆପଣଙ୍କ ସ୍ୱାସ୍ଥ୍ୟ ରିପୋର୍ଟ କେବଳ ଆପଣ ଦେଖିପାରିବେ। ପଞ୍ଚାୟତ ଅଧିକାରୀ ଦେଖିପାରିବେ ନାହିଁ।" },
  ur: { "Title (optional)": "عنوان (اختیاری)", "Download original file": "اصل فائل ڈاؤن لوڈ کریں", "Latest report": "تازہ ترین رپورٹ", "Report saved and explained.": "رپورٹ محفوظ ہوگئی اور سمجھا دی گئی۔", "Enter your Health PIN to open your reports.": "اپنی رپورٹیں کھولنے کے لیے صحت PIN درج کریں۔", "Unlock": "کھولیں", "Maximum file size": "فائل کا زیادہ سے زیادہ سائز", "Only you can see your health reports. Panchayat officials cannot.": "آپ کی صحت کی رپورٹیں صرف آپ دیکھ سکتے ہیں۔ پنچایت افسران نہیں دیکھ سکتے۔" },
};
const ht = (s, ...a) => { let o = (HR.map && HR.map[s]) || s; a.forEach((x, i) => { o = o.split("{" + i + "}").join(x); }); return o; };
const HR_LEVEL = [["Normal", "ok"], ["Worth noting", "w"], ["See a doctor soon", "b"], ["Urgent", "b"]];
const hrLevel = l => HR_LEVEL[Math.max(0, Math.min(3, l | 0))];
const hrDate = iso => { if (!iso) return "–"; const d = new Date(iso + "T00:00:00Z"); return isNaN(d) ? esc(iso) : new Intl.DateTimeFormat(loc(), { timeZone: "UTC", day: "numeric", month: "short", year: "numeric" }).format(d); };
const hrWho = m => m ? (m.is_self ? ht("Me") : m.name) : "";
const hrCur = () => HR.members.find(m => m.id === HR.member) || HR.members.find(m => m.is_self) || HR.members[0];

async function hrLoadText() {
  if (HR.lang === LANG) return;
  let map = {};
  if (LANG !== "en") { try { map = await api("/api/hrm/pack/" + LANG) || {}; } catch (e) { map = {}; } }
  HR.map = Object.assign(map, (typeof HRM_EXTRA !== "undefined" && HRM_EXTRA[LANG]) || {}, HR_TX[LANG] || {});
  HR.lang = LANG;
}
// Tabs shown at the top of the Health camps page for citizens: "Health camps" | "My health reports"
const healthTabs = on => ME && ME.role === "citizen" ? `<div class="tabs htabs mb" role="tablist">
  <a href="#health" role="tab" aria-selected="${on === "camps"}">${ic("heart")} ${esc(t("n_health"))}</a>
  <a href="#hrm" role="tab" aria-selected="${on === "reports"}">${ic("pulse")} ${esc(ht("My Medical Reports"))}</a></div>` : "";

async function pgHealthReports(v, alive) {
  await hrLoadText(); if (!alive()) return;
  $$('[data-r="health"]').forEach(a => a.classList.add("on"));
  v.innerHTML = page(t("n_health"), "", `${healthTabs("reports")}<div id="hrBody"><div class="empty">${t("loading")}</div></div>`);
  const box = $("#hrBody", v);
  try { HR.members = await api("/api/hrm/members"); }
  catch (e) { if (!alive()) return; if (e.status === 423) return hrLock(box, alive); box.innerHTML = `<div class="msg show b">${esc(e.message)}</div>`; return; }
  if (!alive()) return;
  if (!HR.members.some(m => m.id === HR.member)) HR.member = (HR.members.find(m => m.is_self) || HR.members[0] || {}).id;
  if (!HR.status) { try { HR.status = await api("/api/hrm/status"); } catch (e) { HR.status = { max_upload_mb: 10 }; } }
  hrShow(box, alive);
}
function hrGo(box, alive, view, rid) { HR.view = view; HR.rid = rid ?? null; hrShow(box, alive); box.scrollIntoView({ block: "start", behavior: "smooth" }); }
async function hrShow(box, alive) {
  box.innerHTML = `<div class="empty">${t("loading")}</div>`;
  try {
    if (HR.view === "report" && HR.rid) await hrReport(box, alive);
    else if (HR.view === "add") await hrAdd(box, alive);
    else if (HR.view === "trends") await hrTrends(box, alive);
    else if (HR.view === "ask") await hrAsk(box, alive);
    else await hrList(box, alive);
  } catch (e) { if (!alive()) return; if (e.status === 423) return hrLock(box, alive); box.innerHTML = `<div class="msg show b">${esc(e.message)}</div>`; }
}
const hrPeople = () => `<div class="hr-people">${HR.members.map(m => `<button type="button" class="chip${m.id === HR.member ? " on" : ""}" data-m="${m.id}">${esc(hrWho(m))}${m.is_self ? "" : ` <small>${esc(ht(m.relation))}</small>`}</button>`).join("")}<button type="button" class="chip add" id="hrAddM">+ ${esc(ht("Add a family member"))}</button></div>`;
const hrBar = cur => `<div class="hr-bar">${[["list", "All reports"], ["add", "Upload Medical Report"], ["trends", "Health Trends"], ["ask", "AI Health Assistant"]]
  .map(([k, l]) => `<button type="button" class="btn ${cur === k ? "p" : "o"} sm" data-v="${k}">${esc(ht(l))}</button>`).join("")}</div>`;
function hrWire(box, alive) {
  $$("[data-v]", box).forEach(b => b.addEventListener("click", () => hrGo(box, alive, b.dataset.v)));
  $$("[data-m]", box).forEach(b => b.addEventListener("click", () => { HR.member = +b.dataset.m; hrShow(box, alive); }));
  $("#hrAddM", box)?.addEventListener("click", () => hrMemberDlg(box, alive));
}
const hrNote = () => `<p class="hint">🔒 ${esc(ht("Only you can see your health reports. Panchayat officials cannot."))}</p>`;
const hrDisclaimer = () => `<p class="hr-disc" role="note">${esc(ht((HR.status && HR.status.disclaimer) || "Health ReportMate explains reports in simple words. It is not a doctor and does not diagnose or prescribe."))}</p>`;

async function hrList(box, alive) {
  const m = hrCur(), reps = await api("/api/hrm/reports" + (m ? "?member_id=" + m.id : "")); if (!alive()) return;
  box.innerHTML = `${hrBar("list")}${hrPeople()}${hrNote()}
    ${reps.length ? `<div class="card">${reps.map(r => { const L = hrLevel(r.level); return `<button type="button" class="li hr-item" data-r="${r.id}"><span><b>${esc(r.title)}</b><br><small class="muted">${esc(hrWho(m))} · ${hrDate(r.report_date)}</small></span>${pill(L[1], ht(L[0]))}</button>`; }).join("")}</div>`
      : `<div class="card">${empty(ht("No reports here yet"))}<p class="muted">${esc(ht("Add a blood test, scan or X-ray report. You can paste the text, upload the PDF from the lab, or take a photo."))}</p><button type="button" class="btn p" data-v="add">${esc(ht("Upload Medical Report"))}</button></div>`}`;
  hrWire(box, alive);
  $$(".hr-item", box).forEach(b => b.addEventListener("click", () => hrGo(box, alive, "report", +b.dataset.r)));
}

function hrShrink(file, maxSide = 2200, quality = 0.85) {  // big phone photos are resized in the browser before upload
  return new Promise(res => {
    if (!file.type.startsWith("image/") || file.size < 1.5e6) return res(file);
    const img = new Image(), url = URL.createObjectURL(file);
    img.onload = () => { const k = Math.min(1, maxSide / Math.max(img.width, img.height)), c = document.createElement("canvas");
      c.width = Math.round(img.width * k); c.height = Math.round(img.height * k); c.getContext("2d").drawImage(img, 0, 0, c.width, c.height);
      c.toBlob(b => { URL.revokeObjectURL(url); res(b ? new File([b], "photo.jpg", { type: "image/jpeg" }) : file); }, "image/jpeg", quality); };
    img.onerror = () => { URL.revokeObjectURL(url); res(file); };
    img.src = url;
  });
}
async function hrAdd(box, alive) {
  const samples = await api("/api/hrm/samples").catch(() => []); if (!alive()) return;
  const m = hrCur(), mb = (HR.status && HR.status.max_upload_mb) || 10, today = new Date().toISOString().slice(0, 10);
  box.innerHTML = `${hrBar("add")}<form id="hrF" class="card">
    <p class="muted">${esc(ht("Upload the PDF from the lab, take a photo of the report, or copy the report text and paste it below. The report is analysed by built-in medical language rules and stored encrypted."))}</p>
    <div class="g2"><div><label for="hrM">${esc(ht("Whose report is this?"))}</label><select id="hrM" name="member_id">${HR.members.map(x => `<option value="${x.id}"${x.id === (m && m.id) ? " selected" : ""}>${esc(x.is_self ? ht("Me") + " (" + x.name + ")" : x.name + " – " + ht(x.relation))}</option>`).join("")}</select></div>
      <div><label for="hrD">${esc(ht("Report date"))}</label><input id="hrD" type="date" name="report_date" max="${today}"><small class="muted">${esc(ht("Leave empty to read it from the report"))}</small></div></div>
    <label for="hrT">${esc(ht("Title (optional)"))}</label><input id="hrT" name="title" maxlength="120">
    <label for="hrFile">${esc(ht("Upload PDF, photo or text file"))}</label><input id="hrFile" type="file" accept=".pdf,.txt,.png,.jpg,.jpeg,.webp,application/pdf,image/*">
    <p class="mini"><label class="btn o sm" style="cursor:pointer">📷 ${esc(ht("Take a photo"))}<input type="file" accept="image/*" capture="environment" id="hrCam" hidden></label> <span class="muted" id="hrFn"></span></p>
    <label for="hrX">${esc(ht("…or paste the report text"))}</label><textarea id="hrX" name="text" rows="7" maxlength="60000" placeholder="Haemoglobin 11.2 g/dL  13.0 - 17.0"></textarea>
    ${samples.length ? `<p class="mini"><label for="hrS">${esc(ht("Try a sample:"))}</label> <select id="hrS" style="width:auto"><option value="">${esc(ht("Choose…"))}</option>${samples.map((s, i) => `<option value="${i}">${esc(s.file.replace(".txt", "").replace(/_/g, " "))}</option>`).join("")}</select></p>` : ""}
    <div class="hr-prog" id="hrP" hidden><i></i></div>
    <p class="mini"><button class="btn p" id="hrGo">${esc(ht("Explain this report"))}</button> <small class="muted">${esc(ht("Maximum file size"))}: ${mb} MB</small></p>
    <div class="msg" id="hrE" role="alert"></div></form>`;
  hrWire(box, alive);
  let picked = null;
  const setF = f => { picked = f || null; $("#hrFn", box).textContent = f ? f.name : ""; };
  $("#hrFile", box).addEventListener("change", e => setF(e.target.files[0]));
  $("#hrCam", box).addEventListener("change", e => setF(e.target.files[0]));
  $("#hrS", box)?.addEventListener("change", e => { if (e.target.value !== "") $("#hrX", box).value = samples[+e.target.value].text; });
  $("#hrF", box).addEventListener("submit", async e => {
    e.preventDefault(); const err = $("#hrE", box), btn = $("#hrGo", box); err.className = "msg";
    const fd = new FormData();
    fd.append("member_id", $("#hrM", box).value); fd.append("report_date", $("#hrD", box).value); fd.append("title", $("#hrT", box).value.trim()); fd.append("text", $("#hrX", box).value);
    if (picked) { const f = await hrShrink(picked); if (f.size > mb * 1048576) return say(err, false, esc(ht("The file is too large. Take a photo instead, or upload a smaller PDF."))); fd.append("file", f, f.name || "upload"); }
    else if ($("#hrX", box).value.trim().length < 15) return say(err, false, esc(ht("Paste the report text, or upload the report as a PDF or photo.")));
    const bar = $("#hrP", box); bar.hidden = false; bar.firstElementChild.style.width = "0%";
    await busy(btn, async () => {
      try {
        const r = await new Promise((res, rej) => {
          const x = new XMLHttpRequest(); x.open("POST", "/api/hrm/reports"); x.setRequestHeader("X-SP-Request", "1");
          x.upload.onprogress = ev => ev.lengthComputable && (bar.firstElementChild.style.width = Math.round(ev.loaded / ev.total * 100) + "%");
          x.onerror = () => rej(new Error(ht("Upload failed. Check the internet connection and try again.")));
          x.onload = () => { let d = {}; try { d = JSON.parse(x.responseText); } catch (er) {}
            if (x.status === 413) return rej(new Error(ht("The file is too large. Take a photo instead, or upload a smaller PDF.")));
            let msg = d && d.detail; if (Array.isArray(msg)) msg = msg.map(y => y.msg).join(" ");
            x.status < 300 ? res(d) : rej(Object.assign(new Error(ht(msg || t("err_generic"))), { status: x.status })); };
          x.send(fd);
        });
        HR.member = +$("#hrM", box).value; toast(ht("Report saved and explained.")); hrGo(box, alive, "report", r.id);
      } catch (ex) { bar.hidden = true; if (ex.status === 423) return hrLock(box, alive); say(err, false, esc(ex.message)); }
    });
  });
}

function hrLine(e, lab, prev) {
  const L = hrLevel(e.level); let extra = "";
  if (lab && lab.value != null && (lab.low != null || lab.high != null)) {
    const lo = lab.low ?? 0, hi = lab.high ?? (lo * 2 || lab.value * 1.5);
    const min = Math.min(lo * 0.6, lab.value * 0.9), max = Math.max(hi * 1.3, lab.value * 1.1), pct = x => Math.max(0, Math.min(100, (x - min) / ((max - min) || 1) * 100));
    extra = `<div class="hr-range" aria-hidden="true"><div class="trk"><div class="nb" style="left:${pct(lo)}%;width:${pct(hi) - pct(lo)}%"></div><div class="dt l${L[1]}" style="left:${pct(lab.value)}%"></div></div>
      <div class="lb"><span>${esc(ht("Low"))}</span><span>${esc(ht("Normal range"))}</span><span>${esc(ht("High"))}</span></div></div>`;
    if (prev) { const d = lab.value - prev.value; extra += `<small class="muted">${d > 0 ? "▲" : d < 0 ? "▼" : "●"} ${num(prev.value)} · ${hrDate(prev.date)}</small>`; }
  }
  return `<div class="hr-line l${L[1]}"><div class="src">${esc(e.source || "")}</div><div>${esc(e.text)}</div>${extra}</div>`;
}
async function hrReport(box, alive) {
  const r = await api(`/api/hrm/reports/${HR.rid}?lang=${encodeURIComponent(LANG)}`); if (!alive()) return;
  const res = r.result, tr = r.translated, m = HR.members.find(x => x.id === r.member_id), L = hrLevel(res.overall_level);
  HR.member = r.member_id;
  const labs = Object.fromEntries((res.labs || []).map(l => [l.key, l]));
  const lines = res.explanation.map((e, i) => ({ ...e, text: tr.explanation[i] || e.plain })).sort((a, b) => b.level - a.level);
  const imp = res.impression.map((e, i) => ({ ...e, text: tr.impression[i] || e.plain }));
  box.innerHTML = `${hrBar("")}<div class="card">
    <p><button type="button" class="btn o sm" data-v="list">← ${esc(ht("All reports"))}</button></p>
    <h2>${esc(r.title)}</h2><p class="muted">${esc(hrWho(m))} · ${hrDate(r.report_date)}${res.modality ? " · " + esc(res.modality) : ""}</p>
    <div class="hr-verdict l${L[1]}"><p>${pill(L[1], ht(L[0]))}</p><p class="big">${esc(tr.headline)}</p><button type="button" class="btn o sm" id="hrSay">🔊 ${esc(ht("Listen"))}</button></div>
    ${tr.critical.length ? `<div class="msg show b"><b>${esc(ht("Please act on this"))}</b><ul>${tr.critical.map(c => `<li>${esc(c)}</li>`).join("")}</ul></div>` : ""}
    ${imp.length ? `<h3>${esc(ht("Doctor's conclusion"))}</h3>${imp.map(e => hrLine(e)).join("")}` : ""}
    <h3>${esc(ht(res.labs.length && !imp.length ? "Your results, line by line" : "Everything in the report"))}</h3>
    ${lines.map(e => hrLine(e, labs[e.lab], r.previous[e.lab])).join("")}
    <h3>${esc(ht("What you can do"))}</h3>
    <div class="g2"><div class="card soft"><b>${esc(ht("Suggestions"))}</b><ul>${tr.tips.map(x => `<li>${esc(x)}</li>`).join("")}</ul></div>
      <div class="card soft"><b>${esc(ht("Who to show this to"))}</b>${res.suggestions.doctors.length ? `<ul>${res.suggestions.doctors.map(d => `<li>${esc(ht(d))}</li>`).join("")}</ul>` : `<p>${esc(ht("Your family doctor at the next routine visit."))}</p>`}
        <p class="muted"><small>${esc(ht("These are general suggestions, not a diagnosis or prescription."))}</small></p></div></div>
    ${r.retest.length ? `<p class="muted">${esc(ht("Remind me to repeat these tests"))}: ${r.retest.map(x => `<b>${esc(x.name)}</b> (${hrDate(x.date)})`).join(", ")}</p>` : ""}
    ${hrDisclaimer()}
    <p class="mini"><button type="button" class="btn p sm" data-v="ask">${esc(ht("Ask about this report"))}</button>
      ${r.has_file ? `<a class="btn o sm" href="/api/hrm/reports/${r.id}/file">${esc(ht("Download original file"))}</a>` : ""}
      <button type="button" class="btn o sm" id="hrPrint">${esc(t("print"))}</button>
      <button type="button" class="btn bad sm" id="hrDel">${esc(ht("Delete report"))}</button></p></div>`;
  HR.askRid = r.id;
  hrWire(box, alive);
  $("#hrPrint", box).addEventListener("click", () => window.print());
  $("#hrSay", box).addEventListener("click", () => hrSpeak([tr.headline, ...tr.critical, ...imp.map(x => x.text), ...lines.filter(l => l.level > 0).map(l => l.text)].join(". ")));
  $("#hrDel", box).addEventListener("click", async () => {
    if (!confirm(ht("Delete this report permanently?"))) return;
    try { await api(`/api/hrm/reports/${r.id}`, { method: "DELETE" }); toast(ht("Report deleted.")); hrGo(box, alive, "list"); } catch (e) { toast(e.message, true); }
  });
}
function hrSpeak(text) {
  if (!("speechSynthesis" in window)) return;
  speechSynthesis.cancel();
  const u = new SpeechSynthesisUtterance(text);
  const code = ((HR.status && HR.status.languages) || []).find(l => l.code === LANG);
  u.lang = (code && code.speech) || "en-IN"; speechSynthesis.speak(u);
}

async function hrTrends(box, alive) {
  const m = hrCur(), d = await api("/api/hrm/trends?member_id=" + m.id); if (!alive()) return;
  const keys = Object.keys(d);
  const spark = pts => { if (pts.length < 2) return ""; const vs = pts.map(p => p.value), lo = Math.min(...vs), hi = Math.max(...vs), w = 120, h = 30;
    const xy = pts.map((p, i) => `${(i / (pts.length - 1) * w).toFixed(1)},${(h - 3 - (hi === lo ? 0.5 : (p.value - lo) / (hi - lo)) * (h - 6)).toFixed(1)}`).join(" ");
    return `<svg class="hr-spark" viewBox="0 0 ${w} ${h}" aria-hidden="true"><polyline points="${xy}" fill="none" stroke="currentColor" stroke-width="2"/></svg>`; };
  box.innerHTML = `${hrBar("trends")}${hrPeople()}<div class="card"><h3>${esc(ht("How my results are changing"))}</h3>
    ${keys.length ? `<div class="tblwrap"><table><thead><tr><th>${esc(ht("Report"))}</th><th>${esc(ht("Latest"))}</th><th>${esc(ht("Trend"))}</th><th>${esc(ht("Date"))}</th></tr></thead><tbody>${keys.map(k => { const s = d[k], p = s.points, last = p[p.length - 1];
      return `<tr><td><b>${esc(ht(s.name))}</b></td><td>${pill(last.status === "normal" ? "ok" : "w", num(last.value) + " " + (s.unit || ""))}</td><td>${spark(p)}<br><small class="muted">${p.map(x => num(x.value)).join(" → ")}</small></td><td>${hrDate(last.date)}</td></tr>`; }).join("")}</tbody></table></div>`
      : empty(ht("No test results to compare yet"))}</div>`;
  hrWire(box, alive);
}

async function hrAsk(box, alive) {
  const m = hrCur(), reps = await api("/api/hrm/reports?member_id=" + m.id); if (!alive()) return;
  if (!reps.some(r => r.id === HR.askRid)) HR.askRid = null;
  const key = m.id + ":" + (HR.askRid || ""), log = (HR.chat[key] = HR.chat[key] || []);
  const sugg = ["Explain my latest blood test.", "Is this report serious?", "Compare my previous and current reports.", "What questions should I ask my doctor?", "What should I eat?", "Which doctor should I see?"];
  box.innerHTML = `${hrBar("ask")}${hrPeople()}<div class="card">
    <label for="hrR">${esc(ht("Report"))}</label><select id="hrR">${reps.length ? `<option value="">${esc(ht("Latest report"))}</option>` + reps.map(r => `<option value="${r.id}"${r.id === HR.askRid ? " selected" : ""}>${esc(r.title)} · ${hrDate(r.report_date)}</option>`).join("") : `<option value="">${esc(ht("No reports yet"))}</option>`}</select>
    <div class="hr-chips">${sugg.map(s => `<button type="button" class="chip" data-q="${esc(s)}">${esc(ht(s))}</button>`).join("")}</div>
    <div class="hr-chat" id="hrMsgs" aria-live="polite"></div>
    <form id="hrQf" class="hr-comp"><input id="hrQ" maxlength="1000" autocomplete="off" placeholder="${esc(ht("Ask anything about this report…"))}" aria-label="${esc(ht("Ask anything about this report…"))}"><button class="btn p">${esc(ht("Send"))}</button></form>
    ${hrDisclaimer()}</div>`;
  hrWire(box, alive);
  const msgs = $("#hrMsgs", box);
  const draw = () => { msgs.innerHTML = (log.length ? log : [{ role: "bot", text: ht("Hello! I've read this report. Ask me what any word or value means, what to eat, or which doctor to see.") }])
    .map(x => `<div class="hr-msg ${x.role}">${esc(x.text)}</div>`).join(""); msgs.scrollTop = msgs.scrollHeight; };
  draw();
  const send = async (text, shown) => {
    text = (text || "").trim(); if (!text) return;
    log.push({ role: "user", text: shown || text }); draw(); $("#hrQ", box).value = "";
    try { const r = await api("/api/hrm/chat", { method: "POST", body: { member_id: m.id, report_id: +$("#hrR", box).value || null, message: text, lang: LANG, history: log.slice(-7, -1) } });
      if (!alive()) return; log.push({ role: "bot", text: r.answer }); draw(); }
    catch (e) { log.pop(); draw(); toast(e.message, true); }
  };
  $("#hrQf", box).addEventListener("submit", e => { e.preventDefault(); send($("#hrQ", box).value); });
  $$("[data-q]", box).forEach(b => b.addEventListener("click", () => send(b.dataset.q, b.textContent)));
}

function hrMemberDlg(box, alive) {
  const rel = ["Mother", "Father", "Wife", "Husband", "Son", "Daughter", "Grandmother", "Grandfather", "Sister", "Brother", "Other"];
  const b = openDlg(ht("Add a family member"), `<form id="hrMf"><label for="hmN">${esc(ht("Name"))}</label><input id="hmN" maxlength="80" required>
    <div class="g3"><div><label for="hmR">${esc(ht("Relation"))}</label><select id="hmR">${rel.map(x => `<option value="${x}">${esc(ht(x))}</option>`).join("")}</select></div>
      <div><label for="hmA">${esc(ht("Age"))}</label><input id="hmA" type="number" min="0" max="120"></div>
      <div><label for="hmG">${esc(ht("Gender"))}</label><select id="hmG"><option value="F">${esc(ht("Female"))}</option><option value="M">${esc(ht("Male"))}</option><option value="O">${esc(ht("Other"))}</option></select></div></div>
    <p class="mt"><button class="btn p">${esc(ht("Add"))}</button></p><div class="msg" id="hmE"></div></form>`);
  $("#hrMf", b).addEventListener("submit", async e => {
    e.preventDefault();
    try { const age = $("#hmA", b).value;
      const r = await api("/api/hrm/members", { method: "POST", body: { name: $("#hmN", b).value.trim(), relation: $("#hmR", b).value, age: age === "" ? null : +age, gender: $("#hmG", b).value } });
      HR.members = await api("/api/hrm/members"); HR.member = (r && r.id) || HR.member; dlg.close(); if (alive()) hrShow(box, alive); }
    catch (err) { say($("#hmE", b), false, esc(err.message)); }
  });
}

function hrLock(box, alive) {
  box.innerHTML = `<form class="card" id="hrLk" style="max-width:420px"><h3>🔒 ${esc(ht("Health PIN"))}</h3><p>${esc(ht("Enter your Health PIN to open your reports."))}</p>
    <input id="hrPin" type="password" inputmode="numeric" autocomplete="off" maxlength="12" aria-label="${esc(ht("Health PIN"))}"><p class="mt"><button class="btn p">${esc(ht("Unlock"))}</button></p><div class="msg" id="hrLe"></div></form>`;
  $("#hrLk", box).addEventListener("submit", async e => {
    e.preventDefault();
    try { await api("/api/hrm/unlock", { method: "POST", body: { pin: $("#hrPin", box).value } }); render(); }
    catch (err) { say($("#hrLe", box), false, esc(err.message)); }
  });
}
