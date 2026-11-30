/* Health ReportMate — Health Privacy Settings: offline mode, consent for external processing, Health PIN,
   export, deletion, activity log, and consent-based sharing with a doctor or a Panchayat health camp. */
async function viewPrivacy(page, sub) {
  document.title = t("Health Privacy Settings") + " — Health ReportMate";
  if (sub === "share") {
    const [, , , mid, rid] = location.hash.split("/");
    return viewShareForm(page, mid ? +mid : current().id, rid ? +rid : null);
  }
  const [log, shares] = await Promise.all([api("/privacy/audit"), api("/shares")]);
  const st = S.status, me = S.me;
  const stateTag = { active: "l0", expired: "l1", revoked: "l1" };
  page.innerHTML = `
    <h1>${t("Health Privacy Settings")}</h1>
    <p class="sub">${t("Your medical records are private to you. Panchayat officials, administrators and other citizens cannot see them. Here is how they are protected and what you control.")}</p>

    <div class="card switch">
      <input type="checkbox" id="off" ${me.offline_mode ? "checked" : ""} aria-describedby="offDesc">
      <div><label for="off"><h3>${t("Offline mode")}</h3></label>
      <p id="offDesc" style="margin:0;color:var(--ink-2)">${t("Nothing is sent to any outside service. Reports are explained with the built-in translations, and voice uses only your browser's own voices. WhatsApp/SMS reminders and doctor search are off.")}</p></div>
    </div>
    <div class="card switch">
      <input type="checkbox" id="cons" ${me.external_consent ? "checked" : ""} aria-describedby="consDesc">
      <div><label for="cons"><h3>${t("Allow external AI and translation services")}</h3></label>
      <p id="consDesc" style="margin:0;color:var(--ink-2)">${t("Needed to read photos of reports, for AI chat answers, online translation and online voice. Names, phone numbers, Aadhaar numbers and addresses are removed before any text is sent. You can withdraw this at any time.")}
        ${me.external_consent_at ? `<br><small>${t("Consent given on")} ${fmtTs(me.external_consent_at)}</small>` : ""}
        ${st.llm ? "" : `<br><small>${t("No AI service is configured on this portal, so answers are built on the server only.")}</small>`}</p></div>
    </div>

    <h2>${icon("lock", 20)} ${t("Health PIN")}</h2>
    <div class="card">
      <p style="margin-top:0">${t(me.pin_set ? "A Health PIN is set. Your records need the PIN after 12 hours, or after you lock them, even if someone else signs in to your Sabha Pramaan account."
        : "Add an optional Health PIN so that your medical records need a second code, even if someone else gets into your Sabha Pramaan account.")}</p>
      <form id="pinF" class="pinrow" autocomplete="off">
        ${me.pin_set ? `<label class="f"><span>${t("Current PIN")}</span><input class="input" name="current" type="password" inputmode="numeric" pattern="[0-9]{4,12}" maxlength="12" autocomplete="off" required></label>` : ""}
        <label class="f"><span>${t(me.pin_set ? "New PIN" : "PIN (4 to 12 digits)")}</span><input class="input" name="pin" type="password" inputmode="numeric" pattern="[0-9]{4,12}" maxlength="12" autocomplete="new-password" required></label>
        <label class="f"><span>${t("Repeat PIN")}</span><input class="input" name="pin2" type="password" inputmode="numeric" maxlength="12" autocomplete="new-password" required></label>
        <div class="row"><button class="btn">${t(me.pin_set ? "Change PIN" : "Set PIN")}</button>
          ${me.pin_set ? `<button type="button" class="btn quiet" id="pinOff">${t("Remove PIN")}</button>` : ""}</div>
        <p class="err" id="pinErr" role="alert" style="margin:0"></p>
      </form>
      <p class="muted" style="font-size:14px;margin-bottom:0">${t("If you forget the PIN, the portal cannot recover it. You can still delete your health data and start again.")}</p>
    </div>

    <h2>${icon("share", 20)} ${t("Shared with a doctor or health camp")}</h2>
    <p class="muted">${t("Nothing is shared unless you create a link. Each link needs a PIN, works only for the time you choose, and you can withdraw it any time.")}</p>
    <p><a class="btn ghost" href="#/privacy/share/${current().id}">${icon("share", 18)} ${t("Share reports")}</a></p>
    ${shares.length ? `<div class="card"><table class="log">${shares.map((s) => `<tr>
        <td><b>${esc(memberLabel(s.member_id))}</b> · ${s.report_count} ${t("reports")}${s.include_summary ? " + " + t("summary") : ""}
          ${s.recipient ? `<br><small data-notr>${t("For")}: ${esc(s.recipient)}</small>` : ""}${s.camp ? `<br><small data-notr>${icon("camp", 14)} ${esc(s.camp.title)}</small>` : ""}
          <br><small>${t("Expires")} ${fmtTs(s.expires_at)} · ${t("Opened")} ${s.views}×</small> <span class="tag ${stateTag[s.state]}">${t(cap(s.state))}</span></td>
        <td style="white-space:nowrap"><button class="btn quiet" data-views="${s.id}">${t("Views")}</button>
          ${s.state === "active" ? `<button class="btn quiet" data-revoke="${s.id}">${t("Withdraw")}</button>` : ""}</td></tr>
        <tr hidden id="views-${s.id}"><td colspan="2"></td></tr>`).join("")}</table></div>`
      : `<div class="empty slim"><p>${t("You have not shared anything.")}</p></div>`}

    <h2>${t("How your data is protected")}</h2>
    <div class="shield">
      <div class="card"><h3>${t("Encrypted at rest")}</h3><p>${t("Every report, file, explanation, phone number and reminder is encrypted (Fernet / AES) before it is saved in the database.")}</p></div>
      <div class="card"><h3>${t("Only you")}</h3><p>${t("Records are linked to your Sabha Pramaan account. Officials and administrators cannot open them, and they are never part of public dashboards or statistics.")}</p></div>
      <div class="card"><h3>${t("Names removed first")}</h3><p>${t("Personal details are stripped before any text goes to a translation or AI service, and only if you allowed it above.")}</p></div>
      <div class="card"><h3>${t("Activity log")}</h3><p>${t("Every upload, share, export and change is logged below without any medical details.")}</p></div>
    </div>

    <h2>${t("Your data")}</h2>
    <div class="row">
      <button class="btn ghost" id="exp">${icon("download", 18)} ${t("Download all my health data")}</button>
      <button class="btn danger" id="delAll">${t("Delete all my health data")}</button>
    </div>
    <p class="muted" style="font-size:14px">${t("Deleting removes every report, family profile, appointment, reminder and share link from Health ReportMate. Your Sabha Pramaan account stays.")}</p>

    <h2>${t("Recent activity")}</h2>
    <div class="card"><table class="log">${log.map((l) => `<tr><td>${esc(t(cap(l.action.replace(/_/g, " "))))}${l.detail ? " — " + esc(l.detail) : ""}</td><td>${fmtTs(l.at)}</td></tr>`).join("") || `<tr><td>${t("No activity yet")}</td></tr>`}</table></div>
    ${disclaimerHTML()}`;

  const setMe = async (json, msg, el) => {
    try { S.me = { ...S.me, ...(await api("/me", { method: "PUT", json })) }; toast(msg); renderShell(); route(); }
    catch (e) { el.checked = !el.checked; toast(e.message); }
  };
  $("#off").onchange = (e) => setMe({ offline_mode: e.target.checked },
    t(e.target.checked ? "Offline mode on. Nothing is sent to outside services." : "Offline mode off."), e.target);
  $("#cons").onchange = (e) => {
    if (e.target.checked && !confirm(t("Allow Health ReportMate to send report text (with names removed) and photos to external AI and translation services?"))) { e.target.checked = false; return; }
    setMe({ external_consent: e.target.checked }, t(e.target.checked ? "Consent saved." : "Consent withdrawn. No outside AI services will be used."), e.target);
  };

  const pf = $("#pinF");
  pf.onsubmit = async (e) => {
    e.preventDefault();
    const err = $("#pinErr"), pin = pf.pin.value.trim();
    if (!/^\d{4,12}$/.test(pin)) { err.textContent = t("The Health PIN must be 4 to 12 digits."); return; }
    if (pin !== pf.pin2.value.trim()) { err.textContent = t("The two PINs do not match."); return; }
    const btn = pf.querySelector("button.btn:not(.quiet)"); busy(btn, true, "Saving…");
    try {
      await api("/pin", { method: "POST", json: { pin, current: pf.current ? pf.current.value.trim() : null } });
      S.me.pin_set = true; toast(t("Health PIN saved.")); renderShell(); route();
    } catch (e2) { busy(btn, false); err.textContent = e2.message; }
  };
  $("#pinOff")?.addEventListener("click", async () => {
    const cur = pf.current.value.trim();
    if (!cur) { $("#pinErr").textContent = t("Enter your current PIN to remove it."); pf.current.focus(); return; }
    if (!confirm(t("Remove the Health PIN?"))) return;
    try { await api("/pin/remove", { method: "POST", json: { pin: cur } }); S.me.pin_set = false; toast(t("Health PIN removed.")); renderShell(); route(); }
    catch (e) { $("#pinErr").textContent = e.message; }
  });

  page.querySelectorAll("[data-revoke]").forEach((b) => (b.onclick = async () => {
    if (!confirm(t("Withdraw this link? The doctor or camp will no longer be able to open it."))) return;
    try { await api(`/shares/${b.dataset.revoke}`, { method: "DELETE" }); toast(t("Link withdrawn.")); route(); } catch (e) { toast(e.message); }
  }));
  page.querySelectorAll("[data-views]").forEach((b) => (b.onclick = async () => {
    const row = $("#views-" + b.dataset.views);
    if (!row.hidden) { row.hidden = true; return; }
    try {
      const v = await api(`/shares/${b.dataset.views}/views`);
      row.firstElementChild.innerHTML = v.length ? v.map((x) => `<div><small>${fmtTs(x.at)} · ${x.ok ? t("Opened") : t("Wrong PIN")}</small></div>`).join("") : `<small>${t("Not opened yet.")}</small>`;
      row.hidden = false;
    } catch (e) { toast(e.message); }
  }));

  $("#exp").onclick = async (e) => {
    const b = e.currentTarget; busy(b, true, "Preparing…");
    try { await download("/privacy/export", "health-reportmate-my-data.json"); toast(t("Your data was downloaded.")); } catch (err) { toast(err.message); }
    busy(b, false);
  };
  $("#delAll").onclick = async () => {
    const word = prompt(t("This permanently deletes all your health reports, family profiles, appointments, reminders and share links. Type DELETE to confirm."));
    if (word === null) return;
    if (word.trim() !== "DELETE") { toast(t("Not deleted. You must type DELETE.")); return; }
    try {
      await api("/privacy/delete", { method: "POST", json: { confirm: "DELETE" } });
      toast(t("All your health data was deleted."));
      S.me = null; S.members = []; S.member = null; _careCache = null;
      setTimeout(() => location.assign("/"), 1200);
    } catch (e) { toast(e.message); }
  };
}

