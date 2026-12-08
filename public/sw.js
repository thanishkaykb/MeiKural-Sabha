// MeiKural Sabha service worker (built by build_frontend.py from frontend_src/sw.js; edit that file, not public/sw.js).
// Speed: the page and its scripts open from this device's cache at once and are refreshed in the background.
// Offline: pages and lists you opened before keep working without internet; changes you make offline are kept by the page
// (IndexedDB) and sent when the connection comes back. Health records (/api/hrm/), sign-in, the chat assistant and live
// attendance codes are never stored here.
const VERSION = "3f08a21b6f";
const SHELL = "msabha-shell-" + VERSION;  // the page, its scripts, icons (replaced on every new version)
const LANGS = "msabha-lang";              // language files (their address changes with their content)
const API = "msabha-api";                 // last copy of each list or page of data, for offline use
const FONTS = "msabha-fonts";             // Google fonts for the Indian scripts
const PRECACHE = ["/", "/manifest.webmanifest", "/icon.svg", "/icon-192.png", "/icon-512.png", "/i18n-base.js?v=d86ec8bb07", "/app.js?v=ed1fd648e6"];
const NO_CACHE_API = /^\/api\/(hrm\/|auth\/(?!me$)|chat|live-codes|checkin|ping|health$|reports\/|grievances\/[^/]+\/photo|photos\/)/;

self.addEventListener("install", e => {
  e.waitUntil(caches.open(SHELL).then(c => c.addAll(PRECACHE)).then(() => self.skipWaiting()));
});
self.addEventListener("activate", e => {
  e.waitUntil(caches.keys().then(ks => Promise.all(ks.filter(k => k.startsWith("msabha-shell-") && k !== SHELL || k.startsWith("meikural-sabha-")).map(k => caches.delete(k))))
    .then(() => self.clients.claim()));
});
self.addEventListener("message", e => {
  if (e.data === "clear-api") e.waitUntil(caches.delete(API));  // signed out: forget this account's data on this device
});

function put(cacheName, req, res) {
  if (res && (res.ok || res.type === "opaque")) { const copy = res.clone(); caches.open(cacheName).then(c => c.put(req, copy)).catch(() => {}); }
  return res;
}
// Cached copy now, fresh copy for next time (or the network when nothing is cached yet).
function staleWhileRevalidate(cacheName, req, key) {
  return caches.open(cacheName).then(c => c.match(key || req).then(hit => {
    const net = fetch(req).then(r => { if (r.ok) c.put(key || req, r.clone()).catch(() => {}); return r; });
    if (hit) { net.catch(() => {}); return hit; }
    return net;
  }));
}
function cacheFirst(cacheName, req) {
  return caches.match(req).then(hit => hit || fetch(req).then(r => put(cacheName, req, r)));
}
// Data: always ask the server first (it is live data); without internet, the last copy, marked as an offline copy.
function networkFirst(req) {
  return fetch(req).then(r => put(API, req, r)).catch(() => caches.open(API).then(c => c.match(req)).then(hit => {
    if (!hit) return new Response(JSON.stringify({ detail: "offline" }), { status: 503, headers: { "Content-Type": "application/json", "X-SP-Offline": "none" } });
    const h = new Headers(hit.headers); h.set("X-SP-Offline", hit.headers.get("date") || "1");
    return hit.blob().then(b => new Response(b, { status: hit.status, headers: h }));
  }));
}

self.addEventListener("fetch", e => {
  const req = e.request, url = new URL(req.url);
  if (req.method !== "GET") return;
  if (url.origin !== location.origin) {
    if (/^fonts\.(googleapis|gstatic)\.com$/.test(url.hostname)) e.respondWith(cacheFirst(FONTS, req));
    return;
  }
  const p = url.pathname;
  if (p === "/health-share" || p.startsWith("/ocr/")) return;
  if (p.startsWith("/api/")) {
    if (NO_CACHE_API.test(p) || req.headers.get("range")) return;
    e.respondWith(networkFirst(req));
    return;
  }
  if (req.mode === "navigate") {
    if (p === "/" || p === "/index.html") e.respondWith(staleWhileRevalidate(SHELL, req, "/").catch(() => caches.match("/")));
    else e.respondWith(fetch(req).catch(() => caches.match("/")));
    return;
  }
  if (/^\/i18n-[a-z]{2}\.js$/.test(p)) { e.respondWith(cacheFirst(LANGS, req)); return; }
  if (url.search.includes("v=")) { e.respondWith(cacheFirst(SHELL, req)); return; }  // app.js?v=, i18n-base.js?v=: never change
  e.respondWith(staleWhileRevalidate(SHELL, req).catch(() => caches.match(req)));
});

// Health ReportMate reminders: tapping a notification opens (or focuses) the right page.
self.addEventListener("notificationclick", e => {
  e.notification.close();
  const target = new URL((e.notification.data && e.notification.data.url) || "/#hrm", location.origin).href;
  e.waitUntil(self.clients.matchAll({ type: "window", includeUncontrolled: true }).then(list => {
    for (const c of list) if (c.url.startsWith(location.origin + "/")) { c.navigate(target).catch(() => {}); return c.focus(); }
    return self.clients.openWindow(target);
  }));
});
