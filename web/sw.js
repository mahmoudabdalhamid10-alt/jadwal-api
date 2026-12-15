/* Keeps the whole reader on the device: the page, the rules, the OCR engine and the language data.
   After the first visit there is nothing left to download, so it works with the network off. */
var CACHE = "jadwal-v1";

var ASSETS = [
  "./",
  "index.html",
  "app.js",
  "parse.js",
  "manifest.webmanifest",
  "icon-192.png",
  "icon-512.png",
  "vendor/tesseract.min.js",
  "vendor/worker.min.js",
  "vendor/tesseract-core-simd-lstm.wasm.js",
  "vendor/tesseract-core-lstm.wasm.js",
  "vendor/eng.traineddata.gz",
  "vendor/ara.traineddata.gz"
];

self.addEventListener("install", function (event) {
  event.waitUntil(
    caches.open(CACHE).then(function (cache) {
      var done = 0;
      function report() {
        done += 1;
        return self.clients.matchAll({ includeUncontrolled: true }).then(function (clients) {
          clients.forEach(function (client) {
            client.postMessage({ type: "precache", done: done, total: ASSETS.length });
          });
        });
      }
      return ASSETS.reduce(function (chain, url) {
        return chain.then(function () {
          return fetch(url, { cache: "reload" })
            .then(function (response) {
              if (response && response.ok) return cache.put(url, response);
            })
            .catch(function () { /* a missing file must not break the install */ })
            .then(report);
        });
      }, Promise.resolve());
    }).then(function () { return self.skipWaiting(); })
  );
});

self.addEventListener("activate", function (event) {
  event.waitUntil(
    caches.keys().then(function (names) {
      return Promise.all(names.filter(function (name) { return name !== CACHE; })
        .map(function (name) { return caches.delete(name); }));
    }).then(function () { return self.clients.claim(); })
  );
});

self.addEventListener("fetch", function (event) {
  var request = event.request;
  if (request.method !== "GET") return;

  var url = new URL(request.url);
  if (url.origin !== self.location.origin) return;

  event.respondWith(
    caches.match(request, { ignoreSearch: true }).then(function (hit) {
      if (hit) return hit;
      return fetch(request).then(function (response) {
        if (response && response.ok && response.type === "basic") {
          var copy = response.clone();
          caches.open(CACHE).then(function (cache) { cache.put(request, copy); });
        }
        return response;
      }).catch(function () {
        if (request.mode === "navigate") return caches.match("index.html");
        return new Response("", { status: 504, statusText: "offline" });
      });
    })
  );
});
