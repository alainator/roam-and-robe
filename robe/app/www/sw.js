// The wardrobe without a connection. This file keeps the page itself and the pictures; the data (closet, picks, looks) and the changes that wait are the page's own job (index.html).
// The page: from the network; the saved one only when the whole page isn't here soon enough, there's no access from here (403) or a server error. Pictures never change under their name: the saved one first.
// What can't be saved (a full disk) just isn't: online everything works as it would without this file. A new version of it takes over at once, a new page is there at the next opening.
const PAGE = 'robe-page-1', PHOTOS = 'robe-photos', LOOKS = 'robe-looks', OURS = [PAGE, 'robe-data', PHOTOS, LOOKS];   // the same names as in index.html
const saved = async (name, url) => { try { return await (await caches.open(name)).match(url, {ignoreVary: true}); } catch {} };
const app = r => r.ok && r.type === 'basic' && !r.redirected && r.headers.has('X-App');   // our page, not a login page in its place

self.addEventListener('install', e => { self.skipWaiting(); e.waitUntil((async () => {
  const c = await caches.open(PAGE); for (const u of ['/', '/icon.svg']) { const r = await fetch(u, {redirect: 'manual', cache: 'no-store'}); if (u === '/' ? app(r) : r.ok) await c.put(u, r); } })().catch(() => {})); });
self.addEventListener('activate', e => e.waitUntil((async () => { for (const k of await caches.keys()) if (!OURS.includes(k)) await caches.delete(k); })().catch(() => {}).then(() => self.clients.claim())));

self.addEventListener('fetch', e => {
  const r = e.request, u = new URL(r.url), p = u.pathname; if (r.method !== 'GET' || u.origin !== location.origin) return;
  if (r.mode === 'navigate') { if (p === '/') e.respondWith(page(e)); else if (p === '/share') e.respondWith(shared()); }   // (/signin stays the network's: the way to the login)
  else if (p.startsWith('/img/') || p.startsWith('/book/')) e.respondWith(picture(e, PHOTOS)); else if (p.startsWith('/looks/')) e.respondWith(picture(e, LOOKS)); else if (p === '/icon.svg' || p.startsWith('/icons/')) e.respondWith(picture(e, PAGE));
});
async function page(e){
  let copy; const have = saved(PAGE, '/'), net = fetch(e.request).then(async r => { if (app(r)) { copy = r.clone(); if (await have) await r.clone().arrayBuffer(); } return r; }), old = await have;   // (all of it: one that breaks off or stops half way is no page)
  e.waitUntil(net.then(async () => { if (copy) await (await caches.open(PAGE)).put('/', copy); }).catch(() => {}));   // also when it comes too late for this time
  try {
    const r = await (old ? Promise.race([net, new Promise((_, no) => setTimeout(no, 3000))]) : net);
    if (r.ok || r.type === 'opaqueredirect' || r.redirected || r.status === 401 || !old) return r;   // a redirect is the login: always passed on (in here it has no status, only this type)
  } catch { if (!old) return Response.error(); }
  return old;
}
// Something shared into the app: the page reads it from its address, which never leaves the phone
async function shared(){ return await saved(PAGE, '/') || fetch('/', {redirect: 'manual'}); }
async function picture(e, name){
  const url = e.request.url, old = await saved(name, url), net = async () => {
    const r = await fetch(e.request), copy = r.ok && r.type === 'basic' && !r.redirected && /^image\//.test(r.headers.get('Content-Type')) && r.clone();
    if (copy) e.waitUntil(caches.open(name).then(c => c.put(url, copy)).catch(() => {})); return r; };
  if (old && name === PAGE) e.waitUntil(net().catch(() => {}));   // (an icon may be redrawn: the new one is there the next time)
  return old || net();
}

// Background Sync: the connection is back while the app is closed, so the changes that wait are sent from here, in their order. The server does each one once (X-Once), whoever sends it.
// What it refuses stays for the page, which tells them; signed out: too. When this fails, the browser comes back to it some minutes later
const idb = (mode, fn) => new Promise((ok, no) => { const r = indexedDB.open('robe', 1); r.onupgradeneeded = () => r.result.createObjectStore('waiting', {keyPath: 'n', autoIncrement: true}); r.onerror = () => no(r.error);
  r.onsuccess = () => { const d = r.result, t = d.transaction('waiting', mode), q = fn(t.objectStore('waiting')); t.oncomplete = () => { d.close(); ok(q.result); }; t.onabort = () => { d.close(); no(t.error); }; }; });
const row = (x, to) => idb('readwrite', s => { const q = s.get(x.n); q.onsuccess = () => { if (q.result && q.result.key === x.key) to ? s.put({...q.result, ...to}) : s.delete(x.n); }; return q; });   // changes or removes it, if it's still the same one
self.addEventListener('sync', e => { if (e.tag === 'send') e.waitUntil(send()); });
async function send(){
  const list = await idb('readonly', s => s.getAll()); if (!list.length) return;
  if ((await self.clients.matchAll({type: 'window'})).some(w => w.visibilityState === 'visible')) throw new Error('the page does it');   // (and if it can't, it's tried again from here)
  for (const x of list) {
    if (x.id && list.some(y => y.n > x.n && JSON.stringify([y.path, y.body]).includes(x.id))) return;   // (a new piece the next changes are about: the page knows how)
    const is = await row(x, {tried: 1}); if (!is || is.key !== x.key) continue;   // (from now on it may have arrived, whatever comes back. Or they've just taken it back)
    const r = await fetch(x.path, {method: x.method, body: JSON.stringify(x.body), headers: {'Content-Type': 'application/json', 'X-Page': '2', 'X-Once': x.key, 'X-Waited': '1', ...(x.undoes ? {'X-Undoes': x.undoes} : {})}, redirect: 'manual', signal: AbortSignal.timeout(20000)});   // (no connection: it fails here)
    if (r.type === 'opaqueredirect' || r.status === 401) return;
    let j = null; const text = await r.text(); try { j = JSON.parse(text); } catch {}
    if (!j || r.status >= 500) throw new Error('no answer'); if (r.ok) { await keep(text); await row(x); }   // (a problem of the server: later, and in this order)
  }
}
// The answer is the data with that change in it: the app opens with it when there's no connection again by then. Kept the way keep() in index.html does it
async function keep(text){ try { const d = new Date(); await (await caches.open('robe-data')).put('/api/state', new Response(text, {headers: {'Content-Type': 'application/json', 'X-Saved-At': d.toISOString(), 'X-Day': d.toLocaleDateString('en-CA')}})); } catch {} }
