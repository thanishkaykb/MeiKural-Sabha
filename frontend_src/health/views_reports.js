/* Health ReportMate — dashboard, reports, upload, trends, assistant, family, doctor visit summary. */

/* ============================== 1. health dashboard ============================== */
async function viewDashboard(page) {
  document.title = t("Health Dashboard") + " — Health ReportMate";
  const q = S.member ? `?member_id=${S.member}` : "";
  const [d, camps] = await Promise.all([api("/dashboard" + q), fetch("/api/camps", { credentials: "same-origin" }).then((r) => (r.ok ? r.json() : null)).catch(() => null)]);
  const who = S.member ? current() : null;
  const upcomingCamps = (camps?.camps || []).filter((c) => !c.cancelled && c.when !== "past").slice(0, 3);
  const remCount = (k) => d.reminders[k] || 0;
  page.innerHTML = `
    <section class="hero">
      <svg class="hero-art" viewBox="0 0 440 150" aria-hidden="true"><path class="ecg" pathLength="1" d="M4 92h104l22-58 34 104 26-62h60l20-30 18 30h152" fill="none" stroke="#d8bfa8" stroke-width="3.5" stroke-linecap="round" stroke-linejoin="round"/></svg>
      <p class="hero-hi">${t("Hello")}, ${esc(S.me.first_name)}</p>
      <h2>${t("Health ReportMate")}</h2>
      <p class="hero-sub">${t("Your Health, Your Understanding")}</p>
      <div class="row"><a class="btn light" href="#/add">${icon("add", 18)} ${t("Upload Medical Report")}</a><a class="btn glass" href="#/ask">${icon("ask", 18)} ${t("AI Health Assistant")}</a></div>
    </section>
    <div class="stats">
      <div class="stat"><b data-count="${d.report_count}">${d.report_count}</b><span>${t("All reports")}</span></div>
      ${LEVEL.map((l, i) => `<div class="stat ${l.cls}"><b data-count="${d.levels[i]}">${d.levels[i]}</b><span>${l.word}</span></div>`).join("")}
    </div>
    <h1 style="margin-top:22px">${who ? esc(who.is_self ? t("My health") : who.name) : t("Family health at a glance")}</h1>
    <div class="dash">
      <div class="card"><h3>${icon("bell", 18)} ${t("Needs attention")}</h3>
        ${d.attention.length ? d.attention.map((a) => `<a class="li" href="#/report/${a.report_id}" style="text-decoration:none;color:inherit">
          <span><b>${esc(a.title)}</b><br><small>${esc(a.who === "Me" ? t("Me") : a.who)} · ${fmtDate(a.date)}</small>
          ${a.items.length ? `<br><small>${a.items.map(esc).join(" · ")}</small>` : ""}</span><span class="tag ${LEVEL[a.level].cls}">${LEVEL[a.level].word}</span></a>`).join("")
          : `<p class="muted">${t("Nothing urgent in your recent reports.")}</p>`}</div>
      <div class="card"><h3>${icon("reports", 18)} ${t("Latest reports")}</h3>
        ${d.latest.length ? d.latest.map((r) => `<a class="li" href="#/report/${r.id}" style="text-decoration:none;color:inherit"><span>${esc(r.title)}<br><small>${esc(r.relation === "Self" ? t("Me") : r.member_name)} · ${fmtDate(r.report_date)}</small></span><span class="tag ${LEVEL[r.level].cls}">${LEVEL[r.level].word}</span></a>`).join("")
          : `<p class="muted">${t("No reports yet.")}</p><a class="btn" href="#/add">${t("Upload Medical Report")}</a>`}</div>
      <div class="card"><h3>${icon("appointments", 18)} ${t("Upcoming appointments")}</h3>
        ${d.appointments.length ? d.appointments.map((a) => `<div class="li"><span><b>${esc(a.doctor || a.specialty)}</b><br><small>${esc(fmtWhen(a.starts_at))}${a.hospital ? " · " + esc(a.hospital) : ""}</small></span><small>${esc(memberLabel(a.member_id))}</small></div>`).join("")
          : `<p class="muted">${t("No upcoming visits.")}</p>`}
        <a class="btn ghost" href="#/appointments">${t("Appointments")}</a></div>
      <div class="card"><h3>${icon("medicines", 18)} ${t("Reminders")}</h3>
        <div class="li"><a href="#/medicines">${t("Medicine Reminders")}</a><b>${remCount("medicine") + remCount("custom")}</b></div>
        <div class="li"><a href="#/tests">${t("Repeat Test Reminders")}</a><b>${remCount("test")}</b></div>
        <div class="li"><a href="#/appointments">${t("Appointment reminders")}</a><b>${remCount("appointment")}</b></div></div>
      <div class="card"><h3>${icon("camp", 18)} ${t("Panchayat health camps")}</h3>
        ${camps ? (upcomingCamps.length ? upcomingCamps.map((c) => `<div class="camp-li"><span><b>${esc(c.title)}</b><br><small>${esc(c.camp_type)} · ${fmtTs(c.starts_at)} · ${esc(c.venue)}</small></span>
            <a class="btn quiet" href="/#health">${c.mine?.length ? t("Registered") : t("Register")}</a></div>`).join("") : `<p class="muted">${t("No upcoming health camps in your panchayat.")}</p>`)
          : `<p class="muted">${t("Choose your village panchayat in Sabha Pramaan to see health camps.")}</p>`}
        <p class="muted" style="font-size:14px">${t("Camp registration never needs your medical reports. If you wish, you can share selected reports with the camp doctor from Health privacy settings.")}</p></div>
      <div class="card"><h3>${icon("privacy", 18)} ${t("Your privacy")}</h3>
        <p style="margin-top:0">${d.external_consent ? t("Online services are allowed (names and IDs removed first).") : t("Everything is explained on the server with built-in rules. No online AI is used.")}</p>
        <a class="btn ghost" href="#/privacy">${t("Health Privacy Settings")}</a></div>
    </div>
    <h2>${t("Everything in Health ReportMate")}</h2>
    <div class="qtiles">${NAV.filter(([k]) => k !== "dashboard").map(([k, label]) => `<a href="#/${k}">${icon(k, 22)}<span>${esc(t(label))}</span></a>`).join("")}</div>
    ${disclaimerHTML()}`;
}

