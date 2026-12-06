/* Service worker — caches the app SHELL only (installable + fast load).
   It deliberately does NOT cache /api/* : the agent needs the local server +
   cloud models, so responses are always fetched live (no stale/offline answers). */
const CACHE = "mercy-shell-v10";
const SHELL = ["/", "/index.html", "/app.js", "/style.css", "/manifest.json", "/icon.svg"];

self.addEventListener("install", (e) => {
  e.waitUntil(caches.open(CACHE).then((c) => c.addAll(SHELL)).then(() => self.skipWaiting()));
});
self.addEventListener("activate", (e) => {
  e.waitUntil(caches.keys().then((keys) =>
    Promise.all(keys.filter((k) => k !== CACHE).map((k) => caches.delete(k)))).then(() => self.clients.claim()));
});
self.addEventListener("fetch", (e) => {
  const url = new URL(e.request.url);
  if (url.pathname.startsWith("/api/")) return;           // never cache live agent calls
  e.respondWith(
    caches.match(e.request).then((hit) => hit || fetch(e.request))
  );
});
