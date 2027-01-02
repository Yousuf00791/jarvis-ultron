// JARVIS-Ultron Service Worker
// Scope: / (served from /sw.js so it can control the page and static assets).
// Strategy:
//   - /api/*            : never intercepted. Live state stays live; a dead
//                         backend surfaces as a real network error so the HUD
//                         shows LINK LOST instead of stale cached telemetry.
//   - navigations       : network-first, cached shell "/" as the offline fallback.
//   - /static/* assets  : cache-first with background refresh (stale-while-revalidate).
//   - offline commands  : queued in IndexedDB and replayed when back online.
const CACHE_NAME = 'jarvis-ultron-v2';
const LEGACY_CACHES = ['jarvis-ultron-v1', 'jarvis-ultron-api-v1'];
const OFFLINE_URL = '/';

// Assets to precache on install (each is best-effort: one miss must not
// abort the whole install and leave the app without a worker).
const PRECACHE_URLS = [
  '/',
  '/static/app.css',
  '/static/hud.js',
  '/static/manifest.json',
];

self.addEventListener('install', (event) => {
  event.waitUntil(
    caches.open(CACHE_NAME)
      .then((cache) => Promise.all(
        PRECACHE_URLS.map((url) => cache.add(new Request(url, { cache: 'reload' })).catch(() => null))
      ))
      .then(() => self.skipWaiting())
  );
});

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches.keys()
      .then((keys) => Promise.all(
        keys.filter((key) => key !== CACHE_NAME &&
          (LEGACY_CACHES.includes(key) || key.startsWith('jarvis-ultron')))
          .map((key) => caches.delete(key))
      ))
      // Drop every non-precached /static/* entry left by older workers. The
      // old cache-first strategy kept stale hud.js/app.css forever; install
      // re-precaches the shell with cache:'reload', and everything else is
      // refetched from the network on demand (then refreshed via SWR).
      .then(() => caches.open(CACHE_NAME))
      .then((cache) => cache.keys().then((requests) => Promise.all(
        requests
          .filter((request) => {
            let path;
            try { path = new URL(request.url).pathname; } catch (e) { return false; }
            return path.startsWith('/static/') && !PRECACHE_URLS.includes(path);
          })
          .map((request) => cache.delete(request))
      )))
      .then(() => self.clients.claim())
  );
});

function isCacheable(response) {
  return response && response.ok && response.status === 200 && response.type === 'basic';
}

// Network-first for navigations: always try to get the freshest HUD shell.
function handleNavigate(request) {
  return fetch(request)
    .then((response) => {
      if (isCacheable(response)) {
        const copy = response.clone();
        caches.open(CACHE_NAME).then((cache) => cache.put(OFFLINE_URL, copy)).catch(() => {});
      }
      return response;
    })
    .catch(() => caches.match(OFFLINE_URL).then((cached) => cached || new Response(
      '<!doctype html><meta charset="utf-8"><title>JARVIS-Ultron offline</title>' +
      '<body style="background:#05080f;color:#5ff2ff;font:14px monospace;padding:24px">' +
      'JARVIS-Ultron is offline. Reconnect to resume the live HUD.</body>',
      { status: 503, headers: { 'Content-Type': 'text/html; charset=utf-8' } }
    )));
}

// Cache-first for static assets with stale-while-revalidate: serve the cached
// copy immediately, then refresh it from the network in the background so an
// updated hud.js/app.css lands on the next load without a CACHE_NAME bump.
function handleStatic(request, event) {
  const refresh = fetch(request).then((response) => {
    if (isCacheable(response)) {
      const copy = response.clone();
      caches.open(CACHE_NAME).then((cache) => cache.put(request, copy)).catch(() => {});
    }
    return response;
  });
  return caches.match(request).then((cached) => {
    if (cached) {
      const update = refresh.catch(() => {});
      if (event && typeof event.waitUntil === 'function') event.waitUntil(update);
      return cached;
    }
    return refresh;
  });
}

