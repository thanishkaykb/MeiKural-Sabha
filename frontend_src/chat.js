// ------------------------------------------------------------------ site assistant (round button, bottom right, every page)
// Answers come from POST /api/chat (backend/chatbot.py), built only from this site's data. With an AI key on the server
// the reply is a short answer in the chosen language; without one, the same facts are shown as cards with these labels.
(function chatAssistant() {
  const SS = { get(k, d) { try { return JSON.parse(sessionStorage.getItem(k)) ?? d; } catch (e) { return d; } },
               set(k, v) { try { sessionStorage.setItem(k, JSON.stringify(v)); } catch (e) {} } };
  const IC_CHAT = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 12a8 8 0 0 1-11.6 7.1L4 20l1-4.6A8 8 0 1 1 21 12z"/><path d="M8.5 10.5h7M8.5 14h4.5"/></svg>';
  const IC_X = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round"><path d="M6 6l12 12M18 6L6 18"/></svg>';
  const IC_SEND = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M4 12l16-8-6 16-2.5-6.5z"/></svg>';
  const fab = document.createElement("button");
  fab.className = "chatfab"; fab.type = "button"; fab.innerHTML = IC_CHAT;
  fab.setAttribute("aria-haspopup", "dialog"); fab.setAttribute("aria-controls", "chatbox");
  const box = document.createElement("section");
  box.className = "chatbox"; box.id = "chatbox"; box.hidden = true; box.setAttribute("role", "dialog");
  box.innerHTML = `<div class="ch"><div><b data-i="chat_title"></b><small data-i="chat_sub"></small></div>
    <button type="button" class="cnew" data-i="chat_clear"></button><button type="button" class="cx">${IC_X}</button></div>
    <div class="chatlog" aria-live="polite"></div>
    <form class="chatin"><textarea rows="1" maxlength="600" data-ip="chat_ph"></textarea><button type="submit">${IC_SEND}</button></form>
    <div class="chatnote" data-i="chat_note"></div>`;
  document.body.append(fab, box);
  const log = box.querySelector(".chatlog"), form = box.querySelector("form"), ta = box.querySelector("textarea"), sendBtn = form.querySelector("button");
  let hist = SS.get("sp_chat", []), busyNow = false;

  function labels() {
    box.querySelectorAll("[data-i]").forEach(e => e.textContent = t(e.dataset.i));
    ta.placeholder = t("chat_ph");
    fab.title = t("chat_open"); fab.setAttribute("aria-label", t("chat_open"));
    box.setAttribute("aria-label", t("chat_title"));
    box.querySelector(".cx").setAttribute("aria-label", t("chat_close")); sendBtn.setAttribute("aria-label", t("chat_send"));
  }
  // Follow language changes made anywhere on the page.
  new MutationObserver(() => { labels(); if (!box.hidden && !hist.length) draw(); }).observe(document.documentElement, { attributes: true, attributeFilter: ["lang"] });

  const gpBtn = (id, name) => `<button type="button" class="lnk" data-gp="${+id}">${esc(name)}</button>`;
  const row = (k, v) => v === undefined || v === null || v === "" ? "" : `<dt>${esc(t(k))}</dt><dd>${v}</dd>`;
  const rank = r => r ? `${num(r.rank, 0)} / ${num(r.of, 0)}` : null;
  const topList = (list, withBlock) => list && list.length ? `<ol>${list.map(x => `<li>${gpBtn(x.id, x.name)}${withBlock ? ` <span class="sub">(${esc(x.block)})</span>` : ""} – ${num(x.pai2)}</li>`).join("")}</ol>` : "";
  function card(c) {
    if (c.type === "gp") {
      const i = c.info || {}, m = c.meetings || {};
      const g = c.grade ? { grade: c.grade } : null;
      return `<div class="ccard"><h4>${esc(c.name)}</h4><div class="sub">${esc(t("block"))}: ${esc(c.block)} · ${esc(t("district"))}: ${esc(c.district)}</div>
        <div class="sc"><span class="big" style="color:${scoreCol(c.pai2)}">${c.pai2 == null ? "–" : num(c.pai2)}</span>${g ? pill(gradeCls(g.grade), gradeLbl(g)) : `<span class="sub">${esc(t("no_score"))}</span>`}<span class="sub">${esc(t("pai_overall"))} · 2023-24</span></div>
        <dl>${row("rank_in_block", rank(c.rank && c.rank.block))}${row("rank_in_district", rank(c.rank && c.rank.district))}${row("rank_in_state", rank(c.rank && c.rank.state))}
        ${row("head", i.head_name ? esc((i.head_title ? i.head_title + ": " : "") + i.head_name) : null)}${row("secretary", i.secretary_name ? esc(i.secretary_name) : null)}
        ${row("office", i.office_address ? esc(i.office_address) : null)}${row("population", i.population ? num(i.population, 0) : null)}${row("wards", i.wards ? num(i.wards, 0) : null)}
        ${row("officials_here", c.officials && c.officials.length ? c.officials.map(o => esc(o.name + (o.designation ? " (" + o.designation + ")" : ""))).join(", ") : esc(t("chat_no_officials")))}
        ${row("chat_meetings", num(m.recorded || 0, 0))}${row("upcoming", m.upcoming && m.upcoming.length ? m.upcoming.map(u => esc(u.title + " – " + u.when + (u.venue ? ", " + u.venue : ""))).join("<br>") : null)}
        ${row("chat_grievances", c.grievances && c.grievances.total ? num(c.grievances.resolved, 0) + " / " + num(c.grievances.total, 0) : null)}
        ${row("chat_works", c.works && c.works.total ? num(c.works.total, 0) : null)}</dl>
        <button type="button" class="btn o go" data-gp="${+c.id}">${esc(t("see_pai"))}</button></div>`;
    }
    if (c.type === "block" || c.type === "district" || c.type === "state") {
      const sub = c.type === "block" ? `${esc(t("block"))} · ${esc(t("district"))}: ${esc(c.district)}` : c.type === "district" ? esc(t("district")) : "";
      return `<div class="ccard"><h4>${esc(c.name)}</h4>${sub ? `<div class="sub">${sub}</div>` : ""}
        <dl>${c.districts_count ? row("chat_districts", num(c.districts_count, 0)) : ""}${c.blocks_count ? row("chat_blocks", num(c.blocks_count, 0)) : ""}
        ${row("chat_gps", num(c.village_panchayats, 0))}${row("villages_scored", num(c.scored_pai2, 0))}
        ${row("average", c.avg_pai2 == null ? null : num(c.avg_pai2) + " (PAI 2023-24)")}
        ${c.meetings_recorded_here ? row("chat_meetings", num(c.meetings_recorded_here, 0)) : ""}</dl>
        ${c.top && c.top.length ? `<div class="sub" style="margin-top:6px">${esc(t("top_villages"))}</div>${topList(c.top, true)}` : ""}
        ${c.bottom && c.bottom.length ? `<div class="sub" style="margin-top:6px">${esc(t("chat_bottom"))}</div>${topList(c.bottom, true)}` : ""}</div>`;
    }
    if (c.type === "choices") {
      return `<div class="ccard"><div class="sub">${esc(t("chat_pick"))}</div><ol>${c.items.map(x => `<li><button type="button" class="lnk" data-ask="${esc(x.name + " " + x.block + " block " + x.district)}">${esc(x.name)}</button> <span class="sub">(${esc(x.block)}, ${esc(x.district)})</span></li>`).join("")}</ol></div>`;
    }
    return "";
  }
  function botHtml(m) {
    if (m.err) return esc(m.err);
    let h = "";
    if (m.answer) h += `<div style="white-space:pre-line">${esc(m.answer.replace(/\*\*(.+?)\*\*/g, "$1").replace(/^#+\s*/gm, ""))}</div>`;
    else if (m.cards && m.cards.some(c => c.type !== "choices")) h += `<div>${esc(t("chat_found"))}</div>`;
    else if (m.cards && m.cards.length) h += "";  // only "which one?" choices: the card says it
    else h += `<div>${esc(t("chat_nothing"))}</div>`;
    if (!m.answer || m.cards.some(c => c.type === "choices")) h += (m.cards || []).map(card).join("");
    else h += (m.cards || []).filter(c => c.type === "gp").map(c => `<button type="button" class="btn o go" data-gp="${+c.id}">${esc(c.name)}: ${esc(t("see_pai"))}</button>`).join(" ");
    if (m.pages && m.pages.length) h += `<div class="cchips">${m.pages.map(p => `<button type="button" data-page="${esc(p.page)}">${esc(t(p.label))}</button>`).join("")}</div>`;
    if (!m.answer && (m.cards || []).some(c => c.type !== "choices")) h += `<div class="sub" style="margin-top:6px;font-size:.72rem">${esc(t("chat_src"))}</div>`;
    return h;
  }
  function draw() {
    const out = [`<div class="cmsg b">${esc(t("chat_hello"))}</div>`];
    if (!hist.length) out.push(`<div class="cchips">${["chat_ex1", "chat_ex2", "chat_ex3"].map(k => `<button type="button" data-ask="${esc(t(k))}">${esc(t(k))}</button>`).join("")}</div>`);
    for (const m of hist) out.push(m.role === "user" ? `<div class="cmsg u">${esc(m.text)}</div>` : `<div class="cmsg b${m.answer ? "" : " wide"}">${botHtml(m)}</div>`);
    if (busyNow) out.push(`<div class="cmsg b"><span class="typing" aria-label="${esc(t("chat_typing"))}"><i></i><i></i><i></i></span></div>`);
    log.innerHTML = out.join("");
    log.scrollTop = log.scrollHeight;
  }
  async function ask(text) {
    text = String(text || "").trim().slice(0, 600);
    if (!text || busyNow) return;
    const history = hist.slice(-8).map(m => ({ role: m.role === "user" ? "user" : "bot", text: (m.role === "user" ? m.text : (m.answer || (m.cards || []).map(c => c.name).filter(Boolean).join(", ") || "-")).slice(0, 1500) }));
    hist.push({ role: "user", text }); busyNow = true; sendBtn.disabled = true; draw();
    try {
      const ctx = (typeof VIEWGP !== "undefined" && VIEWGP && VIEWGP.id) || (typeof ME !== "undefined" && ME && ME.gp && ME.gp.id) || null;
      const d = await api("/api/chat", { method: "POST", body: { message: text, lang: LANG, history, context_gp: ctx } });
      hist.push({ role: "bot", answer: d.answer, cards: d.cards || [], pages: d.pages || [] });
    } catch (e) {
      hist.push({ role: "bot", err: e.status === 429 ? e.message : t("chat_err") });
    }
    busyNow = false; sendBtn.disabled = false;
    hist = hist.slice(-30); SS.set("sp_chat", hist); draw();
  }
  function openBox(on) {
    box.hidden = !on; fab.setAttribute("aria-expanded", String(on)); fab.innerHTML = on ? IC_X : IC_CHAT;
    if (on) { labels(); draw(); setTimeout(() => ta.focus(), 30); }
  }
  fab.addEventListener("click", () => openBox(box.hidden));
  box.querySelector(".cx").addEventListener("click", () => { openBox(false); fab.focus(); });
  box.querySelector(".cnew").addEventListener("click", () => { hist = []; SS.set("sp_chat", hist); draw(); ta.focus(); });
  box.addEventListener("keydown", e => { if (e.key === "Escape") { openBox(false); fab.focus(); } });
  form.addEventListener("submit", e => { e.preventDefault(); const v = ta.value; ta.value = ""; ta.style.height = ""; ask(v); });
  ta.addEventListener("keydown", e => { if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); form.requestSubmit(); } });
  ta.addEventListener("input", () => { ta.style.height = ""; ta.style.height = Math.min(ta.scrollHeight, 120) + "px"; });
  log.addEventListener("click", async e => {
    const b = e.target.closest("button"); if (!b) return;
    if (b.dataset.ask) return ask(b.dataset.ask);
    if (b.dataset.page) { go(b.dataset.page); if (matchMedia("(max-width:640px)").matches) openBox(false); return; }
    if (b.dataset.gp) {
      try { const d = await api("/api/pai/gp/" + b.dataset.gp); VIEWGP = d.gp; store.set("sp_last_gp", d.gp); go("panchayat"); if (matchMedia("(max-width:640px)").matches) openBox(false); }
      catch (err) { toast(err.message, true); }
    }
  });
  labels();
})();
