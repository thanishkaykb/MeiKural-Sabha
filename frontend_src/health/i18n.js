/* Built-in translations for every language. The server serves one pack per language at /api/pack/<lang>:
   a map { English text: translated text }. English text may have {0} {1} placeholders (templates).
   Everything on screen that is not already translated is translated here, in the browser, with no internet.
   (The same matching rules are in backend/i18n/engine.py.) */
const TX = { lang: "en", map: null, exact: new Map(), lower: new Map(), templates: [] };
const TX_NOLETTER = /^[^A-Za-z]*$/;
const TX_NOISE = /\b(am|pm)\b/gi;
const TX_SENT = /(?<=[.!?])\s+(?=[A-Z0-9“"'‘(])/;
const TX_SIDES = ["on the right side", "on the left side", "on both sides"];
const TX_MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
const TX_DAYS = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];
const escRx = (s) => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");

function txLoad(map) {
  TX.map = map && Object.keys(map).length ? map : null;
  TX.exact = new Map(); TX.lower = new Map(); TX.templates = [];
  if (!TX.map) return;
  for (const [en, tl] of Object.entries(TX.map)) {
    if (!tl) continue;
    if (/\{\d\}/.test(en)) {
      const parts = en.split(/\{(\d)\}/);                       // literal, idx, literal, idx, ...
      const rx = parts.map((p, i) => (i % 2 === 0 ? escRx(p) : "(.+?)")).join("");
      const order = parts.filter((_, i) => i % 2 === 1).map(Number);
      const lit = parts.filter((_, i) => i % 2 === 0).join("").length;
      TX.templates.push({ lit, rx: new RegExp("^" + rx + "$", "s"), order, tl });
    } else {
      TX.exact.set(en, tl);
      const k = en.charAt(0).toLowerCase() + en.slice(1);
      if (!TX.lower.has(k)) TX.lower.set(k, tl);
    }
  }
  TX.templates.sort((a, b) => b.lit - a.lit);
}

const txExact = (s) => TX.exact.get(s) || TX.lower.get(s.charAt(0).toLowerCase() + s.slice(1));
function txTemplate(s, depth) {
  for (const t of TX.templates) {
    const m = t.rx.exec(s);
    if (!m) continue;
    const caps = m.slice(1);
    if (caps.some((g) => g.split(TX_SENT).length > 1)) continue;
    if (t.lit < 8 && t.rx.source.startsWith("^(.+?)") && caps.some((g) => g.includes(", ") || g.includes("; "))) continue;
    const vals = {};
    t.order.forEach((idx, pos) => { vals[idx] = txWalk(m[pos + 1], depth + 1)[0]; });
    return t.tl.replace(/\{(\d)\}/g, (_, i) => vals[i] ?? "");
  }
  return null;
}
function txLabel(s, depth) {
  let sev = null, side = null, core = s;
  const m = /^(mild|moderate|severe)\s+(.*)$/i.exec(core);
  if (m) { sev = m[1].toLowerCase(); core = m[2]; }
  for (const sd of TX_SIDES) if (core.endsWith(" " + sd)) { side = sd; core = core.slice(0, -sd.length - 1); break; }
  if (!sev && !side) return null;
  const base = txExact(core) || txTemplate(core, depth);
  if (!base) return null;
  return `${base} (${[sev, side].filter(Boolean).map((x) => txExact(x) || x).join(", ")})`;
}
function txDate(s) {
  const m = new RegExp(`^(\\d{1,2}) (${TX_MONTHS.join("|")}) (\\d{4})$`).exec(s);
  if (!m) return null;
  const mon = txExact(m[2]);
  return mon ? `${m[1]} ${mon} ${m[3]}` : null;
}
function txAtom(s, depth) {
  const r = txExact(s) || txTemplate(s, depth) || txLabel(s, depth) || txDate(s);
  if (r) return r;
  const m = /^(the|a|an|both)\s+(.+)$/i.exec(s);
  return m ? (txExact(m[2]) || txTemplate(m[2], depth)) : null;
}
function txLabelBody(s, depth) {
  const i = s.indexOf(": ");
  if (i < 0) return null;
  const l = txAtom(s.slice(0, i), depth);
  if (!l) return null;
  const [r, known] = txWalk(s.slice(i + 2), depth + 1);
  return known ? `${l}: ${r}` : null;
}
function txSentences(s, depth) {
  const raw = s.split(TX_SENT), sents = [];
  for (const piece of raw) {                                   // do not split after Dr. Mr. etc.
    if (sents.length && /\b(Dr|Mr|Mrs|Ms|vs|approx)\.$/.test(sents[sents.length - 1])) sents[sents.length - 1] += " " + piece;
    else sents.push(piece);
  }
  if (sents.length < 2) return null;
  const n = sents.length, best = new Array(n + 1).fill(null);
  best[0] = [0, []];
  for (let i = 0; i < n; i++) {
    if (!best[i]) continue;
    for (let j = i + 1; j <= n; j++) {
      const span = sents.slice(i, j).join(" ");
      let piece = txAtom(span, depth) || txLabelBody(span, depth), cost = 1, known = true;
      if (piece == null) { if (j !== i + 1) continue; piece = span; cost = 1.5; known = false; }
      const cand = [best[i][0] + cost, best[i][1].concat([[piece, known]])];
      if (!best[j] || cand[0] < best[j][0]) best[j] = cand;
    }
  }
  const pieces = best[n][1];
  return [pieces.map((p) => p[0]).join(" "), pieces.every((p) => p[1])];
}
function txLists(s, depth) {
  for (const sep of ["; ", ", ", " · ", " — ", " / "]) {
    if (!s.includes(sep)) continue;
    const parts = s.split(sep), res = parts.map((p) => txWalk(p, depth + 1));
    const ok = res.filter((r) => r[1]).length;
    const need = sep === " — " || sep === " · " ? 1 : Math.max(1, Math.floor(parts.length / 2) + (parts.length === 2 ? 1 : 0));
    if (ok >= need) return [res.map((r) => r[0]).join(sep), res.every((r) => r[1])];
  }
  return null;
}
function txWalk(text, depth = 0) {
  if (depth > 6) return [text, false];
  const stripped = text.trim();
  if (!stripped || TX_NOLETTER.test(stripped.replace(TX_NOISE, ""))) return [text, true];
  const lead = text.slice(0, text.length - text.trimStart().length), trail = text.slice(text.trimEnd().length);
  const s = stripped.replace(/\s+/g, " ");
  let r = txAtom(s, depth);
  if (r) return [lead + r + trail, true];
  const m = /^([^A-Za-z0-9]+)([\s\S]+)$/.exec(s);                // leading symbols such as "▲ ", "✓ ", "← "
  if (m) { const [res, known] = txWalk(m[2], depth + 1); if (known) return [lead + m[1] + res + trail, true]; }
  r = txLabelBody(s, depth);
  if (r) return [lead + r + trail, true];
  const ss = txSentences(s, depth);
  if (ss) return [lead + ss[0] + trail, ss[1]];
  const ll = txLists(s, depth);
  if (ll) return [lead + ll[0] + trail, ll[1]];
  return [text, false];
}
/* translate one piece of text (full sentence, label, message) */
const tx = (s) => (TX.map && typeof s === "string" && s ? txWalk(s)[0] : s);

/* t(): translate a literal used by the code itself */
const t = (s) => tx(s);

/* ---------- whole-page translation: every text node and placeholder, now and whenever the page changes ---------- */
const TX_SKIP = "script,style,pre,textarea,code,.mono-url,[data-notr],.src,#lang,.from";
const TX_ATTRS = ["placeholder", "aria-label", "title", "alt"];
const txSeen = new WeakMap();
function txElement(root) {
  if (!TX.map || !root) return;
  const walker = document.createTreeWalker(root, NodeFilter.SHOW_ELEMENT | NodeFilter.SHOW_TEXT);
  let n;
  const batch = [];
  while ((n = walker.nextNode())) batch.push(n);
  for (const node of batch) {
    if (node.nodeType === 3) {
      const p = node.parentElement;
      if (!p || p.closest(TX_SKIP) || p.closest("[data-txd]")) continue;
      const v = node.nodeValue;
      if (txSeen.get(node) === v || !/[A-Za-z]{2}/.test(v)) continue;
      const out = tx(v);
      txSeen.set(node, out);
      if (out !== v) node.nodeValue = out;
    } else if (node.nodeType === 1) {
      if (node.closest(TX_SKIP)) continue;
      if (node.hasAttribute("data-tx") && node.dataset.txd !== "1") {      // element that mixes text and tags
        const key = node.innerHTML.replace(/\s+/g, " ").trim();
        const [out, known] = txWalk(key);
        if (known || out !== key) node.innerHTML = out;
        node.dataset.txd = "1";
        continue;
      }
      for (const a of TX_ATTRS) {
        const v = node.getAttribute(a);
        const memo = node.__txa || (node.__txa = {});
        if (v && /[A-Za-z]{2}/.test(v) && memo[a] !== v) {
          const out = tx(v);
          memo[a] = out;
          if (out !== v) node.setAttribute(a, out);
        }
      }
    }
  }
}
let txTimer = null;
function txSchedule() {
  if (!TX.map || txTimer) return;
  txTimer = requestAnimationFrame(() => { txTimer = null; txElement(document.body); });
}
new MutationObserver(txSchedule).observe(document.documentElement, { childList: true, subtree: true, characterData: true, attributes: true, attributeFilter: ["placeholder", "aria-label", "title"] });

/* browser dialogs and the tab title */
const _confirm = window.confirm.bind(window), _prompt = window.prompt.bind(window);
window.confirm = (m) => _confirm(tx(m));
window.prompt = (m, d) => _prompt(tx(m), d);
const _titleDesc = Object.getOwnPropertyDescriptor(Document.prototype, "title");
Object.defineProperty(document, "title", {
  get() { return _titleDesc.get.call(document); },
  set(v) { _titleDesc.set.call(document, tx(String(v))); },
});

/* dates and times in the chosen language (own formatter: independent of what the browser's locale data has) */
const txMonth = (i) => tx(TX_MONTHS[i]);
const txDay = (i) => tx(TX_DAYS[i]);
function fmtDate(iso) {
  const d = new Date(iso + "T00:00:00");
  return `${d.getDate()} ${txMonth(d.getMonth())} ${d.getFullYear()}`;
}
function fmtClock(d) {
  const h = d.getHours(), m = String(d.getMinutes()).padStart(2, "0");
  return `${h % 12 || 12}:${m} ${h < 12 ? "AM" : "PM"}`;
}

async function loadUIText(lang) {
  document.documentElement.lang = lang;
  TX.lang = lang;
  if (lang === "en") { txLoad(null); return; }
  let map = null;
  try { map = await (await fetch(`/api/hrm/pack/${lang}`)).json(); } catch { /* keep English */ }
  txLoad(Object.assign({}, map || {}, (typeof HRM_EXTRA !== "undefined" && HRM_EXTRA[lang]) || {}));
  txSchedule();
}