/* ============================== 3. my medical reports ============================== */
async function viewReports(page) {
  const q = S.member ? `?member_id=${S.member}` : "";
  const reps = await api("/reports" + q);
  const who = S.member ? current() : null;
  document.title = t("My Medical Reports") + " — Health ReportMate";
  page.innerHTML = `
    <div class="row" style="justify-content:space-between;align-items:flex-start"><h1>${who ? esc(who.is_self ? t("My reports") : who.name) : t("Family reports")}</h1>
    <span class="row">${who && reps.length ? `<a class="btn ghost" href="#/summary">${t("Doctor visit summary")}</a>` : ""}<a class="btn" href="#/add">${icon("add", 18)} ${t("Add a report")}</a></span></div>
    <p class="sub">${t("Open a report to read it in simple words. Change the language at the top right anytime.")}</p>
    ${isIOS() && !S.standalone && !localStorage.getItem("rs_ios_hint") ? `<div class="ios-hint"><span>${icon("download", 18)} ${t("Install on iPhone: tap Share, then “Add to Home Screen”.")}</span><button aria-label="Dismiss" id="iosX">✕</button></div>` : ""}
    ${reps.length ? `<div class="list">${reps.map((r) => `
      <a class="item ${LEVEL[r.level].cls}" href="#/report/${r.id}">
        <span class="bar"></span>
        <span><span class="t">${esc(r.title)}</span><br><span class="m">${esc(r.relation === "Self" ? t("Me") : r.member_name)} · ${fmtDate(r.report_date)}</span></span>
        <span class="tag ${LEVEL[r.level].cls}">${LEVEL[r.level].word}</span>
      </a>`).join("")}</div>` : `
      <div class="empty">
        <h3>${t("No reports here yet")}</h3>
        <p>${t("Add a blood test, scan or X-ray report. You can paste the text, upload the PDF from the lab, or take a photo.")}</p>
        <div class="row" style="justify-content:center"><a class="btn" href="#/add">${t("Add a report")}</a></div>
      </div>`}`;
  $("#iosX")?.addEventListener("click", () => { localStorage.setItem("rs_ios_hint", "1"); $(".ios-hint").remove(); });
}

/* ============================== single report ============================== */
async function viewReport(page, id) {
  const r = await api(`/reports/${id}?lang=${S.lang}`);
  const res = r.result, tr = r.translated;
  const m = S.members.find((x) => x.id === r.member_id) || {};
  S.member = r.member_id; renderPeople();
  document.title = `${r.title} — Health ReportMate`;
  const labsByKey = Object.fromEntries(res.labs.map((l) => [l.key, l]));
  const lines = res.explanation.map((e, i) => ({ ...e, text: tr.explanation[i] })).sort((a, b) => b.level - a.level);
  const imp = res.impression.map((e, i) => ({ ...e, text: tr.impression[i] }));
  const engineNote = S.lang !== "en" && r.engine === "partial" ? "A few lines couldn't be translated this time and are shown in English. Open the report again to retry." : "";
  page.innerHTML = `
    <a href="#/reports">← ${t("All reports")}</a>
    <h1 style="margin-top:14px">${esc(r.title)}</h1>
    <p class="sub">${esc(whoName(m))} · ${fmtDate(r.report_date)}${res.modality ? " · " + esc(res.modality) : ""}</p>
    ${engineNote ? `<p class="urgent" style="border-color:var(--turmeric);background:var(--turmeric-soft)">${esc(t(engineNote))}</p>` : ""}
    <div class="verdict ${LEVEL[res.overall_level].cls}">
      <p lang="${S.lang}">${esc(tr.headline)}</p>
      <button class="btn" id="listenAll">${icon("speaker")} ${t("Listen")}</button>
    </div>
    ${tr.critical.length ? `<div class="urgent"><strong>${t("Please act on this")}</strong><ul>${tr.critical.map((c) => `<li lang="${S.lang}">${esc(c)}</li>`).join("")}</ul></div>` : ""}
    ${imp.length ? `<h2>${t("Doctor's conclusion")}</h2><div class="reading">${imp.map((e) => lineHTML(e)).join("")}</div>` : ""}
    <h2>${t(res.labs.length && !imp.length ? "Your results, line by line" : "Everything in the report")}</h2>
    <div class="reading">${lines.map((e) => lineHTML(e, labsByKey[e.lab], r.previous[e.lab])).join("")}</div>
    <h2>${t("What you can do")}</h2>
    <div class="advice">
      <div class="card"><h3>${t("Suggestions")}</h3><ul>${tr.tips.map((x) => `<li lang="${S.lang}">${esc(x)}</li>`).join("")}</ul></div>
      <div class="card"><h3>${t("Who to show this to")}</h3>
        ${res.suggestions.doctors.length ? `<div class="doctors">${res.suggestions.doctors.map((d) => `<a class="docbook" href="#/appointments/book/${encodeURIComponent(d.split("/")[0].trim())}">${esc(d)} <b>${t("Book")}</b></a>`).join("")}</div>` : `<p>${t("Your family doctor at the next routine visit.")}</p>`}
        ${res.suggestions.doctors.length ? `<p><a class="btn ghost" href="#/appointments/find/${encodeURIComponent(res.suggestions.doctors[0].split("/")[0].trim())}">${icon("map", 16)} ${t("Find a doctor near me")}</a></p>` : ""}
        <p class="muted" style="font-size:15px;margin-bottom:0">${t("These are general suggestions, not a diagnosis or prescription.")}</p>
      </div>
    </div>
    ${r.retest.length ? `<div class="card retest"><h3>${icon("bell", 18)} ${t("Remind me to repeat these tests")}</h3>
      <p class="muted" style="margin:0 0 10px;font-size:15px">${t("Values outside the normal range are usually re-checked after a few weeks or months. Your doctor decides the exact timing.")}</p>
      ${r.retest.map((x) => `<div class="rt"><span><strong>${esc(x.name)}</strong> ${t("around")} ${fmtDate(x.date)}</span>
        <button class="btn quiet" data-rt="${esc(x.name)}" data-date="${x.date}">${icon("bell", 16)} ${t("Remind me")}</button></div>`).join("")}</div>` : ""}
    ${disclaimerHTML()}
    <div class="row" style="margin-top:24px">
      <a class="btn" href="#/ask/${r.id}">${icon("ask")} ${t("Ask about this report")}</a>
      ${r.has_file ? `<button class="btn quiet" id="file">${icon("download", 18)} ${t("Download original file")}</button>` : ""}
      <a class="btn quiet" href="#/privacy/share/${r.member_id}/${r.id}">${icon("share", 18)} ${t("Share with a doctor")}</a>
      <button class="btn quiet" id="del">${t("Delete report")}</button>
    </div>
    <details class="orig" id="orig"><summary>${t("See the original report and what gets shared")}</summary><div id="origBody"><p class="muted">${t("Loading…")}</p></div></details>`;
  $("#listenAll").onclick = (e) => speak([tr.headline, ...tr.critical, ...imp.map((x) => x.text), ...lines.filter((l) => l.level > 0).map((l) => l.text), ...tr.tips.slice(0, 4)].join(". "), e.currentTarget);
  page.querySelectorAll(".say").forEach((b) => (b.onclick = () => speak(b.closest(".line").querySelector(".plain-text").textContent, b)));
  page.querySelectorAll("[data-rt]").forEach((b) => (b.onclick = async () => {
    busy(b, true, "Saving…");
    try {
      const st = await careSettings();
      const channel = st.channels.whatsapp && !S.me.offline_mode && st.phones.find((p) => p.member_id === r.member_id)?.phone ? "whatsapp" : "app";
      await api("/reminders", { method: "POST", json: { member_id: r.member_id, kind: "test", title: b.dataset.rt, date: b.dataset.date, time: "09:00", channel } });
      b.innerHTML = `✓ ${t("Reminder set for")} ${fmtDate(b.dataset.date)}`; b.disabled = true;
    } catch (e) { busy(b, false); toast(e.message); }
  }));
  $("#file")?.addEventListener("click", () => download(`/reports/${id}/file`, `report-${id}`).catch((e) => toast(e.message)));
  $("#del").onclick = async () => {
    if (!confirm("Delete this report permanently?")) return;
    try { await api(`/reports/${id}`, { method: "DELETE" }); toast(t("Report deleted.")); location.hash = "#/reports"; } catch (e) { toast(e.message); }
  };
  $("#orig").ontoggle = async (e) => {
    if (!e.target.open || e.target._loaded) return;
    e.target._loaded = true;
    const o = await api(`/reports/${id}/original`);
    const marked = esc(o.redacted).replace(/\[(NAME|ID|PHONE|EMAIL|AADHAAR|ADDRESS|PHONE_LINE|HONORIFIC)\]/g, "<mark>[$1]</mark>");
    $("#origBody").innerHTML = `
      <p class="redact-note">${t("Before any text is sent to an online service (only if you allow it), personal details are removed. This is exactly what an outside service could see:")} (${o.removed})</p>
      <pre class="doc">${marked}</pre>
      <p class="redact-note">${t("Original, stored encrypted:")}</p><pre class="doc">${esc(o.original)}</pre>`;
  };
}

