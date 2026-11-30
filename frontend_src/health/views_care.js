/* Health ReportMate — appointments, medicine reminders and repeat-test reminders (adapted from ReportMate "Care").
   WhatsApp/SMS go through the portal's Twilio account, configured by the administrator in environment variables. */
let _careCache = null;
async function careSettings(fresh) {
  if (!_careCache || fresh) _careCache = await api("/care/settings");
  return _careCache;
}
const cap = (x) => (x ? x.charAt(0).toUpperCase() + x.slice(1) : "");
const KIND = { appointment: "Appointment", medicine: "Medicine", test: "Repeat test", custom: "Reminder" };
const CH = { app: "On screen", whatsapp: "WhatsApp", sms: "SMS" };
const REPEAT = { none: "Once", daily: "Every day", weekly: "Every week", monthly: "Every month" };
const dt = (iso) => new Date(iso.length === 16 ? iso + ":00" : iso);
const fmtWhen = (iso) => { const d = dt(iso); return `${txDay(d.getDay())}, ${d.getDate()} ${txMonth(d.getMonth())}, ${fmtClock(d)}`; };
const todayISO = (plusDays = 0) => { const d = new Date(); d.setDate(d.getDate() + plusDays); return d.toLocaleDateString("en-CA"); };
const memberLabel = (id) => { const m = S.members.find((x) => x.id === id); return m ? whoName(m) : ""; };
const cleanPreview = (s) => cap(String(s || "").replace(/^(Health )?ReportMate[^:：]*[:：]\s*/, "").replace(/^Sabha Pramaan[^:：]*[:：]\s*/, ""));
const memberOptions = (sel) => S.members.map((m) => `<option value="${m.id}" ${m.id === sel ? "selected" : ""}>${esc(whoName(m))}</option>`).join("");
const warnBox = (html) => `<p class="urgent" style="border-color:var(--turmeric);background:var(--turmeric-soft)">${html}</p>`;

function closeForm(base) {
  $("#formSlot").innerHTML = "";
  if (location.hash.split("/").length > 2) history.replaceState(null, "", base);
}

/* ------------------------------------------------------------ appointments */
async function viewAppointments(page, sub, specialty) {
  document.title = t("Appointments") + " — Health ReportMate";
  const q = S.member ? `?member_id=${S.member}` : "";
  const [st, appts, rems] = await Promise.all([careSettings(true), api("/appointments" + q), api("/reminders" + (q ? q + "&" : "?") + "kind=appointment")]);
  const upcoming = appts.filter((a) => a.status === "upcoming" && dt(a.starts_at) > new Date(Date.now() - 3 * 3600e3));
  const past = appts.filter((a) => !upcoming.includes(a)).slice(-8).reverse();
  const pending = rems.filter((r) => r.status === "pending");
  const forWho = current();
  page.innerHTML = `
    <div class="row" style="justify-content:space-between;align-items:flex-start">
      <div><h1>${t("Appointments")}</h1>
      <p class="sub">${t("Keep track of doctor visits. Reminders come 1 day and 2 hours before.")}</p></div>
      <div class="row"><a class="btn" href="#/appointments/find">${icon("map", 18)} ${t("Find a doctor near me")}</a>
      <a class="btn ghost" href="#/appointments/book">${icon("care", 18)} ${t("Book an appointment")}</a></div>
    </div>
    <div id="formSlot"></div>
    <h2>${t("Upcoming appointments")}</h2>
    ${upcoming.length ? `<div class="appts">${upcoming.map(apptCard).join("")}</div>`
      : `<div class="empty slim"><p>${t("No upcoming visits. Book one here, or tap Book next to a specialist on any report.")}</p></div>`}
    <h2>${t("Appointment reminders")}</h2>
    ${pending.length ? `<div class="rems">${pending.map(remRow).join("")}</div>` : `<p class="muted">${t("No appointment reminders waiting.")}</p>`}
    ${past.length ? `<details class="orig"><summary>${t("Past and cancelled visits")} (${past.length})</summary><div class="appts">${past.map(apptCard).join("")}</div></details>` : ""}
    ${disclaimerHTML()}`;

  page.querySelectorAll("[data-act]").forEach((b) => (b.onclick = async () => {
    const id = +b.dataset.id, act = b.dataset.act, a = appts.find((x) => x.id === id);
    try {
      if (act === "ics") {
        await download(`/appointments/${id}/ics`, `appointment-${a.starts_at.slice(0, 10)}.ics`);
        toast(t("Open the downloaded file to add it to your calendar with alarms."));
      } else if (act === "share") {
        const who = memberLabel(a.member_id);
        const txt = `Doctor appointment${who && who !== t("Me") ? " for " + who : ""}: ${a.doctor || a.specialty}${a.specialty && a.doctor ? " (" + a.specialty + ")" : ""}, ${fmtWhen(a.starts_at)}${a.hospital ? ", " + a.hospital : ""}.`;
        window.open(`https://wa.me/?text=${encodeURIComponent(txt)}`, "_blank", "noopener");
      } else if (act === "summary") {
        S.member = a.member_id; location.hash = "#/summary";
      } else if (act === "done" || act === "cancelled") {
        if (act === "cancelled" && !confirm(t("Cancel this appointment and its reminders?"))) return;
        busy(b, true);
        await api(`/appointments/${id}`, { method: "PATCH", json: { status: act } });
        toast(act === "done" ? t("Marked as done.") : t("Appointment cancelled.")); route();
      } else if (act === "delete") {
        if (!confirm(t("Delete this appointment?"))) return;
        await api(`/appointments/${id}`, { method: "DELETE" }); toast(t("Deleted.")); route();
      }
    } catch (e) { busy(b, false); toast(e.message); }
  }));
  wireReminderRows(page);
  if (sub === "book") bookForm(st, forWho, specialty || "");
  if (sub === "find") findForm(st, specialty || "");
}

