/* Health ReportMate (integrated ReportMate) — shell, API, voice, navigation.
   Signed in through the existing Sabha Pramaan session cookie: there is no second login. */
"use strict";
const API = "/api/hrm";
const S = {
  installEvt: null,
  standalone: matchMedia("(display-mode: standalone)").matches || navigator.standalone === true,
  me: null, members: [], member: null, lang: "en", status: null, chatLog: {}, speaking: null,
  trend: { from: "", to: "", compare: null },
};
const $ = (sel, el = document) => el.querySelector(sel);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const LEVEL = [
  { w: "Normal", cls: "l0" }, { w: "Worth noting", cls: "l1" },
  { w: "See a doctor soon", cls: "l2" }, { w: "Urgent", cls: "l3" },
].map((l) => Object.defineProperty(l, "word", { get: () => t(l.w) }));
const I = {
  dashboard: '<rect x="3.5" y="3.5" width="7" height="8" rx="1.5"/><rect x="13.5" y="3.5" width="7" height="5" rx="1.5"/><rect x="13.5" y="11.5" width="7" height="9" rx="1.5"/><rect x="3.5" y="14.5" width="7" height="6" rx="1.5"/>',
  reports: '<path d="M7 3h7l5 5v13H7z"/><path d="M14 3v5h5M10 13h6M10 17h6"/>',
  add: '<circle cx="12" cy="12" r="9"/><path d="M12 8v8M8 12h8"/>',
  trends: '<path d="M4 19V5M4 19h16"/><path d="M7 15l4-4 3 3 5-6"/>',
  ask: '<path d="M5 5h14v10H10l-5 4z"/><path d="M9 10h6"/>',
  family: '<circle cx="9" cy="8" r="3"/><circle cx="17" cy="9" r="2.4"/><path d="M3 19c0-3.3 2.7-5.5 6-5.5s6 2.2 6 5.5M15 14.2c3 0 5.5 1.8 5.5 4.8"/>',
  summary: '<path d="M6 3h12v18H6z"/><path d="M9 8h6M9 12h6M9 16h3"/>',
  appointments: '<rect x="3.5" y="5" width="17" height="15" rx="2"/><path d="M8 3v4M16 3v4M3.5 10h17M12 13v4M10 15h4"/>',
  medicines: '<rect x="3" y="9" width="18" height="7" rx="3.5" transform="rotate(-35 12 12.5)"/><path d="M9.2 8.6l5.6 8"/>',
  tests: '<path d="M9 3h6M10 3v6l-5 9a2 2 0 002 3h10a2 2 0 002-3l-5-9V3"/><path d="M7.5 15h9"/>',
  privacy: '<path d="M12 3l7 3v6c0 4.5-3 7.6-7 9-4-1.4-7-4.5-7-9V6z"/><path d="M9 12l2 2 4-4"/>',
  more: '<circle cx="5" cy="12" r="1.6"/><circle cx="12" cy="12" r="1.6"/><circle cx="19" cy="12" r="1.6"/>',
  speaker: '<path d="M4 9h4l5-4v14l-5-4H4z"/><path d="M16 9a4 4 0 010 6M18.5 6.5a7.5 7.5 0 010 11"/>',
  stop: '<rect x="6" y="6" width="12" height="12" rx="2"/>',
  mic: '<rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5 11a7 7 0 0014 0M12 18v3"/>',
  send: '<path d="M4 12l16-8-6 16-2-7z"/>',
  download: '<path d="M12 4v11M7 10l5 5 5-5M5 20h14"/>',
  phone: '<rect x="7" y="2.5" width="10" height="19" rx="2.5"/><path d="M11 18.5h2"/>',
  care: '<rect x="3.5" y="5" width="17" height="15" rx="2"/><path d="M8 3v4M16 3v4M3.5 10h17M12 13v4M10 15h4"/>',
  bell: '<path d="M6 16V11a6 6 0 0112 0v5l1.5 2h-15z"/><path d="M10 20a2 2 0 004 0"/>',
  whatsapp: '<path d="M4 20l1.3-3.9A8 8 0 1112 20a8 8 0 01-3.9-1z"/><path d="M9 9.5c0 3 2.5 5.5 5.5 5.5l1-1.5-2-1-1 1c-1-.4-1.6-1-2-2l1-1-1-2z"/>',
  map: '<path d="M12 21s-6-5.3-6-10a6 6 0 0112 0c0 4.7-6 10-6 10z"/><circle cx="12" cy="11" r="2.2"/>',
  call: '<path d="M5 4h4l2 5-2.5 1.5a11 11 0 005 5L15 13l5 2v4a1 1 0 01-1 1A16 16 0 014 5a1 1 0 011-1z"/>',
  camera: '<path d="M4 8h3l2-3h6l2 3h3v11H4z"/><circle cx="12" cy="13" r="3.5"/>',
  print: '<path d="M7 9V3h10v6M7 17H4v-8h16v8h-3"/><path d="M7 14h10v7H7z"/>',
  share: '<circle cx="6" cy="12" r="2.5"/><circle cx="18" cy="6" r="2.5"/><circle cx="18" cy="18" r="2.5"/><path d="M8.2 10.8l7.6-3.6M8.2 13.2l7.6 3.6"/>',
  camp: '<path d="M3 20l9-15 9 15z"/><path d="M12 11v5M9.5 13.5h5"/>',
  lock: '<rect x="5" y="10" width="14" height="10" rx="2"/><path d="M8 10V7a4 4 0 018 0v3"/>',
  back: '<path d="M15 5l-7 7 7 7"/>',
};
const icon = (n, s = 20) => `<svg viewBox="0 0 24 24" width="${s}" height="${s}" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${I[n] || ""}</svg>`;
const initials = (n) => (n || "?").trim().split(/\s+/).map((w) => w[0]).slice(0, 2).join("").toUpperCase();
const logo = (s = 28) => `<svg width="${s}" height="${s}" viewBox="0 0 32 32" aria-hidden="true"><rect width="32" height="32" rx="7" fill="#f6e3cf"/><path class="logo-ecg" pathLength="1" d="M6.5 17h5l2.4-6.5 3.4 11.5 2.4-5.5h5.8" stroke="#7a1f2b" stroke-width="2.4" fill="none" stroke-linecap="round" stroke-linejoin="round"/></svg>`;
const langOptions = (sel) => (S.status?.languages || [{ code: "en", name: "English", native: "English" }])
  .map((l) => `<option value="${l.code}" ${l.code === sel ? "selected" : ""}>${l.native}${l.code !== "en" ? " — " + l.name : ""}</option>`).join("");