function lineHTML(e, lab, prev) {
  const L = LEVEL[e.level];
  let extra = "";
  if (lab && (lab.low !== null || lab.high !== null)) {
    const lo = lab.low ?? 0, hi = lab.high ?? (lo * 2 || lab.value * 1.5);
    const min = Math.min(lo * 0.6, lab.value * 0.9), max = Math.max(hi * 1.3, lab.value * 1.1);
    const pct = (v) => Math.max(0, Math.min(100, ((v - min) / (max - min)) * 100));
    const dotColor = { l0: "var(--ok)", l1: "var(--turmeric)", l2: "#D2611C", l3: "var(--clay)" }[L.cls];
    extra = `<div class="range" aria-hidden="true"><div class="track">
        <div class="band" style="left:${pct(lo)}%;width:${pct(hi) - pct(lo)}%"></div>
        <div class="dot" style="left:${pct(lab.value)}%;background:${dotColor}"></div></div>
        <div class="lbl"><span>${t("Low")}</span><span>${t("Normal range")}</span><span>${t("High")}</span></div></div>`;
    if (prev) {
      const d = lab.value - prev.value;
      const better = (lab.status === "normal" && prev.status !== "normal") || (Math.abs(lab.value - (lo + hi) / 2) < Math.abs(prev.value - (lo + hi) / 2));
      const verdict = d === 0 ? "no change" : lab.status === "normal" && prev.status === "normal" ? "still normal" : better ? "moving the right way" : "moving away from normal";
      extra += `<div class="delta">${d > 0 ? "▲" : d < 0 ? "▼" : "●"} ${d === 0 ? "Same as" : (d > 0 ? "Up" : "Down") + " from"} ${prev.value.toLocaleString("en-IN")} on ${fmtDate(prev.date)}: ${verdict}</div>`;
    }
  }
  return `<div class="line ${L.cls}">
    <span class="bar"></span>
    <div class="src">${esc(e.source)}</div>
    <div><div class="plain"><span class="plain-text" lang="${S.lang}">${esc(e.text)}</span></div>${extra}</div>
    <button class="say" aria-label="Read this line aloud">${icon("speaker")}</button>
  </div>`;
}