function apptCard(a) {
  const d = dt(a.starts_at);
  const mapsQ = encodeURIComponent([a.hospital, a.address].filter(Boolean).join(", ") || (a.specialty || "doctor") + " near me");
  return `<article class="appt ${a.status}">
    <div class="date"><b>${d.getDate()}</b><span>${txMonth(d.getMonth())}</span><small>${fmtClock(d)}</small></div>
    <div class="info">
      <h3 data-notr>${esc(a.doctor || a.specialty)}</h3>
      <div class="muted" data-notr>${[a.doctor && a.specialty, a.hospital].filter(Boolean).map(esc).join(" · ")}</div>
      <div class="for">${esc(memberLabel(a.member_id))}${a.status !== "upcoming" ? ` · <span class="tag ${a.status === "done" ? "l0" : "l1"}">${t(a.status === "done" ? "Done" : "Cancelled")}</span>` : ""}</div>
      ${a.notes ? `<p class="note" data-notr>${esc(a.notes)}</p>` : ""}
      ${a.status === "upcoming" ? `<div class="acts">
        <button class="btn quiet" data-act="ics" data-id="${a.id}">${icon("care", 16)} ${t("Add to calendar")}</button>
        <a class="btn quiet" target="_blank" rel="noopener" href="https://www.google.com/maps/search/?api=1&query=${mapsQ}">${icon("map", 16)} ${t("Directions")}</a>
        ${a.doctor_phone ? `<a class="btn quiet" href="tel:${esc(a.doctor_phone.replace(/[^\d+]/g, ""))}">${icon("call", 16)} ${t("Call")}</a>` : ""}
        <button class="btn quiet" data-act="share" data-id="${a.id}">${icon("whatsapp", 16)} ${t("Share on WhatsApp")}</button>
        <button class="btn quiet" data-act="summary" data-id="${a.id}">${icon("summary", 16)} ${t("Doctor Visit Summary")}</button>
        <button class="btn quiet" data-act="done" data-id="${a.id}">${t("Mark done")}</button>
        <button class="btn quiet" data-act="cancelled" data-id="${a.id}">${t("Cancel")}</button>
      </div>` : `<div class="acts"><button class="btn quiet" data-act="delete" data-id="${a.id}">${t("Delete")}</button></div>`}
    </div></article>`;
}

