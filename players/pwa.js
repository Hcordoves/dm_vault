// Registers the player app's service worker (sw.js) and keeps the app current.
// Loaded by index.html and map.html.
(function () {
  if (!("serviceWorker" in navigator)) return;

  const loadedAt = Date.now();
  let hadController = !!navigator.serviceWorker.controller;
  let reloadPending = false;

  navigator.serviceWorker.register("sw.js", { scope: "./", updateViaCache: "none" })
    .then(function (reg) {
      // An installed app can stay open in the background for days. Each time
      // it comes back to the screen, check for a newer version.
      document.addEventListener("visibilitychange", function () {
        if (document.visibilityState !== "visible") return;
        if (reloadPending) { safeReload(); return; }
        reg.update().catch(function () {});
      });
    })
    .catch(function (e) { console.warn("Service worker not registered:", e); });

  // A new version has taken over. Pages are always fetched fresh when online,
  // so a page opened in the last minute is already the new one. An older page
  // reloads, unless someone is in the middle of typing a note: then it waits
  // until the app is next brought back to the screen.
  navigator.serviceWorker.addEventListener("controllerchange", function () {
    if (!hadController) { hadController = true; return; }   // first install
    if (Date.now() - loadedAt < 60000) return;
    safeReload();
  });

  function safeReload() {
    const draft = document.getElementById("note-text");
    if (draft && draft.value.trim()) { reloadPending = true; return; }
    location.reload();
  }
})();