const fmtTs = (ts) => { const d = new Date(ts * 1000); return `${d.getDate()} ${txMonth(d.getMonth())} ${d.getFullYear()}, ${fmtClock(d)}`; };
const disclaimerHTML = () => `<p class="disclaimer" role="note">${esc(t(S.status?.disclaimer || "Health ReportMate explains reports in simple words. It is not a doctor and does not diagnose or prescribe."))}</p>`;
const whoName = (m) => (m && (m.is_self || m.relation === "Self") ? t("Me") : (m ? m.name : ""));

function toast(msg) {
  const el = $("#toast"); el.textContent = msg; el.classList.add("show");
  clearTimeout(el._h); el._h = setTimeout(() => el.classList.remove("show"), 3600);
}

const detailOf = (d) => { let m = d && d.detail; if (Array.isArray(m)) m = m.map((x) => String(x.msg || "").replace(/^Value error, /, "")).join(" "); return typeof m === "string" ? m : ""; };
function goLogin() { location.href = "/#login"; }

async function api(path, opts = {}) {
  const headers = { "X-SP-Request": "1", ...(opts.headers || {}) };
  let body = opts.body;
  if (opts.json !== undefined) { headers["Content-Type"] = "application/json"; body = JSON.stringify(opts.json); }
  let res;
  try { res = await fetch(API + path, { method: opts.method || "GET", headers, body, credentials: "same-origin" }); }
  catch { throw new Error(navigator.onLine ? "Can't reach the Sabha Pramaan server. Please try again." : "You're offline. Connect to the internet to see your health records."); }
  if (res.status === 401) { goLogin(); throw new Error("Please sign in to Sabha Pramaan first."); }
  if (res.status === 423 && !opts.noLock) { renderLock(); throw new Error(t("Health ReportMate is locked.")); }
  if (opts.raw) { if (!res.ok) throw new Error(detailOf(await res.json().catch(() => ({}))) || "Something went wrong."); return res; }
  const data = await res.json().catch(() => ({}));
  if (!res.ok) { const e = new Error(detailOf(data) || "Something went wrong."); e.status = res.status; throw e; }
  return data;
}