function remRow(r) {
  const st = { pending: "", sent: `<span class="tag l0">${t("Sent")}</span>`, failed: `<span class="tag l3">${t("Failed")}</span>`,
               missed: `<span class="tag l1">${t("Missed")}</span>`, cancelled: `<span class="tag l1">${t("Cancelled")}</span>` }[r.status] || "";
  const chIcon = r.channel === "whatsapp" ? icon("whatsapp", 14) : r.channel === "sms" ? "✉" : icon("bell", 14);
  return `<div class="rem">
    <span class="kind k-${r.kind}">${esc(t(KIND[r.kind]))}</span>
    <div class="body">
      <div data-notr>${esc(cleanPreview(r.preview))}</div>
      <div class="muted meta">${esc(memberLabel(r.member_id))} · ${r.status === "pending" ? t("Next:") + " " : ""}${fmtWhen(r.due_at)} · ${t(REPEAT[r.repeat] || "Once")} · ${chIcon} ${t(CH[r.channel])} ${st}</div>
      ${r.error ? `<div class="rerr">${esc(r.error)}</div>` : ""}
    </div>
    <div class="acts">
      ${r.status === "pending" && r.channel !== "app" ? `<button class="btn quiet" data-rsend="${r.id}">${t("Send now")}</button>` : ""}
      ${(r.status === "failed" || r.status === "missed") && r.channel !== "app" ? `<button class="btn quiet" data-rsend="${r.id}">${t("Try again")}</button>` : ""}
      <button class="btn quiet" data-rdel="${r.id}" aria-label="${esc(t("Delete reminder"))}">✕</button>
    </div></div>`;
}

function wireReminderRows(page) {
  page.querySelectorAll("[data-rsend]").forEach((b) => (b.onclick = async () => {
    busy(b, true, "Sending…");
    try { await api(`/reminders/${b.dataset.rsend}/send`, { method: "POST" }); toast(t("Sent. Check the phone.")); route(); }
    catch (e) {
      busy(b, false); toast(e.message);
      const row = b.closest(".rem"); let el = row.querySelector(".rerr");
      if (!el) { el = document.createElement("div"); el.className = "rerr"; row.querySelector(".body").appendChild(el); }
      el.textContent = e.message;
    }
  }));
  page.querySelectorAll("[data-rdel]").forEach((b) => (b.onclick = async () => {
    if (!confirm(t("Delete this reminder?"))) return;
    try { await api(`/reminders/${b.dataset.rdel}`, { method: "DELETE" }); toast(t("Reminder deleted.")); route(); } catch (e) { toast(e.message); }
  }));
}

function channelPicker(st, memberId) {
  const msgOk = !S.me.offline_mode;
  const opts = [["app", "On screen", true], ["whatsapp", "WhatsApp", st.channels.whatsapp && msgOk], ["sms", "SMS", st.channels.sms && msgOk]];
  const hasPhone = st.phones.find((p) => p.member_id === memberId)?.phone;
  const def = st.channels.whatsapp && msgOk && hasPhone ? "whatsapp" : "app";
  return `<fieldset class="seg"><legend>${t("Send reminder by")}</legend>${opts.map(([v, l, ok]) =>
    `<label class="${ok ? "" : "off"}"><input type="radio" name="channel" value="${v}" ${v === def ? "checked" : ""} ${ok ? "" : "disabled"}> ${t(l)}</label>`).join("")}</fieldset>
    ${!st.channels.whatsapp && !st.channels.sms ? `<p class="muted" style="font-size:14px;margin-top:-8px">${t("WhatsApp and SMS reminders are not set up on this portal yet. On-screen reminders and calendar alarms still work.")}</p>`
      : S.me.offline_mode ? `<p class="muted" style="font-size:14px;margin-top:-8px">${t("Offline mode is on, so only on-screen reminders are available.")}</p>` : ""}`;
}

const SPEC_RX = {
  "Diabetologist": "diabet", "Cardiologist": "cardio|heart", "Endocrinologist": "endocrin|thyroid|diabet", "Gastroenterologist": "gastro|liver",
  "Nephrologist": "nephro|kidney|dialysis", "Chest physician": "chest|pulmo|respir", "Gynaecologist": "gyn|obstet|maternity|women",
  "Orthopaedic doctor": "ortho|bone|joint", "Neurologist": "neuro", "Urologist": "urolog", "Oncologist": "oncolog|cancer",
  "ENT specialist": "\\bent\\b|otolaryng", "Dermatologist": "derma|skin", "Paediatrician": "p(a)?ediat|child", "Ophthalmologist": "ophthal|eye",
  "Psychiatrist": "psychiat|mental", "Dentist": "dent", "General physician": "",
};
const kmBetween = (a, b, c, d) => {
  const R = 6371, rad = (x) => (x * Math.PI) / 180, dLa = rad(c - a), dLo = rad(d - b);
  const h = Math.sin(dLa / 2) ** 2 + Math.cos(rad(a)) * Math.cos(rad(c)) * Math.sin(dLo / 2) ** 2;
  return 2 * R * Math.asin(Math.sqrt(h));
};

