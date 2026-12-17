// 아주 단순한 서비스 워커 (앱 셸 캐시 — 데이터는 네트워크 우선)
const CACHE = "sox-shell-v1";
const SHELL = ["./", "./index.html", "./manifest.json", "./icon-192.png", "./icon-512.png"];

self.addEventListener("install", (e) => {
  e.waitUntil(caches.open(CACHE).then((c) => c.addAll(SHELL)).catch(() => {}));
  self.skipWaiting();
});

self.addEventListener("activate", (e) => {
  e.waitUntil(
    caches.keys().then((keys) => Promise.all(keys.filter((k) => k !== CACHE).map((k) => caches.delete(k))))
  );
  self.clients.claim();
});

self.addEventListener("fetch", (e) => {
  const url = new URL(e.request.url);
  // latest.json / report.txt / memory.md 는 항상 최신 (네트워크 우선)
  if (url.pathname.endsWith("latest.json") || url.pathname.endsWith("report.txt") || url.pathname.endsWith("memory.md")) {
    e.respondWith(fetch(e.request).catch(() => caches.match(e.request)));
    return;
  }
  // 그 외(앱 셸)는 캐시 우선
  e.respondWith(caches.match(e.request).then((r) => r || fetch(e.request)));
});
