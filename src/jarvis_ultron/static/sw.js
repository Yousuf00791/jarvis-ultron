// JARVIS-Ultron Service Worker
// Provides offline command queue and asset caching for mobile PWA
const CACHE_NAME = 'jarvis-ultron-v1';
const OFFLINE_URL = '/';
const API_CACHE_NAME = 'jarvis-ultron-api-v1';

// Assets to cache on install
const PRECACHE_URLS = [
  '/',
  '/static/app.css',
  '/static/manifest.json',
];

self.addEventListener('install', (event) => {
  event.waitUntil(
    caches.open(CACHE_NAME)
      .then((cache) => cache.addAll(PRECACHE_URLS))
      .then(() => self.skipWaiting())
  );
});

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches.keys()
      .then((keys) => Promise.all(
        keys.filter((key) => key !== CACHE_NAME && key !== API_CACHE_NAME)
          .map((key) => caches.delete(key))
      ))
      .then(() => self.clients.claim())
  );
});

// Serve cached assets, fall back to network
self.addEventListener('fetch', (event) => {
  const url = new URL(event.request.url);

  // Cache API responses (GET only)
  if (url.pathname.startsWith('/api/') && event.request.method === 'GET') {
    event.respondWith(
      caches.open(API_CACHE_NAME)
        .then((cache) => cache.match(event.request))
        .then((cached) => {
          if (cached) return cached;
          return fetch(event.request)
            .then((response) => {
              if (response.ok) {
                cache.put(event.request, response.clone());
              }
              return response;
            })
            .catch(() => new Response(JSON.stringify({ error: 'offline' }), {
              status: 503,
              headers: { 'Content-Type': 'application/json' }
            }));
        })
    );
    return;
  }

  // For navigation requests, serve cached page or offline fallback
  if (event.request.mode === 'navigate') {
    event.respondWith(
      caches.match(event.request)
        .then((cached) => cached || caches.match(OFFLINE_URL))
        .catch(() => caches.match(OFFLINE_URL))
    );
    return;
  }

  // For other requests, try cache then network
  event.respondWith(
    caches.match(event.request)
      .then((cached) => cached || fetch(event.request))
  );
});

// Queue commands when offline and replay when back online
const commandQueue = [];

self.addEventListener('message', (event) => {
  if (event.data && event.data.type === 'QUEUE_COMMAND') {
    commandQueue.push({
      text: event.data.text,
      timestamp: event.data.timestamp,
      url: event.data.url || '/api/chat',
    });
    // Persist in IndexedDB-like storage (simple array for now)
    console.log('[SW] Command queued:', event.data.text);
  }

  if (event.data && event.data.type === 'FLUSH_QUEUE') {
    const queue = commandQueue.splice(0);
    queue.forEach((cmd) => {
      fetch(cmd.url, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ text: cmd.text }),
      }).catch((err) => {
        console.error('[SW] Failed to replay command:', cmd.text, err);
        commandQueue.unshift(cmd); // Put back at front
      });
    });
  }
});

// Listen for online event to flush queue
if (typeof self.addEventListener === 'function') {
  self.addEventListener('online', () => {
    const queue = commandQueue.splice(0);
    queue.forEach((cmd) => {
      fetch(cmd.url, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ text: cmd.text }),
      }).catch((err) => {
        console.error('[SW] Failed to replay command:', cmd.text, err);
        commandQueue.unshift(cmd);
      });
    });
    self.clients.matchAll().then((clients) => {
      clients.forEach((client) => {
        client.postMessage({ type: 'QUEUE_FLUSHED', count: queue.length });
      });
    });
  });
})