/* ------------------------------------------------------------ consent-based share */
async function viewShareForm(page, memberId, reportId) {
  const m = S.members.find((x) => x.id === memberId) || self();
  S.member = m.id;
  const [reps, camps] = await Promise.all([api(`/reports?member_id=${m.id}`),
    fetch("/api/camps", { credentials: "same-origin" }).then((r) => (r.ok ? r.json() : null)).catch(() => null)]);
  const openCamps = (camps?.camps || []).filter((c) => !c.cancelled && c.when !== "past");
  page.innerHTML = `
    <p><a href="#/privacy">${icon("back", 16)} ${t("Health Privacy Settings")}</a></p>
    <h1>${t("Share reports")}</h1>
    <p class="sub">${t("Create a private link for a doctor or a Panchayat health camp. They need the link and the PIN. You choose what they see and for how long.")}</p>
    <form class="card careform" id="shF">
      <div class="grid2">
        <label class="f"><span>${t("Whose records")}</span><select class="input" name="member_id">${memberOptions(m.id)}</select></label>
        <label class="f"><span>${t("Doctor or health worker (optional)")}</span><input class="input" name="recipient" maxlength="80" placeholder="${esc(t("e.g. Dr. Lakshmi, PHC"))}"></label>
        <label class="f"><span>${t("Health camp (optional)")}</span><select class="input" name="camp_id"><option value="">${t("Not for a camp")}</option>
          ${openCamps.map((c) => `<option value="${c.id}">${esc(c.title)} · ${fmtTs(c.starts_at)}</option>`).join("")}</select>
          <small class="muted">${t("Camp registration does not need your reports. Sharing is optional.")}</small></label>
        <label class="f"><span>${t("Link works for")}</span><select class="input" name="hours">
          ${[[2, "2 hours"], [24, "1 day"], [72, "3 days"], [168, "7 days"]].map(([h, l]) => `<option value="${h}" ${h === 24 ? "selected" : ""}>${t(l)}</option>`).join("")}</select></label>
      </div>
      <fieldset class="checks"><legend>${t("Reports to share")}</legend>
        ${reps.length ? reps.map((r) => `<label><input type="checkbox" name="rid" value="${r.id}" ${r.id === reportId ? "checked" : ""}>
          <span data-notr>${esc(r.title)}</span> <small class="muted">${r.report_date ? fmtDate(r.report_date) : ""}</small></label>`).join("")
          : `<p class="muted">${t("No reports for this person yet.")}</p>`}
      </fieldset>
      <label class="consent-row"><input type="checkbox" name="include_summary" ${reportId ? "" : "checked"}> ${t("Include the Doctor Visit Summary (latest values from all of this person's reports)")}</label>
      <label class="consent-row"><input type="checkbox" name="consent" required> <b>${t("I agree to share the selected information with the person I give the link and PIN to.")}</b></label>
      <button class="btn">${icon("share", 18)} ${t("Create link")}</button> <span class="err" id="shErr" role="alert"></span>
    </form>
    <div id="shOut" aria-live="polite"></div>
    ${disclaimerHTML()}`;
  const f = $("#shF");
  f.member_id.onchange = () => { location.hash = `#/privacy/share/${f.member_id.value}`; };
  f.onsubmit = async (e) => {
    e.preventDefault();
    const err = $("#shErr"); err.textContent = "";
    const rids = [...f.querySelectorAll("[name=rid]:checked")].map((x) => +x.value);
    if (!rids.length && !f.include_summary.checked) { err.textContent = t("Choose at least one report, or include the doctor visit summary."); return; }
    if (!f.consent.checked) { err.textContent = t("Please confirm that you agree to share the selected information."); return; }
    const btn = f.querySelector("button.btn"); busy(btn, true, "Creating…");
    try {
      const r = await api("/shares", { method: "POST", json: { member_id: +f.member_id.value, report_ids: rids, include_summary: f.include_summary.checked,
        camp_id: f.camp_id.value ? +f.camp_id.value : null, recipient: f.recipient.value, hours: +f.hours.value, consent: true } });
      let qr = ""; try { const q = qrcode(0, "M"); q.addData(r.url); q.make(); qr = q.createSvgTag({ cellSize: 4, margin: 2, scalable: true }); } catch {}
      f.hidden = true;
      $("#shOut").innerHTML = `<div class="card share-out">
        <h3>${t("Link created")}</h3>
        <p>${t("Give the doctor this link and PIN. Tell the PIN separately, for example by phone or in person.")}</p>
        <div class="row" style="align-items:flex-start;gap:20px">
          ${qr ? `<div class="qr" style="width:180px;max-width:45vw">${qr}</div>` : ""}
          <div style="flex:1;min-width:220px">
            <label class="f"><span>${t("Link")}</span><input class="input" id="shUrl" readonly value="${esc(r.url)}"></label>
            <p>${t("PIN")}: <b class="share-pin">${esc(r.pin)}</b></p>
            <p class="muted">${t("Expires")} ${fmtTs(r.expires_at)}</p>
            <div class="row"><button class="btn quiet" id="cp">${t("Copy link")}</button>
              <a class="btn quiet" target="_blank" rel="noopener" href="https://wa.me/?text=${encodeURIComponent(r.url)}">${icon("whatsapp", 16)} ${t("Send link on WhatsApp")}</a>
              <a class="btn ghost" href="#/privacy">${t("Done")}</a></div>
          </div>
        </div>
        <p class="muted" style="font-size:14px;margin-bottom:0">${t("The PIN is shown only once. You can withdraw the link any time in Health Privacy Settings, and you will see each time it is opened.")}</p>
      </div>`;
      $("#cp").onclick = async () => { try { await navigator.clipboard.writeText(r.url); toast(t("Link copied.")); } catch { $("#shUrl").select(); } };
    } catch (e2) { busy(btn, false); err.textContent = e2.message; }
  };
}

boot().catch((e) => showOffline(e.message));
