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
const SHEETS = []; let afterBack = null;
addEventListener('popstate', () => { const f = afterBack; afterBack = null; if (f) f(); else if (SHEETS.length) SHEETS[SHEETS.length - 1].close(); });
function sheet(html, closed = () => {}, label = '') {
  const d = document.createElement('dialog'), n = SHEETS.push(d); let said = '', from = null;
  d.className = 'sheet'; if (label) d.setAttribute('aria-label', label); d.innerHTML = '<span class="grab"></span>' + html; document.body.append(d);
  history.pushState({...history.state, sheet: n}, '');   // one step more, for the back button of the phone
  d.addEventListener('close', () => {
    SHEETS.splice(SHEETS.indexOf(d), 1); d.remove();
    if ((history.state || {}).sheet === n) { afterBack = () => closed(said); history.back(); } else closed(said);   // (closed another way: that step goes again first)
  });
  d.addEventListener('click', e => { const b = e.target.closest('[data-close]'), r = d.getBoundingClientRect(); if (b) said = b.dataset.close; if (b || e.target === d && (e.clientY < r.top || e.clientY > r.bottom || e.clientX < r.left || e.clientX > r.right)) d.close(); });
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
  return d;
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
