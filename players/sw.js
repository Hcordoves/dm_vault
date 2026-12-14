/* Service worker for the player app ("Tale of the Unnamed Heroes").
 *
 * What it does:
 *   - Pages (index.html, map.html): fresh from the network when online, saved
 *     copy when offline.
 *   - Data files (*.json): always fresh from the network when online (skipping
 *     the browser's 10-minute GitHub Pages cache), saved copy when offline.
 *   - Images and the fonts/scripts from CDNs: shown from the saved copy at once
 *     and refreshed in the background.
 *   - On install it saves the pages, every data file and every image the data
 *     files mention, so the whole wiki works offline after the first visit.
 *
 * VERSION is rewritten on every commit by scripts/stamp_sw_versions.py (run by
 * the git pre-commit hook). A new VERSION makes phones install this worker
 * again, refill a fresh cache and delete the old one.
 */
const VERSION = "0f086350ac8c";
const PREFIX = "unnamed-heroes-";
const CACHE = PREFIX + VERSION;

// Paths are relative to this file (players/).
const PRECACHE = [
  "index.html",
  "map.html",
  "manifest.webmanifest",
  "icons/icon-192.png",
  "icons/icon-512.png",
  "icons/maskable-192.png",
  "icons/maskable-512.png",
  "icons/apple-touch-icon.png",
  "icons/favicon-32.png",
  "images/banner.png",
  "../data/players/sessions.json",
  "../data/players/party.json",
  "../data/players/npcs.json",
  "../data/players/locations.json",
  "../data/players/factions.json",
  "../data/locations.json",        // the world map's pins
  "../Map%20of%20Faerun.jpeg",
];

// Libraries the pages load from CDNs; saved so the pages still work offline.
const CDN_PRECACHE = [
  "https://cdn.jsdelivr.net/npm/marked/marked.min.js",
  "https://www.gstatic.com/firebasejs/10.7.1/firebase-app-compat.js",
  "https://www.gstatic.com/firebasejs/10.7.1/firebase-database-compat.js",
  "https://www.gstatic.com/firebasejs/10.7.1/firebase-auth-compat.js",
  "https://cdnjs.cloudflare.com/ajax/libs/leaflet/1.9.4/leaflet.min.css",
  "https://cdnjs.cloudflare.com/ajax/libs/leaflet/1.9.4/leaflet.min.js",
  "https://fonts.googleapis.com/css2?family=Cinzel:wght@400;600;700&family=Crimson+Text:ital,wght@0,400;0,600;1,400&display=swap",
];
// Only GET requests to these hosts are cached. Everything else (Firebase notes,
// sign-in) goes straight to the network untouched.
const CDN_HOSTS = ["cdn.jsdelivr.net", "www.gstatic.com", "cdnjs.cloudflare.com",
                   "fonts.googleapis.com", "fonts.gstatic.com"];

const BASE = new URL("./", self.location).href;           // .../players/
const SITE = new URL("../", self.location).href;          // site root
const abs = (p) => new URL(p, BASE).href;

// Fetch past the browser's HTTP cache (revalidates with the server, so an
// unchanged file costs a tiny "not modified" reply).
const fresh = (url) => fetch(url, { cache: "no-cache" });
const cors = (url) => fetch(new Request(url, { mode: "cors", credentials: "omit" }));

self.addEventListener("install", (event) => {
  event.waitUntil((async () => {
    const cache = await caches.open(CACHE);
    // The pages and data must all arrive, or the install is retried later.
    await Promise.all(PRECACHE.map(async (p) => {
      const res = await fresh(abs(p));
      if (!res.ok) throw new Error(p + " " + res.status);
      await cache.put(abs(p), res);
    }));
    // CDN files and pictures: best effort, a missing one doesn't block the update.
    await Promise.allSettled(CDN_PRECACHE.map(async (u) => {
      const res = await cors(u);
      if (res.ok) await cache.put(u, res);
    }));
    await Promise.allSettled((await fontFiles(cache)).map(async (u) => {
      const res = await cors(u);
      if (res.ok) await cache.put(u, res);
    }));
    await Promise.allSettled((await imagesFromData(cache)).map(async (u) => {
      const res = await fresh(u);
      if (res.ok) await cache.put(u, res);
    }));
    await self.skipWaiting();
  })());
});