function busy(btn, on, label) {
  if (!btn) return;
  if (on) { btn._t = btn.innerHTML; btn.disabled = true; btn.innerHTML = `<span class="spin"></span> ${esc(t(label || "Working…"))}`; }
  else { btn.disabled = false; if (btn._t !== undefined) btn.innerHTML = btn._t; }
}
async function download(path, name) {
  const res = await api(path, { raw: true });
  const a = document.createElement("a"); a.href = URL.createObjectURL(await res.blob()); a.download = name; a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 4000);
}

/* ============================== voice ============================== */
function speechCode(lang = S.lang) { return (S.status?.languages.find((l) => l.code === lang) || {}).speech || "en-IN"; }
function stopSpeaking() {
  try { speechSynthesis.cancel(); } catch {}
  if (S.speaking?.audio) S.speaking.audio.pause();
  if (S.speaking?.btn) S.speaking.btn.innerHTML = S.speaking.btn._icon;
  S.speaking = null;
}
async function speak(text, btn) {
  if (S.speaking && S.speaking.btn === btn) { stopSpeaking(); return; }
  stopSpeaking();
  if (btn) { btn._icon = btn.innerHTML; btn.innerHTML = btn.innerHTML.replace(I.speaker, I.stop); }
  S.speaking = { btn };
  const code = speechCode();
  const voices = "speechSynthesis" in window ? speechSynthesis.getVoices() : [];
  const voice = voices.find((v) => v.lang.toLowerCase() === code.toLowerCase()) || voices.find((v) => v.lang.toLowerCase().startsWith(S.lang));
  if (voice) {
    const u = new SpeechSynthesisUtterance(text);
    u.voice = voice; u.lang = voice.lang; u.rate = 0.92; u.onend = () => stopSpeaking();
    speechSynthesis.speak(u);
    return;
  }
  if (!S.me.external_consent || S.me.offline_mode) {   // online voice needs consent: never sent without it
    stopSpeaking(); toast(t("This browser has no voice for this language. Allow online services in Health privacy settings to use the online voice."));
    return;
  }
  try {
    const res = await api(`/tts?lang=${S.lang}&text=${encodeURIComponent(text.slice(0, 2400))}`, { raw: true });
    const audio = new Audio(URL.createObjectURL(await res.blob()));
    S.speaking.audio = audio; audio.onended = () => stopSpeaking(); audio.play();
  } catch (e) { stopSpeaking(); toast(e.message); }
}
if ("speechSynthesis" in window) speechSynthesis.onvoiceschanged = () => {};

function listen(onText, onDone, btn) {
  const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (!SR) { toast(t("Voice typing works in Chrome or Edge. Please type your question instead.")); return null; }
  const rec = new SR();
  rec.lang = speechCode(); rec.interimResults = true; rec.continuous = false;
  let final = "";
  rec.onresult = (e) => { let txt = ""; for (const r of e.results) txt += r[0].transcript; final = txt; onText(txt); };
  rec.onerror = (e) => toast(e.error === "not-allowed" ? t("Allow microphone access in the browser to use voice.") : t("Didn't catch that. Try again."));
  rec.onend = () => { btn?.classList.remove("on"); onDone(final); };
  btn?.classList.add("on");
  rec.start();
  return rec;
}

