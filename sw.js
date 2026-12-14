/* Service worker for the DM app ("KOL DM Vault", the root index.html).
 *
 *   - The page itself, its manifest and icons are saved on install.
 *   - Monster, spell and other data files are NOT saved up front (monsters.json
 *     alone is 6 MB). Each one is saved the first time the DM page opens it,
 *     always fetched fresh when online, and the saved copy is used offline.
 *   - The player app (players/) has its own service worker and is left alone.
 *
 * VERSION is rewritten on every commit by scripts/stamp_sw_versions.py (run by
 * the git pre-commit hook), which swaps in a fresh copy of the page.
 */
const VERSION = "489bd2a3a9ec";
const PREFIX = "kol-dm-";
const SHELL = PREFIX + "shell-" + VERSION;
const DATA = PREFIX + "data";        // filled as data files get used; kept across versions

const PRECACHE = [
  "index.html",
  "manifest.webmanifest",
  "icons/icon-192.png",
  "icons/icon-512.png",
  "icons/maskable-192.png",
  "icons/maskable-512.png",
  "icons/apple-touch-icon.png",
  "icons/favicon-32.png",
  "SVGs/dragon-mode-standard.svg",
];
const CDN_PRECACHE = [
  "https://cdnjs.cloudflare.com/ajax/libs/marked/9.1.6/marked.min.js",
];
const CDN_HOSTS = ["cdnjs.cloudflare.com", "fonts.googleapis.com", "fonts.gstatic.com"];

const SITE = new URL("./", self.location).href;
const PLAYERS = SITE + "players/";
const abs = (p) => new URL(p, SITE).href;
const cors = (url) => fetch(new Request(url, { mode: "cors", credentials: "omit" }));

self.addEventListener("install", (event) => {
  event.waitUntil((async () => {
    const cache = await caches.open(SHELL);
    await Promise.all(PRECACHE.map(async (p) => {
      const res = await fetch(abs(p), { cache: "no-cache" });
      if (!res.ok) throw new Error(p + " " + res.status);
      await cache.put(abs(p), res);
    }));
    await Promise.allSettled(CDN_PRECACHE.map(async (u) => {
      const res = await cors(u);
      if (res.ok) await cache.put(u, res);
    }));
    await self.skipWaiting();
  })());
});

self.addEventListener("activate", (event) => {
  event.waitUntil((async () => {
    for (const key of await caches.keys()) {
      if (key.startsWith(PREFIX) && key !== SHELL && key !== DATA) await caches.delete(key);
    }
    await self.clients.claim();
  })());
});

self.addEventListener("fetch", (event) => {
  const req = event.request;
  if (req.method !== "GET") return;
  const url = new URL(req.url);

  // The player app's pages and anything they load belong to the player worker.
  if (req.url.startsWith(PLAYERS) || (req.referrer && req.referrer.startsWith(PLAYERS))) return;

  if (url.origin === self.location.origin) {
    if (!req.url.startsWith(SITE) || url.pathname.endsWith("/sw.js")) return;
    if (req.mode === "navigate") {
      // Other root pages (map.html redirect) just go to the network.
      if (url.href.split(/[?#]/)[0] !== SITE && !url.pathname.endsWith("/index.html")) return;
      event.respondWith(networkFirst(abs("index.html"), SHELL, true));
      return;
    }
    if (url.pathname.endsWith(".json")) {
      event.respondWith(networkFirst(url.origin + url.pathname, DATA, false));
      return;
    }
    event.respondWith(savedThenRefresh(req, url.origin + url.pathname, SHELL));
    return;
  }

  if (CDN_HOSTS.includes(url.hostname)) event.respondWith(cdn(req));
});

async function networkFirst(key, cacheName, isPage) {
  const cache = await caches.open(cacheName);
  try {
    const res = await fetch(key, { cache: "no-cache" });
    if (res.ok) {
      cache.put(key, res.clone());
      return res;
    }
    return (await cache.match(key)) || res;
  } catch (e) {
    const saved = await cache.match(key);
    if (saved) return saved;
    return new Response(isPage ? "Offline, and the DM Vault hasn't been saved yet." : "[]", {
      status: 503,
      headers: { "Content-Type": isPage ? "text/plain; charset=utf-8" : "application/json" },
    });
  }
}

async function savedThenRefresh(req, key, cacheName) {
  const cache = await caches.open(cacheName);
  const saved = await cache.match(key);
  const update = fetch(req).then((res) => {
    if (res.ok && res.type === "basic") cache.put(key, res.clone());
    return res;
  });
  if (saved) { update.catch(() => {}); return saved; }
  return update.catch(() => new Response("", { status: 504 }));
}

async function cdn(req) {
  const cache = await caches.open(SHELL);
  const saved = await cache.match(req.url);
  const update = cors(req.url).then((res) => {
    if (res.ok) cache.put(req.url, res.clone());
    return res;
  }).catch(() => fetch(req));
  if (saved) { update.catch(() => {}); return saved; }
  return update;
}
