// What both pages share besides the look. The same block stands in both, after "// BASE": change it here, then there. Nothing in here knows either app.

// an icon out of icons.svg; what it means stands next to it as words, or in the button's aria-label
const icon = (name, cls = '') => `<svg class="i ${cls}" aria-hidden="true"><use href="#i-${name}"/></svg>`;

// two colors for a place without a photo, always the same for the same name
function shade(name) {
  let h = 0; for (const c of String(name || '')) h = (h * 31 + c.codePointAt(0)) % 360;
  return `linear-gradient(160deg,hsl(${h} 26% 62%),hsl(${(h + 40) % 360} 30% 36%))`;
}

// A sheet from below with this html in it; closes with the back button, a swipe down, Escape, a tap beside it or a button with data-close. The page behind can't be reached meanwhile.
// closed(value) is called once, with the data-close of the button ("" for every other way). Returns the dialog; its close() works too. A second one on top of it closes first.
// kind, for a computer: "menu" stands at the button that was pressed, "small" is one question, "form", "large" is for choosing, "side" stands at the right edge and a click beside it goes on to what lies there. Nothing: 560 px in the middle.
const SHEETS = []; let afterBack = null;
addEventListener('popstate', () => { const f = afterBack; afterBack = null; if (f) f(); else if (SHEETS.length) SHEETS[SHEETS.length - 1].close(); });
function sheet(html, closed = () => {}, label = '', kind = '') {
  const d = document.createElement('dialog'), n = SHEETS.push(d); let said = '', from = null, thru = null;
  d.className = 'sheet' + (kind && ' k-' + kind); if (label) d.setAttribute('aria-label', label); d.innerHTML = `<span class="grab"></span><button type="button" class="round x_" data-close aria-label="Close" title="Close">${icon('x')}</button>` + html; document.body.append(d);
  history.pushState({...history.state, sheet: n}, '');   // one step more, for the back button of the phone
  const done = () => { closed(said); const el = thru && !SHEETS.length && document.elementFromPoint(...thru), b = el && el.closest('a,button,summary'); if (b) b.click(); };
  d.addEventListener('close', () => {
    SHEETS.splice(SHEETS.indexOf(d), 1); d.remove();
    if ((history.state || {}).sheet === n) { afterBack = done; history.back(); } else done();   // (closed another way: that step goes again first)
  });
  d.addEventListener('click', e => { const b = e.target.closest('[data-close]'), r = d.getBoundingClientRect(), beside = e.target === d && (e.clientY < r.top || e.clientY > r.bottom || e.clientX < r.left || e.clientX > r.right); if (b) said = b.dataset.close; if (beside && kind === 'side' && DESK.matches) thru = [e.clientX, e.clientY]; if (b || beside) d.close(); });
  d.addEventListener('touchstart', e => { from = d.scrollTop <= 0 && e.touches.length === 1 && !e.target.closest('input,textarea,select,.chips') ? {x: e.touches[0].clientX, y: e.touches[0].clientY, t: e.timeStamp} : null; }, {passive: true});
  d.addEventListener('touchmove', e => {
    if (!from) return; const y = e.touches[0].clientY - from.y, x = Math.abs(e.touches[0].clientX - from.x);
    if (!from.on && (x > 12 && x > y || y < -8 || d.scrollTop > 0)) { from = null; return; }   // sideways or up: that's scrolling
    if (!from.on && y < 8) return;
    from.on = true; from.y1 = y; e.preventDefault(); d.style.transform = `translateY(${Math.max(0, y)}px)`;
  }, {passive: false});
  const up = e => { const f = from; from = null; if (f && f.on) { if (f.y1 > 110 || f.y1 / Math.max(1, e.timeStamp - f.t) > .5) d.close(); else d.style.transform = ''; } };
  d.addEventListener('touchend', up); d.addEventListener('touchcancel', up);
  d.showModal(); if (!d.querySelector('[autofocus]')) { d.tabIndex = -1; d.focus(); }   // (no keyboard jumps up by itself)
  if (kind === 'menu') atButton(d); else if (kind === 'side') atList(d);
  return d;
}