// The font files named in the saved Google Fonts stylesheet.
async function fontFiles(cache) {
  const css = await cache.match(CDN_PRECACHE.find((u) => u.includes("fonts.googleapis.com")));
  if (!css) return [];
  return [...(await css.text()).matchAll(/url\((https:\/\/fonts\.gstatic\.com\/[^)]+)\)/g)].map((m) => m[1]);
}

// Every portrait/image/background named in the player data files.
async function imagesFromData(cache) {
  const urls = new Set();
  for (const name of ["npcs", "locations", "factions"]) {
    const res = await cache.match(abs(`../data/players/${name}.json`));
    if (!res) continue;
    try {
      for (const item of await res.json()) {
        for (const k of ["portrait", "image", "background"]) {
          if (item && typeof item[k] === "string" && item[k]) urls.add(abs(item[k]));
        }
      }
    } catch (e) { /* bad JSON: skip */ }
  }
  return [...urls].filter((u) => u.startsWith(SITE));
}

self.addEventListener("activate", (event) => {
  event.waitUntil((async () => {
    for (const key of await caches.keys()) {
      if (key.startsWith(PREFIX) && key !== CACHE) await caches.delete(key);
    }
    await self.clients.claim();
  })());
});

self.addEventListener("message", (event) => {
  if (event.data === "version") event.source && event.source.postMessage({ version: VERSION });
});

self.addEventListener("fetch", (event) => {
  const req = event.request;
  if (req.method !== "GET") return;
  const url = new URL(req.url);

  if (url.origin === self.location.origin) {
    if (!req.url.startsWith(SITE)) return;
    if (req.mode === "navigate") { event.respondWith(networkFirst(req, pageKey(url))); return; }
    if (url.pathname.endsWith(".json")) { event.respondWith(networkFirst(req, url.origin + url.pathname)); return; }
    if (url.pathname.endsWith("/sw.js")) return;
    event.respondWith(cacheFirstRefresh(req, url.origin + url.pathname));
    return;
  }

  if (CDN_HOSTS.includes(url.hostname)) event.respondWith(cdn(req));
});

// index.html?section=npcs and players/ both use the saved index.html.
function pageKey(url) {
  let path = url.pathname;
  if (path.endsWith("/")) path += "index.html";
  return url.origin + path;
}

async function networkFirst(req, key) {
  const cache = await caches.open(CACHE);
  try {
    const res = await fetch(req.mode === "navigate" ? key : req.url, { cache: "no-cache" });
    if (res.ok) cache.put(key, res.clone());
    if (res.ok || !(await cache.match(key))) return res;
    throw new Error("HTTP " + res.status);
  } catch (e) {
    const saved = await cache.match(key);
    if (saved) return saved;
    if (req.mode === "navigate") {
      const home = await cache.match(abs("index.html"));
      if (home) return home;
    }
    return new Response("Offline, and this page hasn't been saved yet.",
      { status: 503, headers: { "Content-Type": "text/plain; charset=utf-8" } });
  }
}

async function cacheFirstRefresh(req, key) {
  const cache = await caches.open(CACHE);
  const saved = await cache.match(key);
  const update = fetch(req).then((res) => {
    if (res.ok && res.type === "basic") cache.put(key, res.clone());
    return res;
  });
  if (saved) { update.catch(() => {}); return saved; }
  return update.catch(() => new Response("", { status: 504 }));
}

async function cdn(req) {
  const cache = await caches.open(CACHE);
  const saved = await cache.match(req.url);
  const update = cors(req.url).then((res) => {
    if (res.ok) cache.put(req.url, res.clone());
    return res;
  }).catch(() => fetch(req));   // host without CORS: pass through, don't save
  if (saved) { update.catch(() => {}); return saved; }
  return update;
}
