// GitHub Pages can't send custom headers, and the game needs a cross-origin isolated page
// (for SharedArrayBuffer). This worker adds those headers to the site's own responses, and
// keeps a copy of everything so the game starts faster and works offline once it has loaded.
"use strict";
const CACHE = "cyberheist-v1";
const CDN = "https://cdn.jsdelivr.net/";

self.addEventListener("install", () => self.skipWaiting());
self.addEventListener("activate", (event) => event.waitUntil((async () => {
  for (const name of await caches.keys()) if (name !== CACHE) await caches.delete(name);
  await self.clients.claim();
})()));

function isolate(response) {
  if (response.status === 0) return response;
  const headers = new Headers(response.headers);
  headers.set("Cross-Origin-Opener-Policy", "same-origin");
  headers.set("Cross-Origin-Embedder-Policy", "require-corp");
  headers.set("Cross-Origin-Resource-Policy", "same-origin");
  return new Response(response.body, { status: response.status, statusText: response.statusText, headers });
}

// This site's files: always ask the network first (so an update is never mixed with old files),
// and fall back to the saved copy when offline.
async function own(request) {
  const fresh = request.mode === "navigate" ? request : new Request(request, { cache: "no-cache" });
  const cache = await caches.open(CACHE);
  try {
    const response = await fetch(fresh);
    if (response.ok && request.method === "GET") cache.put(request, response.clone());
    return isolate(response);
  } catch (err) {
    const saved = await cache.match(request, { ignoreSearch: request.mode === "navigate" });
    if (saved) return isolate(saved);
    throw err;
  }
}

// Pinned CDN files (Python, xterm) never change at a given URL, so the saved copy is used first.
async function pinned(request) {
  const cache = await caches.open(CACHE);
  const saved = await cache.match(request);
  if (saved) return saved;
  const response = await fetch(request);
  if (response.ok && response.type === "cors") cache.put(request, response.clone());
  return response;
}

self.addEventListener("fetch", (event) => {
  const request = event.request;
  if (request.method !== "GET") return;
  if (request.cache === "only-if-cached" && request.mode !== "same-origin") return;
  const url = new URL(request.url);
  if (url.origin === self.location.origin) event.respondWith(own(request));
  else if (request.url.startsWith(CDN) && request.mode === "cors") event.respondWith(pinned(request));
});