// ---- a computer: the wide window, menus at their button, and the keyboard
const DESK = typeof matchMedia === 'function' ? matchMedia('(min-width:1200px) and (min-device-height:500px)') : {matches: false};
let PRESSED = null;   // the button that was pressed last: a menu opens there
document.addEventListener('click', e => {
  const el = e.target.closest && e.target.closest('button,a,summary'), d = el && el.dataset; PRESSED = el && {el, keys: !e.detail, at: Date.now()}; if (!el) return;
  if (d.tomain !== undefined) { e.stopPropagation(); const m = document.querySelector('main>section:not([hidden])') || document.querySelector('main'); m.tabIndex = -1; m.focus(); }
  if (d.keys !== undefined) { e.stopPropagation(); keysSheet(); }
}, true);
function atButton(d){
  const by = PRESSED && Date.now() - PRESSED.at < 3000 ? PRESSED : null; if (!by) return;
  const put = d.put = () => {
    const r = by.el.isConnected && by.el.getBoundingClientRect(), ok = DESK.matches && r && r.width && r.bottom > 0 && r.top < innerHeight; d.classList.toggle('at', !!ok); Object.assign(d.style, {left: '', right: '', top: '', bottom: '', maxHeight: ''}); if (!ok) return;
    const w = d.offsetWidth, h = d.scrollHeight + 2, below = innerHeight - r.bottom - 20, above = r.top - 20, up = h > below && above > below, x = r.left + r.width / 2 > innerWidth / 2 ? r.right - w : r.left;
    Object.assign(d.style, {left: Math.max(12, Math.min(innerWidth - w - 12, x)) + 'px', right: 'auto', top: up ? 'auto' : Math.max(12, Math.min(r.bottom + 6, innerHeight - h - 12)) + 'px', bottom: up ? Math.max(12, innerHeight - r.top + 6) + 'px' : 'auto', maxHeight: (up ? above : innerHeight - 24) + 'px'});
  };
  put(); const f = by.keys && DESK.matches && [...d.querySelectorAll('.in :is(button:not([disabled]),a[href],input)')].find(seen_); if (f) f.focus();
}
function atList(d){   // a side panel stands at the right edge. Where it would lie on the list it was opened from, it stands at the left of that list: the next one stays a click away
  const el = PRESSED && Date.now() - PRESSED.at < 3000 && !PRESSED.el.closest('dialog') ? PRESSED.el : null, list = el && (el.closest('.group,.list') || el); if (!el) return;
  const put = d.put = () => { d.classList.remove('mid'); d.style.marginRight = ''; const r = list.isConnected && list.getBoundingClientRect(), w = d.offsetWidth; if (!DESK.matches || !r || !r.width || r.right <= innerWidth - w || r.left - w < 28) return; d.classList.add('mid'); d.style.marginRight = innerWidth - r.left + 16 + 'px'; }; put();
}
addEventListener('resize', () => { for (const d of SHEETS) if (d.put) d.put(); });
// Keys. The page says what "back", "the next one" and "search" are where they are now (finds: whether there's a search to open), and which keys it has besides ([key, words]). Every key stands for something that can be clicked too
const WAYS = {back: () => false, turn: () => false, find: () => null, finds: () => false, keys: () => []}, seen_ = e => e.getClientRects().length > 0;
const TYPES_IN = 'input:not([type=checkbox],[type=radio],[type=button],[type=submit],[type=file]),select,textarea,[contenteditable]';
// A grid: [data-grid], its children or what the selector in it finds. One Tab gets in and one gets out again (on a computer); the arrows go by what's seen, so any number of columns will do
const stopsOf = g => [...(g.dataset.grid ? g.querySelectorAll(g.dataset.grid) : g.children)].map(c => c.matches('a,button') ? c : c.querySelector('a[href],button,input')).filter(e => e && !e.disabled && seen_(e));
function walk(l, now, key){
  const n = l.indexOf(now), at = e => { const r = e.getBoundingClientRect(); return {x: r.left + r.width / 2, y: r.top, h: r.height}; }; if (n < 0) return l[0];
  if (key === 'Home') return l[0]; if (key === 'End') return l[l.length - 1]; if (key === 'ArrowLeft') return l[n - 1]; if (key === 'ArrowRight') return l[n + 1];
  const a = at(now), way = key === 'ArrowDown' ? 1 : -1, far = l.map(e => [e, at(e)]).filter(([, b]) => (b.y - a.y) * way > a.h / 2); if (!far.length) return null;
  const row = Math.min(...far.map(([, b]) => (b.y - a.y) * way)); return far.filter(([, b]) => (b.y - a.y) * way < row + a.h / 2).sort((p, q) => Math.abs(p[1].x - a.x) - Math.abs(q[1].x - a.x))[0][0];
}
document.addEventListener('focusin', e => {
  const g = DESK.matches && e.target.closest && e.target.closest('[data-grid]'); if (!g) return; const cell = e.target.closest('.cell_'), l = stopsOf(g);
  if (!l.some(s => s === e.target || cell && cell.contains(s))) return;   // (something else that stands among them: a tick, a way to sort)
  for (const s of l) s.tabIndex = s === e.target || cell && cell.contains(s) ? 0 : -1; for (const b of g.querySelectorAll('.quick button')) b.tabIndex = cell && cell.contains(b) ? 0 : -1;
});
document.addEventListener('keydown', e => {
  if (e.defaultPrevented || e.ctrlKey || e.metaKey || e.altKey || e.isComposing) return;
  const t = e.target && e.target.closest ? e.target : document.body, k = e.key, top = SHEETS.filter(d => d.open).pop(), yes = () => e.preventDefault(); if (t.matches(TYPES_IN)) return;
  if (k === '/') { const f = [...(top || document).querySelectorAll('input[type=search]')].find(x => seen_(x) && (top || !x.closest('dialog'))) || !top && WAYS.find(); if (f) { yes(); if (f.focus) { f.focus(); f.select(); } } return; }
  if (/^(Arrow|Home|End)/.test(k)) {
    const g = t.closest('[data-grid]'), menu = !g && top && top.classList.contains('k-menu') && DESK.matches && /Up|Down/.test(k), cell = t.closest('.cell_'), l = g ? stopsOf(g) : menu ? [...top.querySelectorAll('.in :is(a[href],button:not([disabled]))')].filter(seen_) : [];
    const to = l.length && (menu ? l[(l.indexOf(t) + (k === 'ArrowDown' ? 1 : -1) + l.length) % l.length] : walk(l, l.includes(t) || !cell ? t : l.find(s => cell.contains(s)), k)); if (to) { yes(); to.focus(); return; }
    if (!g && !top && /Left|Right/.test(k) && WAYS.turn(k === 'ArrowRight' ? 1 : -1)) yes(); return;
  }
  if (top) return;
  if (k === 'Escape') { if (WAYS.back()) yes(); } else if (k === '?') { yes(); keysSheet(); }
  else if (/^[1-9]$/.test(k)) { const a = [...document.querySelectorAll('.nav a[data-tab]')].filter(seen_)[k - 1]; if (a) { yes(); a.click(); } }
});
function keysSheet(){
  const tabs = [...document.querySelectorAll('.nav a[data-tab]')].filter(seen_), l = [...([...document.querySelectorAll('input[type=search]')].some(x => seen_(x) && !x.closest('dialog')) || WAYS.finds() ? [['/', 'Search']] : []), ['arrows', 'From one to the next, also on the page of a single one'], ['Enter', 'Open it'], ['Esc', 'Close, or go back'], [`1 to ${tabs.length}`, tabs.map(a => { const c = a.cloneNode(true); c.querySelectorAll('b,span').forEach(x => x.remove()); return c.textContent.trim(); }).join(', ')], ...WAYS.keys(), ['?', 'This list']];
  sheet(`<div class="in"><h2>Keys</h2><dl class="keys">${l.map(([k, t]) => `<div><dt>${k.split(' ').map(x => /^(to|or|arrows)$/.test(x) ? x : `<kbd>${x}</kbd>`).join(' ')}</dt><dd>${t}</dd></div>`).join('')}</dl></div>`, () => {}, 'Keys', 'small');
}