function findForm(st, specialty) {
  const specs = [...new Set([specialty, ...st.specialties].filter(Boolean))];
  $("#formSlot").innerHTML = `
    <form class="card careform finder" id="findF">
      <div class="row" style="justify-content:space-between"><h3>${icon("map", 20)} ${t("Find a doctor near me")}</h3><button type="button" class="btn quiet" id="closeF">${t("Close")}</button></div>
      <p class="muted" style="margin-top:0">${t("Find doctors who match your report, then call or get directions.")}</p>
      <div class="grid2">
        <label class="f"><span>${t("Specialty")}</span><select class="input" id="fSpec">${specs.map((x) => `<option value="${esc(x)}" ${x === specialty ? "selected" : ""}>${esc(x)}</option>`).join("")}</select></label>
        <label class="f"><span>${t("Distance")}</span><select class="input" id="fKm">${[2, 5, 10, 25].map((k) => `<option value="${k}" ${k === 5 ? "selected" : ""}>${t("{0} km").replace("{0}", k)}</option>`).join("")}</select></label>
      </div>
      <div class="row"><button class="btn" id="fGo">${icon("map", 18)} ${t("Use my location")}</button>
        <a class="btn ghost" id="fMaps" target="_blank" rel="noopener" href="#">${t("Open in Google Maps")}</a></div>
      <p class="muted" style="font-size:14px">${t("Your location is used only for this search. Nothing from your reports is sent.")}</p>
      <div id="fOut" aria-live="polite"></div>
    </form>`;
  const maps = (lat, lon) => {
    const q = encodeURIComponent($("#fSpec").value + (/doctor|physician|specialist|dentist/i.test($("#fSpec").value) ? "" : " doctor"));
    return lat ? `https://www.google.com/maps/search/${q}/@${lat},${lon},14z` : `https://www.google.com/maps/search/${q}+near+me`;
  };
  let pos = null;
  const upd = () => ($("#fMaps").href = maps(pos?.lat, pos?.lon));
  $("#fSpec").onchange = upd; upd();
  $("#closeF").onclick = () => closeForm("#/appointments");
  $("#formSlot").scrollIntoView({ behavior: "smooth", block: "start" });
  $("#findF").onsubmit = async (e) => {
    e.preventDefault();
    const out = $("#fOut"), go = $("#fGo");
    if (S.me.offline_mode) { out.innerHTML = warnBox(t("Turn off offline mode in Health Privacy Settings to search for doctors.")); return; }
    if (!navigator.geolocation) { toast(t("Allow location access in the browser to find doctors near you.")); return; }
    busy(go, true, "Looking for doctors near you…");
    try {
      pos = await new Promise((res, rej) => navigator.geolocation.getCurrentPosition((p) => res({ lat: +p.coords.latitude.toFixed(5), lon: +p.coords.longitude.toFixed(5) }), rej, { enableHighAccuracy: false, timeout: 15000, maximumAge: 300000 }));
      upd();
      const km = +$("#fKm").value, spec = $("#fSpec").value;
      const kinds = spec === "Dentist" ? "doctors|clinic|hospital|dentist" : "doctors|clinic|hospital";
      const ql = `[out:json][timeout:20];(nwr(around:${km * 1000},${pos.lat},${pos.lon})[amenity~"^(${kinds})$"];nwr(around:${km * 1000},${pos.lat},${pos.lon})[healthcare~"^(doctor|clinic|hospital)$"];);out center 120;`;
      const r = await fetch("https://overpass-api.de/api/interpreter", { method: "POST", body: "data=" + encodeURIComponent(ql), headers: { "Content-Type": "application/x-www-form-urlencoded" }, credentials: "omit", referrerPolicy: "no-referrer" });
      if (!r.ok) throw new Error("overpass");
      const els = (await r.json()).elements || [];
      const rx = SPEC_RX[spec] ? new RegExp(SPEC_RX[spec], "i") : null;
      const seen = new Set();
      const places = els.map((el) => {
        const tg = el.tags || {}, la = el.lat ?? el.center?.lat, lo = el.lon ?? el.center?.lon;
        if (!tg.name || la == null) return null;
        const key = tg.name.toLowerCase() + Math.round(la * 1000) + Math.round(lo * 1000);
        if (seen.has(key)) return null; seen.add(key);
        const hay = [tg.name, tg["healthcare:speciality"], tg.speciality, tg.description].filter(Boolean).join(" ");
        const kind = tg.amenity === "hospital" || tg.healthcare === "hospital" ? "Hospital" : tg.amenity === "doctors" || tg.healthcare === "doctor" ? "Doctor" : "Clinic";
        const addr = [tg["addr:housenumber"], tg["addr:street"], tg["addr:suburb"] || tg["addr:city"]].filter(Boolean).join(", ");
        return { name: tg.name, kind, la, lo, addr, phone: tg.phone || tg["contact:phone"] || "", match: rx ? rx.test(hay) : false, d: kmBetween(pos.lat, pos.lon, la, lo) };
      }).filter(Boolean).sort((a, b) => (b.match - a.match) || (a.d - b.d)).slice(0, 15);
      out.innerHTML = places.length ? `<div class="places">${places.map((p) => `
        <div class="place" data-notr>
          <div><strong>${esc(p.name)}</strong>${p.match ? ` <span class="tag l0">${esc(spec)}</span>` : ""}
            <div class="muted">${t(p.kind)} · ${t("{0} km away").replace("{0}", p.d.toFixed(1))}${p.addr ? " · " + esc(p.addr) : ""}</div></div>
          <div class="row">
            <a class="btn quiet" target="_blank" rel="noopener" href="https://www.google.com/maps/dir/?api=1&destination=${p.la},${p.lo}">${icon("map", 16)} ${t("Directions")}</a>
            ${p.phone ? `<a class="btn quiet" href="tel:${esc(p.phone.split(/[;,]/)[0].replace(/[^\d+]/g, ""))}">${icon("call", 16)} ${t("Call")}</a>` : ""}
            <a class="btn quiet" href="#/appointments/book/${encodeURIComponent(spec)}">${t("Book")}</a>
          </div>
        </div>`).join("")}</div>
        <p class="muted" style="font-size:14px">${t("Results come from OpenStreetMap, so some clinics may be missing. Check by phone before you go.")}</p>`
        : warnBox(t("No matching clinics found on the map nearby. Try a wider distance or open Google Maps."));
    } catch (err) {
      out.innerHTML = warnBox(err && err.code === 1 ? t("Allow location access in the browser to find doctors near you.") : t("Couldn't load nearby places. Open Google Maps instead."));
    }
    busy(go, false);
  };
}

