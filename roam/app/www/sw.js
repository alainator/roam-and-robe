// Travel planner without a connection: keeps the page itself, so the app opens on a plane or abroad. Network first; the saved page only when there's no answer
// in time, no access from here (403) or a server error. The data is the page's own job (keep() in index.html): it puts the last state, the country list and the
// safety pages into the same cache. Nothing in here may keep the app from opening: a full disk only means that there's no copy.
const CACHE = 'roam-offline-v2', PICS = 'roam-pictures', FILES = 'roam-files';   // the same names as in index.html, which puts in the pictures and tickets of the trips ahead
const quiet = () => {};
self.addEventListener('install', e => { e.waitUntil(caches.open(CACHE).then(c => c.add('/')).catch(quiet)); self.skipWaiting(); });
self.addEventListener('activate', e => { e.waitUntil(caches.keys().then(ks => Promise.all(ks.filter(k => ![CACHE, PICS, FILES].includes(k)).map(k => caches.delete(k)))).catch(quiet).then(() => self.clients.claim())); });
const timeout = (p, ms) => Promise.race([p, new Promise((_, rej) => setTimeout(() => rej(new Error('timeout')), ms))]);
const save = async (c, key, res) => { try { await c.put(key, res); } catch {} };
const is = (res, type) => res.ok && !res.redirected && (res.headers.get('content-type') || '').includes(type);
self.addEventListener('fetch', e => {
  const r = e.request, u = new URL(r.url);
  if (u.origin !== location.origin) return;
  if (r.mode === 'navigate' && u.pathname === '/') e.respondWith(page(e, r, u));
  else if (/^\/(icon\.svg$|icons\/(?!shot))/.test(u.pathname)) e.respondWith(picture(e, r));
  else if (u.pathname === '/world.json') e.respondWith(picture(e, r, 'json'));
  else if (/^\/pic\/[\w.]+$/.test(u.pathname)) e.respondWith(always(e, r, PICS));
  else if (/^\/file\/[\w.]+$/.test(u.pathname)) e.respondWith(always(e, r, FILES));
});
async function page(e, r, u){
  const c = await caches.open(CACHE).catch(() => null), old = async () => c && c.match('/').catch(quiet);
  // What was shared into the app is behind the "?". It stays on the device: kept for the page (they may have to sign in first), and the server is only asked for the page.
  // (Only the names of the manifest's share_target. The login may come back with something of its own behind the "?": that has to get through)
  const keys = [...u.searchParams.keys()], shared = keys.length > 0 && keys.every(k => ['title', 'text', 'url'].includes(k)); if (shared) await save(c, '/shared', new Response(JSON.stringify(u.search)));
  const got = fetch(shared ? new Request('/', {redirect: 'manual', credentials: 'same-origin', headers: {Accept: 'text/html'}}) : r);
  const net = got.then(async res => { if (is(res, 'text/html')) { await res.clone().arrayBuffer(); e.waitUntil(save(c, '/', res.clone())); } return res; });   // all of it: the beginning of a page is only dead buttons. Kept for the next time also when it comes too late for this one
  e.waitUntil(net.catch(quiet));
  try {
    if (navigator.onLine === false && await old()) return await old();
    const res = await timeout(net, 3000);
    if (res.type === 'opaqueredirect' || res.redirected || res.status === 401) return res;   // the sign-in page: let them get there. In here a redirect has no status, only this type
    return is(res, 'text/html') ? res : (await old()) || res;
  } catch { return (await old()) || got.catch(() => Response.error()); }   // (no copy yet: then as it comes in)
}
async function always(e, r, name){   // photos and tickets: an address never changes what it shows, so the saved one is right for ever. A ticket is only put in by the page: it knows the trip, and when it can go
  const c = await caches.open(name).catch(() => null), hit = c && await c.match(new URL(r.url).pathname).catch(quiet); if (hit) return hit;
  const res = await fetch(r); if (name === PICS && is(res, 'image/')) e.waitUntil(save(c, new URL(r.url).pathname, res.clone())); return res;
}
async function picture(e, r, type = 'image/'){   // the saved one at once; and a look whether there's a newer one, for the next time
  const c = await caches.open(PICS).catch(() => null), hit = c && await c.match(r).catch(quiet);
  const net = fetch(r).then(res => { if (is(res, type)) e.waitUntil(save(c, r, res.clone())); return res; });
  if (hit) e.waitUntil(net.catch(quiet));
  return hit || net;
}

// The app isn't open and there's a connection again (Background Sync, where the browser has it): send what waits. The page puts it into /outbox (letter() in index.html) and reads in /sent
// what became of it. A change that's sent twice does no harm: the server refuses doubles. Not from here: notes (the page compares them with the server's first) and what belongs to something that has no number yet.
self.addEventListener('sync', e => { if (e.tag === 'outbox') e.waitUntil(deliver()); });
async function deliver(){
  if ((await self.clients.matchAll({type: 'window', includeUncontrolled: true})).some(w => w.visibilityState === 'visible')) return;   // the page does it itself
  const c = await caches.open(CACHE), read = async (key, none) => { const r = await c.match(key); return r ? r.json() : none; };
  const put = (key, text, tag = '') => c.put(key, new Response(text, {headers: {'Content-Type': 'application/json', 'X-Saved-At': new Date().toISOString(), 'X-Tag': tag}}));
  const l = await read('/outbox', {sets: [], out: [], ticks: {}}), sent = await read('/sent', []);
  for (const x of [...l.sets, ...l.out.filter(x => !x.was && !x.path.includes('/new-'))]) {
    const r = await fetch(x.path, {method: x.method, redirect: 'manual', headers: {'Content-Type': 'application/json', 'X-Page': '2'}, body: x.body && JSON.stringify(x.body)});
    const text = await r.text(); let j = null; try { j = JSON.parse(text); } catch {}
    const no = (r.status === 400 || r.status === 404) && j && j.error;
    if (!no && !(r.ok && j)) throw new Error('later');   // signed out, no access, a server error: the browser tries again, and the page does when they open it
    if (!no) await put('/api/state', text, r.headers.get('ETag') || '');
    sent.push({...x, no: no || '', gone: r.status === 404}); await put('/sent', JSON.stringify(sent));
    l.sets = l.sets.filter(y => y !== x); l.out = l.out.filter(y => y !== x); for (const k in x.ticks) delete l.ticks[k]; await put('/outbox', JSON.stringify(l));
  }
}