/* ============================== 2. upload medical report ============================== */
function shrinkImage(file, maxSide = 2200, quality = 0.85) {
  /* Big phone photos are resized in the browser first: faster on mobile data and within hosting upload limits. */
  return new Promise((resolve) => {
    if (!file.type.startsWith("image/") || file.size < 1.5e6) return resolve(file);
    const img = new Image(), url = URL.createObjectURL(file);
    img.onload = () => {
      const k = Math.min(1, maxSide / Math.max(img.width, img.height));
      const c = document.createElement("canvas"); c.width = Math.round(img.width * k); c.height = Math.round(img.height * k);
      c.getContext("2d").drawImage(img, 0, 0, c.width, c.height);
      c.toBlob((b) => { URL.revokeObjectURL(url); resolve(b ? new File([b], (file.name || "photo").replace(/\.\w+$/, "") + ".jpg", { type: "image/jpeg" }) : file); }, "image/jpeg", quality);
    };
    img.onerror = () => { URL.revokeObjectURL(url); resolve(file); };
    img.src = url;
  });
}
function uploadWithProgress(form, onProgress) {
  return new Promise((resolve, reject) => {
    const x = new XMLHttpRequest();
    x.open("POST", API + "/reports"); x.setRequestHeader("X-SP-Request", "1");
    x.upload.onprogress = (e) => e.lengthComputable && onProgress(e.loaded / e.total);
    x.onerror = () => reject(new Error(t("Upload failed. Check the internet connection and try again.")));
    x.onload = () => {
      let d = {}; try { d = JSON.parse(x.responseText); } catch {}
      if (x.status === 401) { goLogin(); return reject(new Error("Please sign in.")); }
      if (x.status === 423) { renderLock(); return reject(new Error(t("Health ReportMate is locked."))); }
      if (x.status === 413) return reject(new Error(t("The file is too large. Take a photo instead, or upload a smaller PDF.")));
      x.status < 300 ? resolve(d) : reject(new Error(detailOf(d) || "Something went wrong."));
    };
    x.send(form);
  });
}

async function viewAdd(page) {
  document.title = t("Upload Medical Report") + " — Health ReportMate";
  const samples = await api("/samples");
  const who = current();
  const ext = S.me.external_consent && !S.me.offline_mode;
  const photoNote = !S.status.llm ? "Reading photos isn't set up on this portal yet. Upload the lab's PDF, or paste the text."
    : ext ? "Photos are read by an online AI service. A photo can show the patient's name, so it reaches that service as is. To avoid that, upload the lab's PDF or paste the text instead."
    : "Reading photos uses an online AI service. Allow online services in Health privacy settings to use photos, or upload the PDF / paste the text.";
  page.innerHTML = `
    <h1>${t("Upload Medical Report")}</h1>
    <p class="sub">${t("Upload the PDF from the lab, take a photo of the report, or copy the report text and paste it below. The report is analysed by built-in medical language rules and stored encrypted.")}</p>
    <form id="addForm" class="card">
      <div class="grid2">
        <label class="f"><span>${t("Whose report is this?")}</span>
          <select class="input" name="member_id">${S.members.map((m) => `<option value="${m.id}" ${m.id === who.id ? "selected" : ""}>${esc(m.is_self ? t("Me") + " (" + m.name + ")" : m.name + " — " + t(m.relation))}</option>`).join("")}</select></label>
        <label class="f"><span>${t("Report date")}</span><input class="input" type="date" name="report_date" max="${todayISO()}"><small class="muted">${t("Leave empty to read it from the report")}</small></label>
      </div>
      <label class="f"><span>${t("Report title (optional)")}</span><input class="input" name="title" maxlength="120" placeholder="${esc(t("e.g. Blood test, Chest X-ray"))}"></label>
      <label class="f"><span>${t("Upload PDF, photo or text file")}</span><input class="input" type="file" name="file" id="file" accept=".pdf,.txt,.png,.jpg,.jpeg,.webp,application/pdf,image/*"></label>
      <div class="row" style="margin:-6px 0 16px"><label class="btn quiet" style="cursor:pointer">${icon("camera")} ${t("Take a photo")}<input type="file" accept="image/*" capture="environment" id="cam" class="sr"></label><span class="muted" id="fname"></span></div>
      <p class="photo-note">${esc(t(photoNote))}</p>
      <label class="f"><span>${t("…or paste the report text")}</span><textarea name="text" maxlength="60000" placeholder="Haemoglobin 11.2 g/dL  13.0 - 17.0&#10;…"></textarea></label>
      <div class="progress" id="prog" hidden><i></i></div>
      <div class="row">
        <button class="btn" id="go">${t("Explain this report")}</button>
        <label class="row" style="gap:8px;font-weight:500">${t("Try a sample:")}
          <select class="input" id="sample" style="width:auto"><option value="">${t("Choose…")}</option>${samples.map((s, i) => `<option value="${i}">${esc(s.file.replace(".txt", "").replace(/_/g, " "))}</option>`).join("")}</select></label>
      </div>
      <p class="muted" style="font-size:14px">${t("Maximum file size")}: ${S.status.max_upload_mb} MB</p>
      <p class="err" id="addErr" role="alert"></p>
    </form>`;
  let picked = null;
  const setFile = (f) => { picked = f || null; $("#fname").textContent = f ? f.name : ""; };
  $("#cam").onchange = (e) => setFile(e.target.files[0]);
  $("#file").onchange = (e) => setFile(e.target.files[0]);
  $("#sample").onchange = (e) => { if (e.target.value !== "") $("textarea[name=text]").value = samples[+e.target.value].text; };
  $("#addForm").onsubmit = async (e) => {
    e.preventDefault();
    const btn = $("#go"), err = $("#addErr"); err.textContent = "";
    const fd = new FormData(e.target); fd.delete("file");
    if (picked) {
      const f = await shrinkImage(picked);
      if (f.size > S.status.max_upload_mb * 1048576) { err.textContent = t("The file is too large. Take a photo instead, or upload a smaller PDF."); return; }
      fd.append("file", f, f.name || "upload");
    } else if ((fd.get("text") || "").trim().length < 15) { err.textContent = t("Paste the report text, or upload the report as a PDF or photo."); return; }
    busy(btn, true, picked?.type.startsWith("image") ? "Reading the photo…" : "Reading your report…");
    const bar = $("#prog"); bar.hidden = false; bar.firstElementChild.style.width = "0%";
    try {
      const r = await uploadWithProgress(fd, (p) => (bar.firstElementChild.style.width = Math.round(p * 100) + "%"));
      await loadMembers();
      toast(t("Report saved and explained."));
      location.hash = `#/report/${r.id}`;
    } catch (ex) { err.textContent = ex.message; busy(btn, false); bar.hidden = true; }
  };
}