async function bookForm(st, who, specialty) {
  const reps = await api(`/reports?member_id=${who.id}`);
  const specs = [...new Set([specialty, ...st.specialties].filter(Boolean))];
  $("#formSlot").innerHTML = `
    <form class="card careform" id="bookF">
      <div class="row" style="justify-content:space-between"><h3>${t("Book an appointment")}</h3><button type="button" class="btn quiet" id="closeF">${t("Close")}</button></div>
      <div class="grid2">
        <label class="f"><span>${t("For")}</span><select class="input" name="member_id">${memberOptions(who.id)}</select></label>
        <label class="f"><span>${t("Specialty")}</span><select class="input" name="specialty" id="spec">${specs.map((x) => `<option value="${esc(x)}" ${x === specialty ? "selected" : ""}>${esc(x)}</option>`).join("")}</select></label>
      </div>
      <p style="margin:-6px 0 16px"><a id="findDoc" target="_blank" rel="noopener" href="#">${icon("map", 16)} ${t("Find a doctor near me")}</a>
        <span class="muted" style="font-size:14px">${t("Opens Google Maps. Book there by phone or on the hospital's site, then save the details here.")}</span></p>
      <div class="grid2">
        <label class="f"><span>${t("Doctor's name")}</span><input class="input" name="doctor" maxlength="80" placeholder="Dr. …"></label>
        <label class="f"><span>${t("Hospital or clinic")}</span><input class="input" name="hospital" maxlength="120"></label>
        <label class="f"><span>${t("Date")}</span><input class="input" type="date" name="date" min="${todayISO()}" value="${todayISO(1)}" required></label>
        <label class="f"><span>${t("Time")}</span><input class="input" type="time" name="time" value="10:00" required></label>
        <label class="f"><span>${t("Clinic phone (optional)")}</span><input class="input" name="doctor_phone" inputmode="tel" maxlength="30"></label>
        <label class="f"><span>${t("Note (optional)")}</span><input class="input" name="notes" maxlength="200" placeholder="${esc(t("e.g. Ask about thyroid results"))}"></label>
      </div>
      ${reps.length ? `<p class="muted" style="font-size:15px">${t("Take along the Doctor Visit Summary. It opens from the appointment card.")} (${reps.length} ${t("reports")})</p>` : ""}
      <fieldset class="seg"><legend>${t("Remind")}</legend>
        <label><input type="checkbox" name="day_before" checked> ${t("1 day before")}</label>
        <label><input type="checkbox" name="hours_before" checked> ${t("2 hours before")}</label></fieldset>
      <div id="chSlot">${channelPicker(st, who.id)}</div>
      <button class="btn">${t("Save appointment")}</button> <span class="err" id="bookErr" role="alert"></span>
    </form>`;
  const f = $("#bookF");
  const upd = () => ($("#findDoc").href = `https://www.google.com/maps/search/${encodeURIComponent($("#spec").value + " near me")}`);
  $("#spec").onchange = upd; upd();
  f.member_id.onchange = () => ($("#chSlot").innerHTML = channelPicker(st, +f.member_id.value));
  $("#closeF").onclick = () => closeForm("#/appointments");
  $("#formSlot").scrollIntoView({ behavior: "smooth", block: "start" });
  f.onsubmit = async (e) => {
    e.preventDefault();
    const btn = f.querySelector("button.btn:not(.quiet)");
    const body = Object.fromEntries(new FormData(f));
    body.member_id = +body.member_id;
    body.remind = { day_before: f.day_before.checked, hours_before: f.hours_before.checked, channel: f.channel.value };
    delete body.day_before; delete body.hours_before; delete body.channel;
    busy(btn, true, "Saving…");
    try {
      const r = await api("/appointments", { method: "POST", json: body });
      if (r.channel === "app") askNotifyPermission();
      toast(r.reminders.length ? `${t("Appointment saved")} · ${r.reminders.length} ${t("reminders")} (${t(CH[r.channel])})` : t("Appointment saved"));
      location.hash = "#/appointments";
    } catch (err) { busy(btn, false); $("#bookErr").textContent = err.message; }
  };
}