/* ============================== gates: not a citizen, locked, first visit ============================== */
function gate(html) { $("#app").innerHTML = `<div class="tri"></div><div class="gate"><div class="card">${logo(44)}${html}</div></div>`; }
function renderNotCitizen(msg) {
  gate(`<h1>${t("Health ReportMate")}</h1><p>${esc(msg)}</p><p><a class="btn" href="/">${t("Back to Sabha Pramaan")}</a></p>`);
}
function renderLock() {
  stopSpeaking();
  gate(`<h1>${icon("lock", 22)} ${t("Health ReportMate is locked")}</h1>
    <p class="sub">${t("Enter your Health PIN to open your medical records.")}</p>
    <form id="unl" class="pinrow"><label class="f" style="margin:0"><span>${t("Health PIN")}</span>
      <input class="input" id="pin" type="password" inputmode="numeric" autocomplete="off" maxlength="12" required></label>
      <button class="btn">${t("Unlock")}</button></form><p class="err" id="unlErr"></p>
    <p class="muted" style="font-size:14px">${t("Forgot the PIN? Health records can't be opened without it. You can delete all health data from a session that is unlocked, or contact support.")}</p>
    <p><a href="/">← ${t("Back to Sabha Pramaan")}</a></p>`);
  $("#pin").focus();
  $("#unl").onsubmit = async (e) => {
    e.preventDefault();
    const b = e.target.querySelector(".btn"); busy(b, true, "Checking…");
    try { await api("/unlock", { method: "POST", json: { pin: $("#pin").value }, noLock: true }); boot(); }
    catch (err) { busy(b, false); $("#unlErr").textContent = err.message; }
  };
}
function renderIntro() {
  gate(`<p class="hero-hi" style="margin-top:14px">${t("Welcome")}, ${esc(S.me.first_name)}</p>
    <h1>${t("Health ReportMate")}</h1><p class="sub" style="margin-top:-6px">${t("Your Health, Your Understanding")}</p>
    <p>${t("Understand your lab and scan reports in simple words, in your language, and keep your family's health records in one place.")}</p>
    <ul>
      <li>${t("You use your existing Sabha Pramaan login. No new account is needed.")}</li>
      <li>${t("Your reports are stored encrypted. Panchayat officials and administrators cannot see them.")}</li>
      <li>${t("Reports are explained on the Sabha Pramaan server by built-in medical language rules, in 12 Indian languages, without any online AI.")}</li>
      <li>${t("You can download or delete all your health data at any time.")}</li>
    </ul>
    <label class="check"><input type="checkbox" id="ext"> <span>${t("Optional: allow online services (AI to read photos and answer questions, online translation and voice). Names, phone numbers and IDs are removed first, but photos are sent as they are. You can change this any time in Health privacy settings.")}</span></label>
    <div class="row" style="margin-top:14px"><button class="btn" id="go">${t("Open Health ReportMate")}</button><a class="btn ghost" href="/">${t("Not now")}</a></div>`);
  $("#go").onclick = async (e) => {
    busy(e.currentTarget, true);
    try { S.me = await api("/me", { method: "PUT", json: { privacy_ack: true, external_consent: $("#ext").checked } }); boot(); }
    catch (err) { busy(e.currentTarget, false); toast(err.message); }
  };
}

/* ============================== shell ============================== */
async function loadMembers() { S.members = await api("/members"); }
const self = () => S.members.find((m) => m.is_self) || S.members[0];
const current = () => S.members.find((m) => m.id === S.member) || self();
const NAV = [
  ["dashboard", "Health Dashboard", 1], ["add", "Upload Medical Report", 1], ["reports", "My Medical Reports", 1], ["trends", "Health Trends"],
  ["ask", "AI Health Assistant", 1], ["family", "Family Health Profiles"], ["summary", "Doctor Visit Summary"], ["appointments", "Appointments"],
  ["medicines", "Medicine Reminders"], ["tests", "Repeat Test Reminders"], ["privacy", "Health Privacy Settings"],
];