/* ============================== 4. health trends ============================== */
async function viewTrends(page, key) {
  const m = current();
  document.title = t("Health Trends") + " — Health ReportMate";
  const qs = (mid) => `/trends?member_id=${mid}${S.trend.from ? "&date_from=" + S.trend.from : ""}${S.trend.to ? "&date_to=" + S.trend.to : ""}`;
  const other = S.trend.compare && S.trend.compare !== m.id && S.members.find((x) => x.id === S.trend.compare);
  const [data, cmp] = await Promise.all([api(qs(m.id)), other ? api(qs(other.id)) : Promise.resolve(null)]);
  const keys = Object.keys(data).sort((a, b) => data[b].points.length - data[a].points.length);
  const filters = `<form class="filters" id="tf">
      <label class="f"><span>${t("From")}</span><input class="input" type="date" name="from" value="${S.trend.from}"></label>
      <label class="f"><span>${t("To")}</span><input class="input" type="date" name="to" value="${S.trend.to}"></label>
      <label class="f"><span>${t("Compare with")}</span><select class="input" name="cmp"><option value="">${t("No one")}</option>${S.members.filter((x) => x.id !== m.id).map((x) => `<option value="${x.id}" ${other && other.id === x.id ? "selected" : ""}>${esc(whoName(x))}</option>`).join("")}</select></label>
      <button class="btn quiet">${t("Apply")}</button>${S.trend.from || S.trend.to || other ? `<button type="button" class="btn quiet" id="tclear">${t("Clear")}</button>` : ""}</form>`;
  const head = `<h1>${esc(m.is_self ? t("How my results are changing") : `${m.name}: ${t("how the results are changing")}`)}</h1>`;
  const wire = () => {
    $("#tf").onsubmit = (e) => { e.preventDefault(); const f = new FormData(e.target); S.trend = { from: f.get("from") || "", to: f.get("to") || "", compare: f.get("cmp") ? +f.get("cmp") : null }; route(); };
    $("#tclear")?.addEventListener("click", () => { S.trend = { from: "", to: "", compare: null }; route(); });
  };
  if (!keys.length) {
    page.innerHTML = `${head}${filters}<div class="empty"><h3>${t("No test results to compare yet")}</h3><p>${t("Add blood test reports. With two or more, you'll see how each value is changing.")}</p><a class="btn" href="#/add">${t("Add a report")}</a></div>`;
    wire(); return;
  }
  const sel = key && data[key] ? key : keys[0];
  page.innerHTML = `${head}
    <p class="sub">${t("The green band is the normal range. Pick a test to see it in detail.")}</p>${filters}
    <div class="tiles">${keys.map((k) => {
      const p = data[k].points, last = p[p.length - 1];
      return `<button class="tile" aria-pressed="${k === sel}" data-k="${k}"><div class="n">${esc(data[k].name)}</div>
        <div class="v">${last.value.toLocaleString("en-IN")} <small>${esc(data[k].unit)}</small></div>${spark(p)}</button>`;
    }).join("")}</div>
    <div class="chart card" id="big"></div>`;
  wire();
  page.querySelectorAll(".tile").forEach((x) => (x.onclick = () => { location.hash = `#/trends/${x.dataset.k}`; }));
  drawBig($("#big"), data[sel], cmp && cmp[sel] ? { series: cmp[sel], name: whoName(other) } : null, whoName(m));
}

function spark(pts) {
  const W = 160, H = 36, vals = pts.map((p) => p.value);
  const lo = pts[pts.length - 1].low, hi = pts[pts.length - 1].high;
  const min = Math.min(...vals, lo ?? Infinity) * 0.95, max = Math.max(...vals, hi ?? -Infinity) * 1.05;
  const y = (v) => H - 3 - ((v - min) / (max - min || 1)) * (H - 6);
  const x = (i) => (pts.length === 1 ? W / 2 : 4 + (i * (W - 8)) / (pts.length - 1));
  const band = lo !== null && hi !== null ? `<rect x="0" width="${W}" y="${y(hi)}" height="${Math.max(1, y(lo) - y(hi))}" fill="#D5E3D6"/>` : "";
  const last = pts[pts.length - 1];
  const c = last.status === "normal" ? "#2F7D5B" : "#C98A0B";
  return `<svg viewBox="0 0 ${W} ${H}" preserveAspectRatio="none" aria-hidden="true">${band}
    <polyline class="draw" pathLength="1" points="${pts.map((p, i) => `${x(i)},${y(p.value)}`).join(" ")}" fill="none" stroke="#7a1f2b" stroke-width="1.6"/>
    <circle class="pt" cx="${x(pts.length - 1)}" cy="${y(last.value)}" r="3.5" fill="${c}"/></svg>`;
}