/* ------------------------------------------------------------ medicine and repeat-test reminders */
async function viewReminders(page, kind) {
  const isMed = kind === "medicine";
  document.title = t(isMed ? "Medicine Reminders" : "Repeat Test Reminders") + " — Health ReportMate";
  const q = S.member ? `member_id=${S.member}&` : "";
  const [st, rems, extra] = await Promise.all([careSettings(true), api(`/reminders?${q}kind=${kind}`),
    isMed ? api(`/reminders?${q}kind=custom`) : Promise.resolve([])]);
  const all = rems.concat(extra);
  const pending = all.filter((r) => r.status === "pending").sort((a, b) => a.due_at.localeCompare(b.due_at));
  const recent = all.filter((r) => r.status !== "pending").slice(0, 10);
  const wa = st.channels.whatsapp, sms = st.channels.sms;
  page.innerHTML = `
    <div class="row" style="justify-content:space-between;align-items:flex-start">
      <div><h1>${t(isMed ? "Medicine Reminders" : "Repeat Test Reminders")}</h1>
      <p class="sub">${t(isMed ? "Reminders to take medicines at the time your doctor prescribed. Health ReportMate never suggests medicines or doses."
        : "Reminders to repeat a test on time, such as HbA1c every 3 months. Set them here or from any report.")}</p></div>
      <button class="btn" id="addRem">${icon("bell", 18)} ${t("Add reminder")}</button>
    </div>
    <div id="formSlot"></div>
    <h2>${t("Active reminders")}</h2>
    ${pending.length ? `<div class="rems">${pending.map(remRow).join("")}</div>`
      : `<div class="empty slim"><p>${t(isMed ? "No medicine reminders yet. Add one with the button above." : "No repeat-test reminders yet. Add one here, or open a report and tap Remind me to repeat.")}</p></div>`}
    ${recent.length ? `<details class="orig"><summary>${t("Recently sent")} (${recent.length})</summary><div class="rems">${recent.map(remRow).join("")}</div></details>` : ""}

    <h2>${icon("whatsapp", 22)} ${t("WhatsApp & SMS")}</h2>
    ${S.me.offline_mode ? warnBox(t("Offline mode is on, so no WhatsApp or SMS messages are sent. Reminders still appear on screen.")) : ""}
    ${wa || sms ? `
      <div class="card">
        <p style="margin-top:0">${t("Add the number each person's reminders should go to. Your own Sabha Pramaan mobile number is used if you leave yours empty.")}</p>
        ${st.join_link ? `<p><a class="btn ghost" href="${esc(st.join_link)}" target="_blank" rel="noopener">${icon("whatsapp", 18)} ${t("Open WhatsApp to join")}</a>
          <span class="muted" style="font-size:14px">${t("This portal uses the WhatsApp test service: each person must send the join message once, and again every 3 days.")}</span></p>` : ""}
        <div class="phones">${st.phones.map((p) => `
          <form class="phone-row" data-m="${p.member_id}">
            <strong>${esc(p.relation === "Self" ? t("Me") : p.name)}</strong>
            <input class="input" name="phone" inputmode="tel" maxlength="20" placeholder="${p.phone ? esc(p.phone) : "98765 43210"}" aria-label="${esc(t("Phone"))} ${esc(p.name)}">
            <button class="btn quiet">${t("Save")}</button>
            <button type="button" class="btn quiet" data-test="${p.member_id}" ${p.phone ? "" : "disabled"}>${t("Send test")}</button>
          </form>`).join("")}</div>
        <p class="muted" style="font-size:14px;margin-bottom:0">${t("Numbers are stored encrypted. Messages say only what the reminder is for and when, never test results.")}</p>
      </div>` : `
      <div class="card">
        <p style="margin-top:0"><strong>${t("WhatsApp and SMS reminders are not set up on this portal yet.")}</strong>
          ${t("The portal administrator can turn them on. Until then, reminders pop up on screen while Health ReportMate is open, and Add to calendar on any appointment puts alarms in your phone's calendar.")}</p>
      </div>`}
    ${disclaimerHTML()}`;
  wireReminderRows(page);
  page.querySelectorAll(".phone-row").forEach((f) => (f.onsubmit = async (e) => {
    e.preventDefault();
    try {
      const r = await api("/care/phone", { method: "PUT", json: { member_id: +f.dataset.m, phone: f.phone.value } });
      toast(r.phone ? t("Number saved.") : t("Number removed.")); route();
    } catch (err) { toast(err.message); }
  }));
  page.querySelectorAll("[data-test]").forEach((b) => (b.onclick = async () => {
    busy(b, true, "Sending…");
    try { await api("/care/test", { method: "POST", json: { member_id: +b.dataset.test, channel: wa ? "whatsapp" : "sms" } }); toast(t("Test sent. Check the phone.")); }
    catch (e) { toast(e.message); }
    busy(b, false);
  }));
  $("#addRem").onclick = () => reminderForm(st, current(), kind);
}