function initialLang() {
  if (S.me.language && S.me.language !== "en") return S.me.language;
  try { const sp = JSON.parse(localStorage.getItem("sp_lang") || "null"); if (sp && S.status.languages.some((l) => l.code === sp)) return sp; } catch {}
  return S.me.language || "en";
}

async function boot() {
  S.status = S.status || await api("/status");
  try { S.me = await api("/me"); }
  catch (e) { if (e.status === 403) return renderNotCitizen(e.message); if (e.status === 503) return renderNotCitizen(e.message); throw e; }
  S.lang = initialLang();
  await loadUIText(S.lang);
  if (S.me.locked) return renderLock();
  if (!S.me.privacy_ack) return renderIntro();
  await loadMembers();
  renderShell();
  if (!location.hash || location.hash === "#") location.hash = "#/dashboard";
  route();
  setTimeout(pollReminders, 1500);
}

function renderShell() {
  $("#app").innerHTML = `
  <div class="tri"></div>
  <div class="shell">
    <nav class="rail" aria-label="Health ReportMate">
      <div class="brand">${logo()}<div>${t("Health ReportMate")}<small class="tag-line">${t("Your Health, Your Understanding")}</small></div></div>
      <div class="nav">${NAV.map(([k, label, mob]) => `<a href="#/${k}" data-k="${k}" ${mob ? "data-mob" : ""}>${icon(k)}<span>${esc(t(label))}</span></a>`).join("")}
        <button class="more" id="more" type="button" aria-expanded="false">${icon("more")}<span>${t("More")}</span></button></div>
      <div class="foot"><a class="back-sp" href="/">${icon("back", 16)} ${t("Back to Sabha Pramaan")}</a>
        ${S.me.pin_set ? `<button id="lockNow">${t("Lock health records")}</button>` : ""}</div>
    </nav>
    <main>
      <div class="topbar">
        <div class="people" id="people" role="group" aria-label="${esc(t("Whose records"))}"></div>
        ${S.me.offline_mode ? `<span class="pill-offline">${t("Offline mode")}</span>` : ""}
        <button class="btn quiet install" id="install" ${S.installEvt ? "" : "hidden"}>${icon("download", 18)} ${t("Install app")}</button>
        <label class="lang"><span class="sr">${t("Language")}</span>${icon("speaker", 18)}<select id="lang">${langOptions(S.lang)}</select></label>
      </div>
      <div class="page" id="page"></div>
    </main>
  </div>`;
  $("#install").onclick = installApp;
  const rail = $(".rail");
  $("#more").onclick = () => { const open = rail.classList.toggle("open"); $("#more").setAttribute("aria-expanded", open); $("#more span").textContent = t(open ? "Close" : "More"); };
  rail.querySelectorAll(".nav a").forEach((a) => a.addEventListener("click", () => { rail.classList.remove("open"); $("#more span").textContent = t("More"); }));
  $("#lockNow")?.addEventListener("click", async () => { await api("/lock", { method: "POST" }).catch(() => {}); renderLock(); });
  $("#lang").onchange = async (e) => {
    S.lang = e.target.value; stopSpeaking();
    try { localStorage.setItem("sp_lang", JSON.stringify(S.lang)); } catch {}
    api("/me", { method: "PUT", json: { language: S.lang } }).catch(() => {});
    await loadUIText(S.lang);
    renderShell(); route();
  };
  renderPeople();
}