function drawBig(el, series, cmp, myName) {
  /* Time axis (real dates), so two people's results can be compared on the same chart. */
  const pts = series.points, W = 720, H = 300, P = { l: 56, r: 56, t: 24, b: 44 };
  const cpts = cmp ? cmp.series.points : [];
  const last = pts[pts.length - 1], lo = last.low, hi = last.high;
  const vals = pts.concat(cpts).map((p) => p.value);
  let min = Math.min(...vals, lo ?? Infinity), max = Math.max(...vals, hi ?? -Infinity);
  const pad = (max - min || max || 1) * 0.18; min = Math.max(0, min - pad); max += pad;
  const ts = (d) => new Date(d + "T00:00:00").getTime();
  const all = pts.concat(cpts).map((p) => ts(p.date)), t0 = Math.min(...all), t1 = Math.max(...all);
  const y = (v) => P.t + (1 - (v - min) / (max - min)) * (H - P.t - P.b);
  const x = (d) => (t1 === t0 ? (W + P.l - P.r) / 2 : P.l + ((ts(d) - t0) * (W - P.l - P.r)) / (t1 - t0));
  const ticks = Array.from({ length: 5 }, (_, i) => min + ((max - min) * i) / 4);
  const fmt = (v) => (v >= 1000 ? Math.round(v).toLocaleString("en-IN") : +v.toFixed(v < 10 ? 1 : 0));
  const colors = { normal: "#2F7D5B", low: "#C98A0B", high: "#C98A0B" };
  const dates = [...new Set(pts.concat(cpts).map((p) => p.date))].sort();
  const svg = `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(series.name)} over time">
    ${lo !== null && hi !== null ? `<rect x="${P.l}" width="${W - P.l - P.r}" y="${y(Math.min(hi, max))}" height="${Math.max(0, y(Math.max(lo, min)) - y(Math.min(hi, max)))}" fill="#D5E3D6"/>
      <text x="${W - P.r - 6}" y="${y(Math.min(hi, max)) + 16}" text-anchor="end" font-size="12" fill="#2F7D5B">${esc(t("normal range"))}</text>` : ""}
    ${ticks.map((v) => `<line x1="${P.l}" x2="${W - P.r}" y1="${y(v)}" y2="${y(v)}" stroke="#E6E2D3"/><text x="${P.l - 8}" y="${y(v) + 4}" text-anchor="end" font-size="12" fill="#6b5d61">${fmt(v)}</text>`).join("")}
    ${cpts.length ? `<polyline points="${cpts.map((p) => `${x(p.date)},${y(p.value)}`).join(" ")}" fill="none" stroke="#e8731a" stroke-width="2.2" stroke-dasharray="7 5"/>
      ${cpts.map((p) => `<circle cx="${x(p.date)}" cy="${y(p.value)}" r="5" fill="#fff" stroke="#e8731a" stroke-width="2.5"><title>${esc(cmp.name)} · ${fmtDate(p.date)}: ${p.value}</title></circle>`).join("")}` : ""}
    <polyline class="draw" pathLength="1" points="${pts.map((p) => `${x(p.date)},${y(p.value)}`).join(" ")}" fill="none" stroke="#7a1f2b" stroke-width="2.4" stroke-linejoin="round"/>
    ${pts.map((p) => `<circle class="pt" cx="${x(p.date)}" cy="${y(p.value)}" r="7" fill="${colors[p.status]}" stroke="#fff" stroke-width="2.5"><title>${fmtDate(p.date)}: ${p.value}</title></circle>
      <text x="${x(p.date)}" y="${y(p.value) - 14}" text-anchor="middle" font-size="13" font-weight="700" fill="#7a1f2b">${fmt(p.value)}</text>`).join("")}
    ${dates.slice(0, 8).map((d) => `<text x="${x(d)}" y="${H - 16}" text-anchor="middle" font-size="12" fill="#4b3a3e">${fmtDate(d)}</text>`).join("")}
  </svg>`;
  let note = `Only one ${series.name} result so far. Add another report to see the change.`;
  if (pts.length > 1) {
    const first = pts[0], d = last.value - first.value;
    const pctChange = first.value ? Math.abs((d / first.value) * 100).toFixed(0) : 0;
    const state = last.status === "normal" ? "is now in the normal range" : `is still ${last.status}`;
    note = `${series.name} went ${d > 0 ? "up" : d < 0 ? "down" : "nowhere"} by ${pctChange}% between ${fmtDate(first.date)} and ${fmtDate(last.date)}, and ${state}.`;
  }
  el.innerHTML = `<h3>${esc(series.name)} <span class="muted" style="font-weight:400">(${esc(series.unit)})</span></h3>${svg}
    <div class="legend"><span><i></i>${esc(myName)}</span>${cmp ? `<span><i class="cmp"></i>${esc(cmp.name)}</span>` : ""}</div>
    <div class="row"><p class="note" id="tnote">${esc(note)}</p><button class="btn quiet" id="tsay">${icon("speaker")} ${t("Listen")}</button></div>`;
  if (S.lang !== "en") {
    api("/translate", { method: "POST", json: { texts: [note], lang: S.lang } })
      .then((r) => { const n = $("#tnote"); if (n && r.texts[0] !== note) { n.textContent = r.texts[0]; n.lang = S.lang; } }).catch(() => {});
  }
  $("#tsay").onclick = (e) => speak($("#tnote").textContent, e.currentTarget);
}

/* ============================== 5. AI health assistant (report-aware, rule-based unless consented) ============================== */
async function viewAsk(page, reportId) {
  const m = current();
  document.title = t("AI Health Assistant") + " — Health ReportMate";
  const reps = await api(`/reports?member_id=${m.id}`);
  const key = `${m.id}:${reportId || ""}`;
  const log = (S.chatLog[key] = S.chatLog[key] || []);
  const suggestions = ["Explain my latest blood test.", "Is my HbA1c improving?", "Is this report serious?", "Compare my previous and current reports.",
    "What questions should I ask my doctor?", "What should I eat?", "Which doctor should I see?", "What does fatty liver mean?"];
  page.innerHTML = `
    <h1>${t("AI Health Assistant")}: ${esc(whoName(m))}</h1>
    <p class="sub">${t("Type or tap the mic and speak in your language.")} ${S.me.external_consent && !S.me.offline_mode && S.status.llm ? t("Answers may use an online AI model (names removed first).") : t("Answers are built from your own reports by built-in rules.")}</p>
    ${disclaimerHTML()}
    <div class="row" style="margin-bottom:12px">
      <label class="row" style="gap:8px;font-weight:600">${t("Report")}:
        <select class="input" id="rsel" style="width:auto">${reps.length ? `<option value="">${t("Latest report")}</option>` + reps.map((r) => `<option value="${r.id}" ${String(r.id) === String(reportId) ? "selected" : ""}>${esc(r.title)} · ${fmtDate(r.report_date)}</option>`).join("") : `<option value=''>${t("No reports yet")}</option>`}</select></label>
      <label class="check" style="margin:0"><input type="checkbox" id="auto" ${S.autoSpeak ? "checked" : ""}> <span>${t("Read answers aloud")}</span></label>
    </div>
    <div class="chips">${suggestions.map((s) => `<button data-q="${esc(s)}">${esc(t(s))}</button>`).join("")}</div>
    <div class="chat">
      <div class="msgs" id="msgs" aria-live="polite"></div>
      <form class="composer" id="cform">
        <button type="button" class="mic" id="mic" aria-label="Speak your question">${icon("mic")}</button>
        <input id="q" autocomplete="off" maxlength="1000" placeholder="${esc(t("Ask anything about this report…"))}" aria-label="Your question">
        <button class="btn" aria-label="Send">${icon("send")}</button>
      </form>
    </div>`;
  const msgs = $("#msgs");
  const draw = () => {
    msgs.innerHTML = (log.length ? log : [{ role: "bot", text: t("Hello! I've read this report. Ask me what any word or value means, what to eat, or which doctor to see.") }])
      .map((x, i) => `<div class="msg ${x.role}" lang="${x.role === "bot" ? S.lang : ""}">${esc(x.text)}${x.role === "bot" ? `<div class="meta"><button data-i="${i}">${icon("speaker", 14)} ${t("Listen")}</button>${x.engine ? `<span>${x.engine === "llm" ? t("AI answer") : t("From your report")}</span>` : ""}</div>` : ""}</div>`).join("");
    msgs.scrollTop = msgs.scrollHeight;
    msgs.querySelectorAll(".meta button").forEach((b) => (b.onclick = () => speak((log[+b.dataset.i] || { text: b.closest(".msg").firstChild.textContent }).text, b)));
  };
  draw();
  $("#auto").onchange = (e) => (S.autoSpeak = e.target.checked);
  const send = async (text, shown) => {
    text = text.trim(); if (!text) return;
    log.push({ role: "user", text: shown || text }); draw();
    $("#q").value = "";
    msgs.insertAdjacentHTML("beforeend", '<div class="msg bot" id="typing"><span class="dots"><i></i><i></i><i></i></span></div>'); msgs.scrollTop = msgs.scrollHeight;
    try {
      const r = await api("/chat", { method: "POST", json: { member_id: m.id, report_id: +$("#rsel").value || null, message: text, lang: S.lang, history: log.slice(-7, -1) } });
      log.push({ role: "bot", text: r.answer, engine: r.engine }); draw();
      if (S.autoSpeak) speak(r.answer, msgs.querySelector(".msg.bot:last-child .meta button"));
    } catch (e) { $("#typing")?.remove(); toast(e.message); }
  };
  $("#cform").onsubmit = (e) => { e.preventDefault(); send($("#q").value); };
  page.querySelectorAll(".chips button").forEach((b) => (b.onclick = () => send(b.dataset.q, b.textContent)));
  let rec = null;
  $("#mic").onclick = (e) => {
    if (rec) { rec.stop(); rec = null; return; }
    stopSpeaking();
    rec = listen((x) => ($("#q").value = x), (final) => { rec = null; if (final) send(final); }, e.currentTarget);
  };
}