function reminderForm(st, who, kind) {
  const isMed = kind === "medicine";
  $("#formSlot").innerHTML = `
    <form class="card careform" id="remF">
      <div class="row" style="justify-content:space-between"><h3>${t("Add reminder")}</h3><button type="button" class="btn quiet" id="closeF">${t("Close")}</button></div>
      ${isMed ? `<fieldset class="seg"><legend>${t("Type")}</legend>
        <label><input type="radio" name="kind" value="medicine" checked> ${t("Medicine")}</label>
        <label><input type="radio" name="kind" value="custom"> ${t("Other")}</label></fieldset>` : `<input type="hidden" name="kind" value="test">`}
      <div class="grid2">
        <label class="f"><span>${t("For")}</span><select class="input" name="member_id">${memberOptions(who.id)}</select></label>
        <label class="f"><span id="titleL">${t(isMed ? "Medicine (as your doctor prescribed)" : "Which test")}</span><input class="input" name="title" required maxlength="120" placeholder="${esc(t(isMed ? "e.g. thyroid tablet" : "e.g. HbA1c"))}"></label>
        <label class="f"><span>${t("Date")}</span><input class="input" type="date" name="date" min="${todayISO()}" value="${isMed ? todayISO() : todayISO(90)}" required></label>
        <label class="f"><span>${t("Time")}</span><input class="input" type="time" name="time" value="${isMed ? "08:00" : "09:00"}" required></label>
        <label class="f"><span>${t("Repeat")}</span><select class="input" name="repeat">${Object.entries(REPEAT).map(([k, v]) => `<option value="${k}" ${k === (isMed ? "daily" : "none") ? "selected" : ""}>${t(v)}</option>`).join("")}</select></label>
        <label class="f"><span>${t("Note (optional)")}</span><input class="input" name="note" maxlength="200" placeholder="${esc(t(isMed ? "e.g. after breakfast" : "e.g. fasting sample"))}"></label>
      </div>
      <div id="chSlot">${channelPicker(st, who.id)}</div>
      <button class="btn">${t("Save reminder")}</button> <span class="err" id="remErr" role="alert"></span>
    </form>`;
  const f = $("#remF");
  f.querySelectorAll("[name=kind][type=radio]").forEach((r) => (r.onchange = () => {
    const k = f.querySelector("[name=kind]:checked").value;
    $("#titleL").textContent = t(k === "medicine" ? "Medicine (as your doctor prescribed)" : "What to remind about");
    f.title.placeholder = t(k === "medicine" ? "e.g. thyroid tablet" : "e.g. Collect X-ray report");
    f.repeat.value = k === "medicine" ? "daily" : "none";
  }));
  f.member_id.onchange = () => ($("#chSlot").innerHTML = channelPicker(st, +f.member_id.value));
  $("#closeF").onclick = () => ($("#formSlot").innerHTML = "");
  $("#formSlot").scrollIntoView({ behavior: "smooth", block: "start" });
  f.title.focus();
  f.onsubmit = async (e) => {
    e.preventDefault();
    const btn = f.querySelector("button.btn:not(.quiet)");
    const body = Object.fromEntries(new FormData(f)); body.member_id = +body.member_id;
    busy(btn, true, "Saving…");
    try {
      const r = await api("/reminders", { method: "POST", json: body });
      if (body.channel === "app") askNotifyPermission();
      toast(`${t("Reminder set for")} ${fmtWhen(r.due_at)}`); route();
    } catch (err) { busy(btn, false); $("#remErr").textContent = err.message; }
  };
}

