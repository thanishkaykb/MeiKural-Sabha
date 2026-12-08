// ------------------------------------------------------------------ site assistant (round button, bottom right, every page)
// Answers come from POST /api/chat (backend/chatbot.py). With an AI key on the server it answers any question in the language
// it was asked in, using this site's data for panchayats and schemes; without one, the site's facts are shown as cards.
// Voice: the microphone button records a question (POST /api/chat/voice turns it into text in the language spoken and
// answers in that language); answers are read aloud with the device's voice, or the server's voice (/api/chat/speak).
(function chatAssistant() {
  const SS = { get(k, d) { try { return JSON.parse(sessionStorage.getItem(k)) ?? d; } catch (e) { return d; } },
               set(k, v) { try { sessionStorage.setItem(k, JSON.stringify(v)); } catch (e) {} } };
  const IC_CHAT = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 12a8 8 0 0 1-11.6 7.1L4 20l1-4.6A8 8 0 1 1 21 12z"/><path d="M8.5 10.5h7M8.5 14h4.5"/></svg>';
  const IC_X = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round"><path d="M6 6l12 12M18 6L6 18"/></svg>';
  const IC_MIC = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5 11a7 7 0 0 0 14 0M12 18v3"/></svg>';
  const IC_STOP = '<svg viewBox="0 0 24 24" fill="currentColor"><rect x="6" y="6" width="12" height="12" rx="2"/></svg>';
  const IC_SPK = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M4 9v6h4l5 4V5L8 9z"/><path d="M16 9a4 4 0 0 1 0 6M18.5 6.5a8 8 0 0 1 0 11"/></svg>';
  const IC_SEND = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M4 12l16-8-6 16-2.5-6.5z"/></svg>';
  const fab = document.createElement("button");
  fab.className = "chatfab"; fab.type = "button"; fab.innerHTML = IC_CHAT;
  fab.setAttribute("aria-haspopup", "dialog"); fab.setAttribute("aria-controls", "chatbox");
  const box = document.createElement("section");
  box.className = "chatbox"; box.id = "chatbox"; box.hidden = true; box.setAttribute("role", "dialog");
  box.innerHTML = `<div class="ch"><div><b data-i="chat_title"></b><small data-i="chat_sub"></small></div>
    <button type="button" class="cnew" data-i="chat_clear"></button><button type="button" class="cx">${IC_X}</button></div>
    <div class="chatlog" aria-live="polite"></div>
    <div class="chatrec" hidden><span class="dot"></span><span class="rt"></span></div>
    <form class="chatin"><textarea rows="1" maxlength="600" data-ip="chat_ph"></textarea><button type="button" class="cmic">${IC_MIC}</button><button type="submit">${IC_SEND}</button></form>
    <div class="chatnote" data-i="chat_note"></div>`;
  document.body.append(fab, box);
  const log = box.querySelector(".chatlog"), form = box.querySelector("form"), ta = box.querySelector("textarea"), sendBtn = form.querySelector("button[type=submit]");
  const micBtn = form.querySelector(".cmic"), recBar = box.querySelector(".chatrec");
  let hist = SS.get("sp_chat", []), busyNow = false, recording = false;

  function labels() {
    box.querySelectorAll("[data-i]").forEach(e => e.textContent = t(e.dataset.i));
    ta.placeholder = t("chat_ph");
    fab.title = t("chat_open"); fab.setAttribute("aria-label", t("chat_open"));
    box.setAttribute("aria-label", t("chat_title"));
    box.querySelector(".cx").setAttribute("aria-label", t("chat_close")); sendBtn.setAttribute("aria-label", t("chat_send"));
    micBtn.setAttribute("aria-label", t(recording ? "chat_mic_stop" : "chat_mic")); micBtn.title = t(recording ? "chat_mic_stop" : "chat_mic");
  }
  // Follow language changes made anywhere on the page.
  new MutationObserver(() => { labels(); if (!box.hidden && !hist.length) draw(); }).observe(document.documentElement, { attributes: true, attributeFilter: ["lang"] });

  const gpBtn = (id, name) => `<button type="button" class="lnk" data-gp="${+id}">${esc(name)}</button>`;
  const row = (k, v) => v === undefined || v === null || v === "" ? "" : `<dt>${esc(t(k))}</dt><dd>${v}</dd>`;
  const rank = r => r ? `${num(r.rank, 0)} / ${num(r.of, 0)}` : null;
  const topList = (list, withBlock) => list && list.length ? `<ol>${list.map(x => `<li>${gpBtn(x.id, x.name)}${withBlock ? ` <span class="sub">(${esc(x.block)})</span>` : ""} – ${num(x.pai2)}</li>`).join("")}</ol>` : "";
  const na = () => `<span class="sub">${esc(t("chat_na"))}</span>`;
  // Every fact a card can show. With a "focus" from the server only the asked-for facts are shown (missing ones say
  // "not on this website yet"); without one, every fact that has a value.
  const GP_F = {
    pai: c => `<div class="sc"><span class="big" style="color:${scoreCol(c.pai2)}">${c.pai2 == null ? "–" : num(c.pai2)}</span>${c.grade ? pill(gradeCls(c.grade), gradeLbl({ grade: c.grade })) : `<span class="sub">${esc(t("no_score"))}</span>`}<span class="sub">${esc(t("pai_overall"))} · ${esc(typeof paiL === "function" ? paiL() : "2023-24")}</span></div>`,
    rank: c => c.rank && c.rank.block ? `<dl>${row("rank_in_block", rank(c.rank.block))}${row("rank_in_district", rank(c.rank.district))}${row("rank_in_state", rank(c.rank.state))}</dl>` : null,
    head: c => { const i = c.info || {}; return i.head_name ? `<dl>${row("head", esc((i.head_title ? i.head_title + ": " : "") + i.head_name + (i.head_phone ? " · " + i.head_phone : "")))}</dl>` : null; },
    secretary: c => { const i = c.info || {}; return i.secretary_name ? `<dl>${row("secretary", esc(i.secretary_name + (i.secretary_phone ? " · " + i.secretary_phone : "")))}</dl>` : null; },
    office: c => { const i = c.info || {}; return i.office_address ? `<dl>${row("office", esc(i.office_address))}${row("office_hours", i.office_hours ? esc(i.office_hours) : null)}</dl>` : null; },
    email: c => c.info && c.info.email ? `<dl>${row("email", esc(c.info.email))}</dl>` : "",
    population: c => c.info && c.info.population ? `<dl>${row("population", num(c.info.population, 0))}</dl>` : null,
    households: c => c.info && c.info.households ? `<dl>${row("households", num(c.info.households, 0))}</dl>` : "",
    wards: c => c.info && c.info.wards ? `<dl>${row("wards", num(c.info.wards, 0))}</dl>` : null,
    officials: c => c.officials && c.officials.length ? `<dl>${row("officials_here", c.officials.map(o => esc(o.name + (o.designation ? " (" + o.designation + ")" : ""))).join(", "))}</dl>` : `<dl>${row("officials_here", esc(t("chat_no_officials")))}</dl>`,
    meetings: c => `<dl>${row("chat_meetings", num((c.meetings || {}).recorded || 0, 0))}</dl>`,
    upcoming: c => { const u = (c.meetings || {}).upcoming || []; return u.length ? `<dl>${row("upcoming", u.map(x => esc(x.title + " – " + x.when + (x.venue ? ", " + x.venue : ""))).join("<br>"))}</dl>` : `<dl>${row("upcoming", esc(t("no_upcoming")))}</dl>`; },
    last: c => { const l = (c.meetings || {}).last; return l ? `<dl>${row("chat_last", esc(l.title + " – " + l.when) + " · " + num(l.attendance_checkins, 0) + " " + esc(t("chat_checkins")))}</dl>` : ""; },
    grievances: c => c.grievances && c.grievances.total ? `<dl>${row("chat_grievances", num(c.grievances.resolved, 0) + " / " + num(c.grievances.total, 0))}</dl>` : null,
    works: c => c.works && c.works.total ? `<dl>${row("chat_works", num(c.works.total, 0))}</dl>` : null,
  };
  const AREA_F = {
    districts_count: c => c.districts_count ? `<dl>${row("chat_districts", num(c.districts_count, 0))}</dl>` : null,
    blocks_count: c => c.blocks_count ? `<dl>${row("chat_blocks", num(c.blocks_count, 0))}</dl>` : null,
    gps: c => `<dl>${row("chat_gps", num(c.village_panchayats, 0))}</dl>`,
    scored: c => `<dl>${row("villages_scored", num(c.scored_pai2, 0))}</dl>`,
    average: c => c.avg_pai2 == null ? null : `<dl>${row("average", num(c.avg_pai2) + " (" + (typeof paiL === "function" ? paiL() : "PAI 2.0") + ")")}</dl>`,
    meetings: c => { const g = c.gram_sabha_minutes; return `<dl>${g ? row("chat_minutes", num(g.with_minutes, 0) + " / " + num(g.gps, 0) + ` <span class="sub">(SabhaSaar, ${esc(g.as_on || "")})</span>`) : ""}${row("chat_meetings", num(c.meetings_recorded_here || 0, 0))}</dl>`; },
    officials: c => `<dl>${row("chat_officials_n", num(c.officials_registered_here || 0, 0))}</dl>`,
    top: c => c.top && c.top.length ? `<div class="sub" style="margin-top:6px">${esc(t("top_villages"))}</div>${topList(c.top, true)}` : null,
    bottom: c => c.bottom && c.bottom.length ? `<div class="sub" style="margin-top:6px">${esc(t("chat_bottom"))}</div>${topList(c.bottom, true)}` : null,
    list: c => c.village_panchayat_names ? `<div class="sub" style="margin-top:6px">${esc(t("chat_gps"))} (${c.village_panchayat_names.length})</div><div style="font-size:.85rem">${c.village_panchayat_names.map(esc).join(", ")}</div>`
      : (c.blocks || c.districts) ? `<ol>${(c.blocks || c.districts).map(x => `<li>${esc(x.name)} <span class="sub">(${num(x.village_panchayats, 0)} ${esc(t("chat_gps"))})</span></li>`).join("")}</ol>` : null,
  };
  function fields(c, table, all) {
    const f = c.focus && c.focus.length ? c.focus : all;
    const focused = c.focus && c.focus.length;
    return f.map(k => { const v = table[k] ? table[k](c) : ""; return v == null ? (focused ? `<dl><dt>${esc(t(k === "pai" ? "pai_overall" : k === "rank" ? "ranking" : k === "gps" ? "chat_gps" : k))}</dt><dd>${na()}</dd></dl>` : "") : v; }).join("");
  }
  function card(c) {
    if (c.type === "gp") {
      return `<div class="ccard"><h4>${esc(c.name)}</h4><div class="sub">${esc(t("block"))}: ${esc(c.block)} · ${esc(t("district"))}: ${esc(c.district)}</div>
        ${fields(c, GP_F, ["pai", "rank", "head", "secretary", "office", "population", "wards", "officials", "meetings", "upcoming", "grievances", "works"])}
        <button type="button" class="btn o go" data-gp="${+c.id}">${esc(t("see_pai"))}</button></div>`;
    }
    if (c.type === "block" || c.type === "district" || c.type === "state") {
      const sub = c.type === "block" ? `${esc(t("block"))} · ${esc(t("district"))}: ${esc(c.district)}` : c.type === "district" ? esc(t("district")) : "";
      return `<div class="ccard"><h4>${esc(c.name)}</h4>${sub ? `<div class="sub">${sub}</div>` : ""}
        ${fields(c, AREA_F, ["districts_count", "blocks_count", "gps", "scored", "average", "meetings", "top", "bottom"])}</div>`;
    }
    if (c.type === "official") {
      return `<div class="ccard"><h4>${esc(c.name)}</h4><dl>${c.items.map(x => `<dt>${esc(x.label)}</dt><dd>${esc(x.value)}</dd>`).join("")}</dl>
        <div class="sub" style="margin-top:6px;font-size:.72rem">${[...new Set(c.items.map(x => x.source + (x.as_on ? " (" + x.as_on + ")" : "")))].map(esc).join(" · ")}</div></div>`;
    }
    if (c.type === "scheme") {
      return `<div class="ccard"><h4>${esc(c.name)}</h4>${c.benefit ? `<div class="sben">✅ ${esc(c.benefit)}</div>` : ""}
        <div class="cchips"><button type="button" data-scheme="${+c.id}">${esc(t("sch_open"))}</button>${c.apply_url && c.status !== "automatic" ? `<a class="capply" href="${esc(c.apply_url)}" target="_blank" rel="noopener">${esc(t("sch_apply_short"))} ↗</a>` : ""}</div></div>`;
    }
    if (c.type === "choices") {
      return `<div class="ccard"><div class="sub">${esc(t("chat_pick"))}</div><ol>${c.items.map(x => `<li><button type="button" class="lnk" data-ask="${esc(x.name + " " + x.block + " block " + x.district)}">${esc(x.name)}</button> <span class="sub">(${esc(x.block)}, ${esc(x.district)})</span></li>`).join("")}</ol></div>`;
    }
    return "";
  }
  // What the read-aloud button reads: the answer, or the help text / place names a card reply shows.
  function sayText(m) {
    if (!m || m.err || m.role === "user") return "";
    if (m.answer) return m.answer.replace(/\*\*(.+?)\*\*/g, "$1").replace(/^#+\s*/gm, "");
    if (m.pages && m.pages.length && I18N.en["faq_" + m.pages[0].page] && !(m.cards || []).length) return t("faq_" + m.pages[0].page);
    const names = (m.cards || []).map(c => c.type === "choices" ? (c.items || []).map(x => x.name).join(", ") : c.name).filter(Boolean);
    return names.length ? (t("chat_found") + " " + names.join(", ")) : "";
  }
  function botHtml(m) {
    if (m.err) return esc(m.err);
    let h = "";
    if (m.answer) h += `<div style="white-space:pre-line">${esc(m.answer.replace(/\*\*(.+?)\*\*/g, "$1").replace(/^#+\s*/gm, ""))}</div>`;
    else if (m.cards && m.cards.some(c => c.type !== "choices" && !(c.focus && c.focus.length))) h += `<div>${esc(t("chat_found"))}</div>`;
    else if (m.cards && m.cards.length) h += "";  // a focused answer or "which one?" choices speak for themselves
    else if (m.pages && m.pages.length && I18N.en["faq_" + m.pages[0].page]) h += `<div style="white-space:pre-line">${esc(t("faq_" + m.pages[0].page))}</div>`;
    else if (m.pages && m.pages.length) h += `<div>${esc(t("chat_pages"))}</div>`;
    else h += `<div>${esc(t("chat_nothing"))}</div>`;
    if (!m.answer || m.cards.some(c => c.type === "choices")) h += (m.cards || []).map(card).join("");
    else h += (m.cards || []).filter(c => c.type === "gp").map(c => `<button type="button" class="btn o go" data-gp="${+c.id}">${esc(c.name)}: ${esc(t("see_pai"))}</button>`).join(" ")
      + ((m.cards || []).some(c => c.type === "scheme") ? `<div class="cchips">${m.cards.filter(c => c.type === "scheme").map(c => `<button type="button" data-scheme="${+c.id}">📋 ${esc(c.name.split(" (")[0])}</button>`).join("")}</div>` : "");
    const i = hist.indexOf(m), lname = (I18N[LANG] && I18N[LANG]._name) || "English", on = speakingIdx === i;
    if (m.tr && m.tr[LANG] && m.tr[LANG] !== sayText(m)) h += `<div class="ctr" lang="${esc(LANG)}"><span class="sub">${esc(lname)}</span><div style="white-space:pre-line">${esc(m.tr[LANG])}</div></div>`;
    if (sayText(m)) h += `<div class="cact"><button type="button" class="cspk${on ? " on" : ""}" data-say="${i}" aria-pressed="${on}" aria-label="${esc(t("chat_listen") + " – " + lname)}" title="${esc(t("chat_listen") + " – " + lname)}">${on ? IC_STOP : IC_SPK}<span>${esc(t("chat_listen"))} · ${esc(lname)}</span></button></div>`;
    if (m.pages && m.pages.length) h += `<div class="cchips">${m.pages.map(p => `<button type="button" data-page="${esc(p.page)}">${esc(t(p.label))}</button>`).join("")}</div>`;
    if (!m.answer && (m.cards || []).some(c => c.type !== "choices" && c.type !== "official")) h += `<div class="sub" style="margin-top:6px;font-size:.72rem">${esc(t("chat_src"))}</div>`;
    return h;
  }
  function draw() {
    const out = [`<div class="cmsg b">${esc(t("chat_hello"))}</div>`];
    if (!hist.length) out.push(`<div class="cchips">${["chat_ex1", "chat_ex2", "chat_ex3"].map(k => `<button type="button" data-ask="${esc(t(k))}">${esc(t(k))}</button>`).join("")}</div>`);
    for (const m of hist) out.push(m.role === "user" ? `<div class="cmsg u">${m.voice ? "🎤 " : ""}${esc(m.text)}</div>` : `<div class="cmsg b${m.answer ? "" : " wide"}">${botHtml(m)}</div>`);
    if (busyNow) out.push(`<div class="cmsg b"><span class="typing" aria-label="${esc(t("chat_typing"))}"><i></i><i></i><i></i></span></div>`);
    log.innerHTML = out.join("");
    log.scrollTop = log.scrollHeight;
  }
  async function ask(text, opt = {}) {
    text = String(text || "").trim().slice(0, 600);
    if (!text || busyNow) return;
    const history = hist.slice(-8).map(m => ({ role: m.role === "user" ? "user" : "bot", text: (m.role === "user" ? m.text : (m.answer || (m.cards || []).map(c => c.name).filter(Boolean).join(", ") || "-")).slice(0, 1500) }));
    hist.push({ role: "user", text, voice: !!opt.voice }); busyNow = true; sendBtn.disabled = true; draw();
    try {
      const ctx = (typeof VIEWGP !== "undefined" && VIEWGP && VIEWGP.id) || (typeof ME !== "undefined" && ME && ME.gp && ME.gp.id) || null;
      const d = await api("/api/chat", { method: "POST", body: { message: text, lang: LANG, history, context_gp: ctx }, timeout: 32000 });
      hist.push({ role: "bot", answer: d.answer, cards: d.cards || [], pages: d.pages || [] });
    } catch (e) {
      hist.push({ role: "bot", err: e.status === 429 || e.status === 408 ? e.message : t("chat_err") });
    }
    busyNow = false; sendBtn.disabled = false;
    hist = hist.slice(-30); SS.set("sp_chat", hist); draw();
    const last = hist[hist.length - 1]; if (opt.voice && last && last.answer) sayAloud(last.answer, LANG, hist.length - 1);
  }
  // ---------------------------------------------------------------- voice
  const BCP = { en: "en-IN", ta: "ta-IN", hi: "hi-IN", te: "te-IN", kn: "kn-IN", ml: "ml-IN", bn: "bn-IN", mr: "mr-IN", gu: "gu-IN", pa: "pa-IN", or: "or-IN", ur: "ur-IN" };
  const SCRIPTS = [[/[஀-௿]/, "ta"], [/[ఀ-౿]/, "te"], [/[ಀ-೿]/, "kn"], [/[ഀ-ൿ]/, "ml"], [/[ঀ-৿]/, "bn"],
    [/[઀-૿]/, "gu"], [/[਀-੿]/, "pa"], [/[଀-୿]/, "or"], [/[؀-ۿ]/, "ur"], [/[ऀ-ॿ]/, "hi"]];
  const langOf = (text, hint) => { for (const [re, c] of SCRIPTS) if (re.test(text)) return c === "hi" && (hint === "mr" || LANG === "mr") ? "mr" : c; return /[a-z]/i.test(text) ? "en" : (hint || LANG); };
  let audioEl = null, speakingIdx = -1;
  function stopSpeaking() { try { speechSynthesis.cancel(); } catch (e) {} if (audioEl) { audioEl.pause(); audioEl = null; } const was = speakingIdx; speakingIdx = -1; if (was >= 0 && !box.hidden) draw(); }
  function deviceVoice(code) {
    try { const vs = speechSynthesis.getVoices(); const want = BCP[code] || code;
      return vs.find(v => v.lang === want) || vs.find(v => v.lang.replace("_", "-").toLowerCase().startsWith(code + "-")) || vs.find(v => v.lang.toLowerCase() === code) || null; } catch (e) { return null; }
  }
  // Read a reply aloud in the language chosen on the site (any of the 12). A reply written in another language is first put
  // into the chosen language (shown under the reply). The device's own voice is used when it has one for the language (instant,
  // works offline); otherwise the server's voice. Long text is read sentence by sentence, because some browsers stop after ~15 s.
  function speakDevice(v, text, done) {
    const parts = text.match(/[^.!?।॥\n]+[.!?।॥]*\s*/g) || [text], chunks = [];
    for (const p of parts) { const last = chunks[chunks.length - 1]; if (last && (last + p).length < 180) chunks[chunks.length - 1] = last + p; else chunks.push(p); }
    chunks.forEach((c, n) => { const u = new SpeechSynthesisUtterance(c.trim()); u.voice = v; u.lang = v.lang; u.rate = 0.95;
      if (n === chunks.length - 1) { u.onend = done; u.onerror = done; } speechSynthesis.speak(u); });
  }
  async function sayAloud(text, hint, idx, opt = {}) {
    stopSpeaking(); if (!text) return; speakingIdx = idx; draw();
    const done = () => { if (speakingIdx === idx) { speakingIdx = -1; draw(); } };
    const m = hist[idx];
    let code = opt.lang || LANG;
    if (!opt.lang && langOf(text, hint) !== code) {  // reply is in another language: translate it into the chosen one
      m.tr = m.tr || {};
      if (!m.tr[code]) {
        if (!navigator.onLine) { code = langOf(text, hint); }
        else {
          try { m.tr[code] = (await api("/api/chat/translate", { method: "POST", body: { text: text.slice(0, 1500), to: code }, timeout: 15000 })).text; SS.set("sp_chat", hist); }
          catch (e) { code = langOf(text, hint); }
        }
      }
      if (m.tr[code]) text = m.tr[code];
      if (speakingIdx !== idx) return; draw();
    }
    const clean = text.replace(/https?:\/\/\S+/g, "").replace(/[*#_`>|]/g, " ").slice(0, 1500);
    const v = deviceVoice(code);
    if (v && "speechSynthesis" in window) { speakDevice(v, clean, done); return; }
    try {  // no voice on this device for the language: ask the server to read it
      const r = await fetch("/api/chat/speak", { method: "POST", credentials: "same-origin", headers: { "Content-Type": "application/json", "X-SP-Request": "1" }, body: JSON.stringify({ text: clean, lang: code }) });
      if (!r.ok) throw new Error(String(r.status));
      if (speakingIdx !== idx) return;
      const url = URL.createObjectURL(await r.blob()); audioEl = new Audio(url);
      audioEl.onended = audioEl.onerror = () => { URL.revokeObjectURL(url); done(); }; await audioEl.play();
    } catch (e) {
      const en = deviceVoice("en");
      if (en && code === "en") speakDevice(en, clean, done);
      else { done(); toast(navigator.onLine ? t("chat_no_voice") : t("err_offline"), true); }
    }
  }
  try { speechSynthesis.getVoices(); speechSynthesis.onvoiceschanged = () => {}; } catch (e) {}
  let rec = null, chunks = [], recTimer = null, recStart = 0, serverVoice = SS.get("sp_voice_srv", true), sr = null;
  const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
  function setRec(on) {
    recording = on; micBtn.classList.toggle("on", on); micBtn.innerHTML = on ? IC_STOP : IC_MIC; recBar.hidden = !on; labels();
    clearInterval(recTimer);
    if (on) { recStart = Date.now(); const tick = () => { const s2 = Math.floor((Date.now() - recStart) / 1000); recBar.querySelector(".rt").textContent = t("chat_listening") + " 0:" + String(s2).padStart(2, "0"); if (s2 >= 45) stopRec(); }; tick(); recTimer = setInterval(tick, 500); }
  }
  function stopRec() { if (rec && rec.state !== "inactive") rec.stop(); if (sr) { try { sr.stop(); } catch (e) {} } }
  function browserListen() {  // no AI key on the server: the browser's own speech recognition, in the site language
    if (!SR) { toast(t("chat_voice_off"), true); return; }
    sr = new SR(); sr.lang = BCP[LANG] || "en-IN"; sr.interimResults = false; sr.maxAlternatives = 1;
    sr.onresult = e => { const txt = e.results[0][0].transcript; if (txt) ask(txt, { voice: true }); };
    sr.onerror = e => { if (e.error !== "aborted" && e.error !== "no-speech") toast(t("chat_mic_err"), true); };
    sr.onend = () => { sr = null; setRec(false); };
    try { sr.start(); setRec(true); } catch (e) { sr = null; toast(t("chat_mic_err"), true); }
  }
  async function startRec() {
    stopSpeaking();
    if (!serverVoice) return browserListen();
    if (!navigator.mediaDevices || !window.MediaRecorder) return browserListen();
    let stream;
    try { stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true } }); }
    catch (e) { toast(t("chat_mic_denied"), true); return; }
    const type = ["audio/webm;codecs=opus", "audio/webm", "audio/mp4", "audio/ogg;codecs=opus"].find(x => MediaRecorder.isTypeSupported && MediaRecorder.isTypeSupported(x)) || "";
    try { rec = new MediaRecorder(stream, type ? { mimeType: type } : undefined); } catch (e) { stream.getTracks().forEach(x => x.stop()); return browserListen(); }
    chunks = [];
    rec.ondataavailable = e => { if (e.data && e.data.size) chunks.push(e.data); };
    rec.onstop = () => { stream.getTracks().forEach(x => x.stop()); setRec(false); const blob = new Blob(chunks, { type: (rec.mimeType || type || "audio/webm").split(";")[0] }); rec = null;
      if (Date.now() - recStart < 700 || blob.size < 1200) { toast(t("chat_too_short"), true); return; } sendVoice(blob); };
    rec.start(); setRec(true);
  }
  async function sendVoice(blob) {
    if (busyNow) return;
    const history = hist.slice(-8).map(m => ({ role: m.role === "user" ? "user" : "bot", text: (m.role === "user" ? m.text : (m.answer || "-")).slice(0, 1500) }));
    const mine = { role: "user", text: t("chat_heard"), voice: true }; hist.push(mine); busyNow = true; sendBtn.disabled = micBtn.disabled = true; draw();
    const fd = new FormData(); fd.append("audio", blob, "question." + (blob.type.includes("mp4") ? "mp4" : blob.type.includes("ogg") ? "ogg" : "webm"));
    fd.append("lang", LANG); fd.append("history", JSON.stringify(history));
    const ctx = (typeof VIEWGP !== "undefined" && VIEWGP && VIEWGP.id) || (typeof ME !== "undefined" && ME && ME.gp && ME.gp.id) || null; if (ctx) fd.append("context_gp", ctx);
    let d = null;
    try { d = await api("/api/chat/voice", { method: "POST", form: fd, timeout: 55000 }); mine.text = d.transcript;
      hist.push({ role: "bot", answer: d.answer, cards: d.cards || [], pages: d.pages || [], lang: d.lang }); }
    catch (e) {
      hist.pop();
      if (e.status === 503) { serverVoice = false; SS.set("sp_voice_srv", false); hist.push({ role: "bot", err: t("chat_voice_browser") }); }
      else hist.push({ role: "bot", err: e.message || t("chat_err") });
    }
    busyNow = false; sendBtn.disabled = micBtn.disabled = false; hist = hist.slice(-30); SS.set("sp_chat", hist); draw();
    if (d && d.answer) sayAloud(d.answer, d.lang, hist.length - 1, { lang: langOf(d.answer, d.lang) });  // spoken question: answer in the language spoken
  }
  micBtn.addEventListener("click", () => { if (recording) stopRec(); else startRec(); });

  function openBox(on) {
    box.hidden = !on; fab.setAttribute("aria-expanded", String(on)); fab.innerHTML = on ? IC_X : IC_CHAT;
    if (!on) { stopSpeaking(); if (recording) stopRec(); }
    if (on) { labels(); draw(); setTimeout(() => ta.focus(), 30); }
  }
  fab.addEventListener("click", () => openBox(box.hidden));
  // Wake the server (and its database connection) as soon as the visitor reaches for the chat, so the first answer is quicker.
  let warmed = 0; const warm = () => { if (Date.now() - warmed < 120000 || !navigator.onLine) return; warmed = Date.now(); fetch("/api/ping", { credentials: "same-origin" }).catch(() => {}); };
  fab.addEventListener("pointerenter", warm); fab.addEventListener("focus", warm); fab.addEventListener("touchstart", warm, { passive: true });
  box.querySelector(".cx").addEventListener("click", () => { openBox(false); fab.focus(); });
  box.querySelector(".cnew").addEventListener("click", () => { hist = []; SS.set("sp_chat", hist); draw(); ta.focus(); });
  box.addEventListener("keydown", e => { if (e.key === "Escape") { openBox(false); fab.focus(); } });
  form.addEventListener("submit", e => { e.preventDefault(); const v = ta.value; ta.value = ""; ta.style.height = ""; ask(v); });
  ta.addEventListener("keydown", e => { if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); form.requestSubmit(); } });
  ta.addEventListener("input", () => { ta.style.height = ""; ta.style.height = Math.min(ta.scrollHeight, 120) + "px"; });
  log.addEventListener("click", async e => {
    const b = e.target.closest("button"); if (!b) return;
    if (b.dataset.ask) return ask(b.dataset.ask);
    if (b.dataset.say) { const i = +b.dataset.say, m = hist[i]; if (speakingIdx === i) { stopSpeaking(); return; } if (m) sayAloud(sayText(m), m.lang, i); return; }
    if (b.dataset.scheme) { location.hash = "schemes?id=" + b.dataset.scheme; if (matchMedia("(max-width:640px)").matches) openBox(false); return; }
    if (b.dataset.page) { go(b.dataset.page); if (matchMedia("(max-width:640px)").matches) openBox(false); return; }
    if (b.dataset.gp) {
      try { const d = await api("/api/pai/gp/" + b.dataset.gp); VIEWGP = d.gp; store.set("sp_last_gp", d.gp); go("panchayat"); if (matchMedia("(max-width:640px)").matches) openBox(false); }
      catch (err) { toast(err.message, true); }
    }
  });
  labels();
})();