/* ============================== 6. family health profiles ============================== */
const RELATIONS = ["Mother", "Father", "Wife", "Husband", "Son", "Daughter", "Grandmother", "Grandfather", "Sister", "Brother", "Other"];
async function viewFamily(page) {
  await loadMembers();
  document.title = t("Family Health Profiles") + " — Health ReportMate";
  const gname = (g) => ({ M: t("Male"), F: t("Female"), O: t("Other") }[g] || "");
  page.innerHTML = `
    <h1>${t("Family Health Profiles")}</h1>
    <p class="sub">${t("Keep reports for parents, children and your partner in one place. Age and gender help pick the right normal ranges.")}</p>
    <div class="fam">${S.members.map((m) => `
      <div class="card">
        <div class="av">${esc(initials(m.name))}</div>
        <h3>${esc(m.name)}</h3>
        <div class="muted">${esc(t(m.relation))}${m.age != null ? " · " + m.age + " " + t("yrs") : ""}${m.gender ? " · " + gname(m.gender) : ""}</div>
        <div>${m.report_count} ${t(m.report_count === 1 ? "report" : "reports")}</div>
        <div class="row" style="margin-top:10px">
          <button class="btn quiet" data-view="${m.id}">${t("View reports")}</button>
          <button class="btn quiet" data-trend="${m.id}">${t("Health Trends")}</button>
          <button class="btn quiet" data-sum="${m.id}">${t("Doctor visit summary")}</button>
          <button class="btn quiet" data-care="${m.id}">${t("Appointments")}</button>
          <button class="btn quiet" data-edit="${m.id}">${t("Edit")}</button>
          ${!m.is_self ? `<button class="btn quiet" data-del="${m.id}">${t("Remove")}</button>` : ""}
        </div>
      </div>`).join("")}</div>
    <h2 id="famH">${t("Add a family member")}</h2>
    <form id="famForm" class="card" style="max-width:640px">
      <input type="hidden" name="id">
      <div class="grid2">
        <label class="f"><span>${t("Name")}</span><input class="input" name="name" maxlength="80" required></label>
        <label class="f"><span>${t("Relationship")}</span><select class="input" name="relation">${RELATIONS.map((r) => `<option value="${r}">${t(r)}</option>`).join("")}</select></label>
        <label class="f"><span>${t("Age")}</span><input class="input" name="age" type="number" min="0" max="120"></label>
        <label class="f"><span>${t("Gender (optional)")}</span><select class="input" name="gender"><option value="">${t("Not set")}</option><option value="F">${t("Female")}</option><option value="M">${t("Male")}</option><option value="O">${t("Other")}</option></select></label>
      </div>
      <button class="btn" id="famGo">${t("Add member")}</button> <button type="button" class="btn quiet" id="famCancel" hidden>${t("Cancel")}</button> <span class="err" id="famErr"></span>
    </form>`;
  const go = (id, hash) => { S.member = +id; location.hash = hash; };
  page.querySelectorAll("[data-view]").forEach((b) => (b.onclick = () => go(b.dataset.view, "#/reports")));
  page.querySelectorAll("[data-trend]").forEach((b) => (b.onclick = () => go(b.dataset.trend, "#/trends")));
  page.querySelectorAll("[data-sum]").forEach((b) => (b.onclick = () => go(b.dataset.sum, "#/summary")));
  page.querySelectorAll("[data-care]").forEach((b) => (b.onclick = () => go(b.dataset.care, "#/appointments")));
  const f = $("#famForm");
  page.querySelectorAll("[data-edit]").forEach((b) => (b.onclick = () => {
    const m = S.members.find((x) => x.id === +b.dataset.edit);
    f.id.value = m.id; f.name.value = m.name; f.age.value = m.age ?? ""; f.gender.value = m.gender || "";
    f.relation.value = RELATIONS.includes(m.relation) ? m.relation : "Other"; f.relation.disabled = m.is_self;
    $("#famH").textContent = t("Edit profile"); $("#famGo").textContent = t("Save changes"); $("#famCancel").hidden = false;
    f.scrollIntoView({ behavior: "smooth" });
  }));
  $("#famCancel").onclick = () => route();
  page.querySelectorAll("[data-del]").forEach((b) => (b.onclick = async () => {
    if (!confirm("Remove this member and all their reports?")) return;
    try { await api(`/members/${b.dataset.del}`, { method: "DELETE" }); if (S.member === +b.dataset.del) S.member = null; toast(t("Member removed.")); await loadMembers(); route(); }
    catch (e) { toast(e.message); }
  }));
  f.onsubmit = async (e) => {
    e.preventDefault();
    const body = { name: f.name.value.trim(), relation: f.relation.value, age: f.age.value === "" ? null : +f.age.value, gender: f.gender.value || null };
    try {
      if (f.id.value) await api(`/members/${f.id.value}`, { method: "PUT", json: body });
      else await api("/members", { method: "POST", json: body });
      toast(t(f.id.value ? "Saved." : "Member added.")); await loadMembers(); renderPeople(); route();
    } catch (err) { $("#famErr").textContent = err.message; }
  };
}