self.addEventListener('fetch', (event) => {
  const request = event.request;
  if (request.method !== 'GET') return;
  let url;
  try { url = new URL(request.url); } catch (e) { return; }
  if (url.origin !== self.location.origin) return;
  // The API is never cached or intercepted: live state must stay live.
  if (url.pathname.startsWith('/api/')) return;
  // Never intercept the worker script itself.
  if (url.pathname === '/sw.js' || url.pathname === '/static/sw.js') return;

  if (request.mode === 'navigate') {
    event.respondWith(handleNavigate(request));
    return;
  }
  if (url.pathname.startsWith('/static/')) {
    event.respondWith(handleStatic(request, event));
    return;
  }
  // Anything else same-origin: network first, cache as fallback.
  event.respondWith(
    fetch(request)
      .then((response) => {
        if (isCacheable(response)) {
          const copy = response.clone();
          caches.open(CACHE_NAME).then((cache) => cache.put(request, copy)).catch(() => {});
        }
        return response;
      })
      .catch(() => caches.match(request))
  );
});

/* ---- Offline command queue (persisted in IndexedDB) ---- */
const QUEUE_DB = 'jarvis-ultron-queue';
const QUEUE_STORE = 'commands';
let memoryQueue = [];
let queueSeq = 0;

function openQueueDb() {
  return new Promise((resolve, reject) => {
    if (typeof indexedDB === 'undefined') { reject(new Error('no indexedDB')); return; }
    const req = indexedDB.open(QUEUE_DB, 1);
    req.onupgradeneeded = () => {
      const db = req.result;
      if (!db.objectStoreNames.contains(QUEUE_STORE)) {
        db.createObjectStore(QUEUE_STORE, { keyPath: 'id', autoIncrement: true });
      }
    };
    req.onsuccess = () => resolve(req.result);
    req.onerror = () => reject(req.error);
  });
}

function withStore(mode, fn) {
  return openQueueDb().then((db) => new Promise((resolve, reject) => {
    const tx = db.transaction(QUEUE_STORE, mode);
    const store = tx.objectStore(QUEUE_STORE);
    let result;
    try { result = fn(store); } catch (e) { db.close(); reject(e); return; }
    tx.oncomplete = () => { db.close(); resolve(result && result.__req ? result.__req.result : result); };
    tx.onerror = () => { db.close(); reject(tx.error); };
    tx.onabort = () => { db.close(); reject(tx.error || new Error('aborted')); };
  }));
}

function enqueueCommand(cmd) {
  const entry = {
    text: String(cmd.text || ''),
    timestamp: cmd.timestamp || Date.now(),
    url: cmd.url || '/api/chat',
  };
  return withStore('readwrite', (store) => ({ __req: store.add(entry) }))
    .catch(() => {
      memoryQueue.push({ id: 'mem-' + (++queueSeq), ...entry });
    });
}

function readQueue() {
  return withStore('readonly', (store) => ({ __req: store.getAll() }))
    .catch(() => memoryQueue.slice());
}

function removeQueued(id) {
  return withStore('readwrite', (store) => { store.delete(id); return null; })
    .catch(() => { memoryQueue = memoryQueue.filter((c) => c.id !== id); });
}

let flushing = false;

// Replay queued commands in order. A command is removed only after the server
// accepts it, so a mid-flush disconnect keeps the rest for the next attempt.
function flushQueue() {
  if (flushing) return Promise.resolve(0);
  flushing = true;
  let flushed = 0;
  return readQueue().then((queue) => {
    if (!queue || !queue.length) return 0;
    const ordered = queue.slice().sort((a, b) => (a.timestamp || 0) - (b.timestamp || 0));
    return ordered.reduce((chain, cmd) => chain.then(() =>
      fetch(cmd.url || '/api/chat', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ text: cmd.text }),
      }).then((res) => {
        if (!res.ok) return null;
        flushed += 1;
        return removeQueued(cmd.id);
      }).catch(() => null)
    ), Promise.resolve());
  }).then(() => {
    flushing = false;
    return flushed;
  }).catch(() => {
    flushing = false;
    return flushed;
  });
}

function notifyClients(count) {
  if (!count || !self.clients || typeof self.clients.matchAll !== 'function') return Promise.resolve();
  return self.clients.matchAll({ includeUncontrolled: false, type: 'window' }).then((clients) => {
    clients.forEach((client) => client.postMessage({ type: 'QUEUE_FLUSHED', count }));
  }).catch(() => {});
}

self.addEventListener('message', (event) => {
  const data = event.data || {};
  if (data.type === 'QUEUE_COMMAND') {
    event.waitUntil(enqueueCommand(data).catch(() => {}));
    return;
  }
  if (data.type === 'FLUSH_QUEUE') {
    event.waitUntil(flushQueue().then((count) => notifyClients(count)));
  }
});

// Back online: replay anything queued while offline.
self.addEventListener('online', () => {
  flushQueue().then((count) => notifyClients(count));
});