// A pile of cards: flick right for yes, left for no, or call go(). box: the element with class "deck" (and an aria-label); draw(x): the html of a card; decide(x, yes): called when it flew off;
// open(x): a tap on it; empty(): when the last one is gone. words: what stands on a card while it's pulled. The buttons and "Undo" belong to the page: go(true), go(false), back().
function deck(box, cards, {draw, decide, open = () => {}, empty = () => {}, words = ['Keep', 'Skip']}) {
  const pile = [...cards], past = [], still = matchMedia('(prefers-reduced-motion: reduce)').matches; let top = null, drag = null, pulled = -1e9;
  const card = x => { const el = document.createElement('div'); el.innerHTML = draw(x) + `<span class="says yes">${words[0]}</span><span class="says no">${words[1]}</span>`; return el; };
  const show = how => {   // the first two of the pile, the second one below
    box.querySelectorAll(':scope>:not(.gone)').forEach(e => e.remove());
    pile.slice(0, 2).reverse().forEach((x, n, two) => { const el = card(x), under = two.length === 2 && n === 0; if (under) { el.inert = true; el.style.transform = 'scale(.96) translateY(10px)'; } else { top = el; if (how) el.classList.add('glide'); } box.append(el); });
    if (!pile.length) { top = null; empty(); }
  };
  const move = (el, x) => { el.style.transform = `translateX(${x}px) rotate(${Math.max(-8, Math.min(8, x / 22))}deg)`; const far = Math.min(1, Math.abs(x) / (box.clientWidth * .35)); el.querySelector('.says.yes').style.opacity = x > 0 ? far : 0; el.querySelector('.says.no').style.opacity = x < 0 ? far : 0; };
  function go(yes) {
    if (!top) return; const el = top, x = pile.shift(); past.push(x); el.classList.add('gone'); el.inert = true; move(el, (yes ? 1.3 : -1.3) * box.clientWidth);
    setTimeout(() => el.remove(), still ? 0 : 280); show(); box.append(el); decide(x, yes);
  }
  function back() { if (past.length) { pile.unshift(past.pop()); show(true); } }
  box.addEventListener('pointerdown', e => { if (top && top.contains(e.target) && !e.target.closest('a,button') && e.button === 0) drag = {id: e.pointerId, x: e.clientX, y: e.clientY, t: e.timeStamp, dx: 0}; });
  box.addEventListener('pointermove', e => {
    if (!drag || e.pointerId !== drag.id) return; drag.dx = e.clientX - drag.x;
    if (!drag.on && Math.abs(drag.dx) > 5) { drag.on = true; box.setPointerCapture(e.pointerId); top.classList.remove('back', 'glide'); }
    if (drag.on) move(top, drag.dx);
  });
  const end = e => {
    if (!drag || e.pointerId !== drag.id) return; const d = drag; drag = null;
    if (!d.on) return;   // hardly moved: a tap, that's a click
    pulled = e.timeStamp;
    if (e.type === 'pointerup' && (Math.abs(d.dx) > box.clientWidth * .35 || Math.abs(d.dx) / Math.max(1, e.timeStamp - d.t) > .5 && Math.abs(d.dx) > 30)) go(d.dx > 0);
    else { top.classList.add('back'); move(top, 0); }
  };
  box.addEventListener('pointerup', end); box.addEventListener('pointercancel', end);
  box.addEventListener('click', e => { if (top && top.contains(e.target) && !e.target.closest('a,button') && e.timeStamp - pulled > 80) open(pile[0]); });
  box.addEventListener('keydown', e => { if (e.target !== box) return; if (e.key === 'ArrowRight') go(true); else if (e.key === 'ArrowLeft') go(false); else if (e.key === 'Enter' && pile[0]) open(pile[0]); else return; e.preventDefault(); });
  box.tabIndex = 0; box.setAttribute('role', 'group'); show();
  return {go, back, left: () => pile.length};
}
