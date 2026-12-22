// GitHub Pages can't send custom headers, and the game needs a cross-origin isolated page
// (for SharedArrayBuffer). This worker adds the two headers to this site's own responses.
"use strict";
self.addEventListener("install", () => self.skipWaiting());
self.addEventListener("activate", (event) => event.waitUntil(self.clients.claim()));
self.addEventListener("fetch", (event) => {
  const request = event.request;
  if (request.cache === "only-if-cached" && request.mode !== "same-origin") return;
  if (new URL(request.url).origin !== self.location.origin) return;
  // Revalidate every time, so after an update the page and the worker never mix versions.
  const fresh = request.mode === "navigate" ? request : new Request(request, { cache: "no-cache" });
  event.respondWith(fetch(fresh).then((response) => {
    if (response.status === 0) return response;
    const headers = new Headers(response.headers);
    headers.set("Cross-Origin-Opener-Policy", "same-origin");
    headers.set("Cross-Origin-Embedder-Policy", "require-corp");
    headers.set("Cross-Origin-Resource-Policy", "same-origin");
    return new Response(response.body, { status: response.status, statusText: response.statusText, headers });
  }));
});