const ALL_OK = ["dashboard", "reports", "appointments", "medicines", "tests", "privacy"];
function renderPeople() {
  const view = location.hash.split("/")[1] || "dashboard";
  const allowAll = ALL_OK.includes(view);
  if (!allowAll && S.member === null) S.member = self()?.id;
  const chips = (allowAll ? [{ id: null, name: t("Everyone"), relation: "" }] : []).concat(S.members);
  const box = $("#people"); if (!box) return;
  box.innerHTML = chips.map((m) => `
    <button class="person" aria-pressed="${S.member === m.id}" data-id="${m.id ?? ""}">
      <span class="av">${m.id === null ? "✱" : esc(initials(m.name))}</span>${esc(m.id === null ? m.name : whoName(m))}
    </button>`).join("");
  box.querySelectorAll(".person").forEach((b) => (b.onclick = () => { S.member = b.dataset.id ? +b.dataset.id : null; route(); }));
}

function countUp(root) {
  if (matchMedia("(prefers-reduced-motion: reduce)").matches) return;
  root.querySelectorAll("[data-count]").forEach((el) => {
    const n = +el.dataset.count; if (!n) return;
    const t0 = performance.now(), dur = 700;
    const step = (now) => { const p = Math.min(1, (now - t0) / dur); el.textContent = Math.round(n * (1 - Math.pow(1 - p, 3))); if (p < 1) requestAnimationFrame(step); };
    el.textContent = "0"; requestAnimationFrame(step);
  });
}

function route() {
  if (!S.me || !$("#page")) return;
  stopSpeaking();
  const [, view = "dashboard", id, extra] = location.hash.split("/");
  const navKey = { report: "reports" }[view] || view;
  document.querySelectorAll(".nav a").forEach((a) => a.setAttribute("aria-current", a.dataset.k === navKey ? "page" : "false"));
  renderPeople();
  const page = $("#page");
  page.innerHTML = `<p class="muted"><span class="spin"></span> ${t("Loading…")}</p>`;
  const views = { dashboard: viewDashboard, reports: viewReports, report: viewReport, add: viewAdd, trends: viewTrends, ask: viewAsk,
    family: viewFamily, summary: viewSummary, appointments: viewAppointments, medicines: (p) => viewReminders(p, "medicine"),
    tests: (p) => viewReminders(p, "test"), privacy: viewPrivacy };
  (views[view] || viewDashboard)(page, id, extra && decodeURIComponent(extra))
    .then(() => countUp(page))
    .catch((e) => { if (e.message !== t("Health ReportMate is locked.")) page.innerHTML = `<p class="err">${esc(e.message)}</p>`; });
  window.scrollTo(0, 0);
}
window.addEventListener("hashchange", () => S.me && route());

/* ============================== install as app ============================== */
function isIOS() { return /iphone|ipad|ipod/i.test(navigator.userAgent) || (navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1); }
window.addEventListener("beforeinstallprompt", (e) => { e.preventDefault(); S.installEvt = e; const b = $("#install"); if (b) b.hidden = false; });
window.addEventListener("appinstalled", () => { S.installEvt = null; const b = $("#install"); if (b) b.hidden = true; toast(t("Sabha Pramaan is installed. Open it from your home screen.")); });
async function installApp() {
  if (!S.installEvt) return;
  S.installEvt.prompt(); await S.installEvt.userChoice;
  S.installEvt = null; $("#install").hidden = true;
}
function showOffline(msg) {
  $("#app").innerHTML = `<div class="tri"></div><div class="offline-screen"><div>${logo(56)}
    <h1>${navigator.onLine ? t("Can't open Health ReportMate") : t("You're offline")}</h1>
    <p class="sub" style="margin:8px auto 20px">${navigator.onLine ? esc(msg) : t("For your privacy, health records are never stored on this device. Connect to the internet to see them.")}</p>
    <button class="btn" onclick="location.reload()">${t("Try again")}</button> <a class="btn ghost" href="/">${t("Back to Sabha Pramaan")}</a></div></div>`;
}
window.addEventListener("online", () => { if (!S.me) location.reload(); });