/* ============================== 7. doctor visit summary ============================== */
async function viewSummary(page) {
  const m = current();
  const d = await api(`/summary?member_id=${m.id}`);
  document.title = `${t("Doctor visit summary")} — ${m.name}`;
  const statusWord = { low: "Low", high: "High", normal: "Normal" };
  const n = (v) => v.toLocaleString("en-IN");
  const rng = (l) => l.low !== null && l.high !== null ? (l.low === 0 ? `< ${n(l.high)}` : `${n(l.low)} – ${n(l.high)}`) : l.high !== null ? `< ${n(l.high)}` : l.low !== null ? `> ${n(l.low)}` : "";
  const questions = d.labs.filter((l) => l.status !== "normal").slice(0, 5)
    .map((l) => `My ${l.name} is ${l.value.toLocaleString("en-IN")} ${l.unit}. What should I do about it, and when should I test again?`);
  d.scans.filter((x) => x.level > 0).slice(0, 2).forEach((x) => questions.push(`What does my ${x.title.toLowerCase()} result mean, and do I need any follow-up?`));
  questions.push("Do I need to change any of my current medicines?");
  const g = { M: "Male", F: "Female", O: "Other" }[d.member.gender];
  page.innerHTML = `
    <div class="row noprint" style="justify-content:space-between">
      <a href="#/reports">← ${t("All reports")}</a>
      <span class="row"><a class="btn ghost" href="#/appointments/book">${icon("care", 18)} ${t("Book an appointment")}</a>
      <a class="btn ghost" href="#/privacy/share/${m.id}">${icon("share", 18)} ${t("Share with a doctor")}</a>
      <button class="btn" id="print">${icon("print")} ${t("Print or save as PDF")}</button></span>
    </div>
    ${d.report_count ? "" : `<div class="empty noprint"><h3>${t("No reports yet")}</h3><p>${t("Add reports first; the summary is built from them.")}</p><a class="btn" href="#/add">${t("Add a report")}</a></div>`}
    <article class="summary">
      <header>
        <h1>${t("Doctor visit summary")}</h1>
        <p class="sub" style="margin-bottom:6px"><strong>${esc(m.name)}</strong>${d.member.age != null ? `, ${d.member.age} ${t("yrs")}` : ""}${g ? `, ${t(g)}` : ""}
          · ${d.report_count} ${t(d.report_count === 1 ? "report" : "reports")} · ${t("prepared")} ${fmtDate(d.generated)}</p>
        <p class="muted" style="margin:0;font-size:14px">${t("Compiled by Health ReportMate (Sabha Pramaan) from the patient's own lab and imaging reports. Values are as printed by the lab; please verify against the originals.")}</p>
      </header>
      ${d.critical.length ? `<div class="urgent"><strong>${t("Needs prompt attention")}</strong><ul>${d.critical.map((c) => `<li>${esc(c)}</li>`).join("")}</ul></div>` : ""}
      ${d.labs.length ? `<h2>${t("Lab results, most concerning first")}</h2>
      <div style="overflow-x:auto"><table class="sumtable">
        <thead><tr><th>${t("Test")}</th><th>${t("Latest")}</th><th>${t("Previous")}</th><th>${t("Ref. range")}</th><th>${t("Status")}</th></tr></thead>
        <tbody>${d.labs.map((l) => `<tr class="${LEVEL[l.level].cls}">
          <td>${esc(l.name)}</td>
          <td><strong>${l.value.toLocaleString("en-IN")}</strong> ${esc(l.unit)}<br><span class="muted">${fmtDate(l.date)}</span></td>
          <td>${l.previous ? `${l.previous.value.toLocaleString("en-IN")} <span class="muted">(${fmtDate(l.previous.date)})</span> ${l.value > l.previous.value ? "▲" : l.value < l.previous.value ? "▼" : "="}` : "—"}</td>
          <td>${esc(rng(l))}</td>
          <td><span class="tag ${LEVEL[l.level].cls}">${t(statusWord[l.status])}</span></td></tr>`).join("")}</tbody>
      </table></div>` : ""}
      ${d.scans.length ? `<h2>${t("Imaging")}</h2>${d.scans.map((x) => `
        <div class="scan ${LEVEL[x.level].cls}"><span class="bar"></span><div>
          <strong>${esc(x.title)}</strong> <span class="muted">${fmtDate(x.date)}${x.modality ? " · " + esc(x.modality) : ""}</span>
          <ul>${x.impression.map((i) => `<li>${esc(i)}</li>`).join("") || `<li>${t("No abnormality reported")}</li>`}</ul></div></div>`).join("")}` : ""}
      <h2>${t("Questions to ask")}</h2>
      <ol class="questions">${questions.map((q) => `<li><span data-notr>${esc(q)}</span><span class="qtr" lang="${S.lang}"></span></li>`).join("")}</ol>
      ${d.doctors.length ? `<p><strong>${t("Suggested specialists:")}</strong> ${d.doctors.map(esc).join(", ")}</p>` : ""}
      ${disclaimerHTML()}
    </article>`;
  $("#print").onclick = () => window.print();
  if (S.lang !== "en") {
    api("/translate", { method: "POST", json: { texts: questions, lang: S.lang } }).then((r) => {
      if (r.engine === "failed") return;
      page.querySelectorAll(".qtr").forEach((el, i) => { if (r.texts[i] !== questions[i]) el.textContent = r.texts[i]; });
    }).catch(() => {});
  }
}