/* ------------------------------------------------------------ on-screen reminders: checked every 30 s while the page is open */
function askNotifyPermission() {
  if ("Notification" in window && Notification.permission === "default") {
    try { Notification.requestPermission().catch(() => {}); } catch {}
  }
}
async function systemNotify(title, body, tag, url) {
  if (!("Notification" in window) || Notification.permission !== "granted") return;
  const opts = { body, tag, icon: "/icon-192.png", badge: "/icon-192.png", renotify: true, requireInteraction: true, data: { url } };
  try {
    const reg = "serviceWorker" in navigator && (await navigator.serviceWorker.getRegistration());
    if (reg) return await reg.showNotification(title, opts);
  } catch {}
  try { new Notification(title, opts); } catch {}
}
const _shownRem = new Set();
function showReminder(r) {
  const key = r.id + "@" + (r.due_at || "");
  if (_shownRem.has(key)) return;
  _shownRem.add(key);
  const text = cleanPreview(r.text);
  const page = { medicine: "medicines", test: "tests", appointment: "appointments" }[r.kind] || "medicines";
  systemNotify(t("Health reminder"), text, "hrm-rem-" + r.id, "/health#/" + page);
  const el = document.createElement("div");
  el.className = "reminder-pop"; el.setAttribute("role", "alert");
  el.innerHTML = `<div>${icon("bell", 22)}</div><div><strong>${t("Reminder")}</strong><p data-notr>${esc(text)}</p>
    <div class="row"><button class="btn" data-ok>${t("OK")}</button><button class="btn quiet" data-say>${icon("speaker", 16)} ${t("Listen")}</button></div></div>`;
  let stack = $(".reminder-stack");
  if (!stack) { stack = document.createElement("div"); stack.className = "reminder-stack"; document.body.appendChild(stack); }
  stack.appendChild(el);
  el.querySelector("[data-ok]").onclick = () => el.remove();
  el.querySelector("[data-say]").onclick = (e) => speak(text, e.currentTarget);
  try { navigator.vibrate && navigator.vibrate([200, 100, 200]); } catch {}
}
let _polling = false;
async function pollReminders() {
  if (!S.me || S.me.locked || !$("#page") || _polling || document.hidden) return;
  _polling = true;
  try {
    const due = await api("/reminders/due", { noLock: true });
    if (Array.isArray(due)) due.forEach(showReminder);
    const slot = $("#formSlot"), typing = /^(INPUT|SELECT|TEXTAREA)$/.test(document.activeElement?.tagName || "");
    const view = location.hash.split("/")[1];
    if (due.length && ["appointments", "medicines", "tests"].includes(view) && slot && !slot.innerHTML.trim() && !typing) route();
  } catch {}
  _polling = false;
}
setInterval(pollReminders, 30000);
document.addEventListener("visibilitychange", () => { if (!document.hidden) pollReminders(); });
window.addEventListener("focus", pollReminders);
