// An outfit as one picture: where each piece lies on the stage, in percent of it, from the back to the front. Only the wardrobe page needs it.
// pieces: [{id, rank, kind, warmth, w, h}], w and h of the cut-out; one without a cut-out counts as 4 : 5 (its photo, or a plain card in its color).
// t: `flat` of the state, the only place with the numbers. runner/pictures.py places() does the same for the pushes; tests/test_pictures.py compares the two.
function flat(pieces, t) {
  const tops = pieces.filter(p => p.rank <= 3).sort((a, b) => a.rank - b.rank || (a.warmth || 0) - (b.warmth || 0) || a.id - b.id).slice(-3);   // the outermost three
  const at = t[Math.max(1, tops.length)], first = rank => pieces.find(p => p.rank === rank), out = [];
  const wide = p => (p.w && p.h ? p.w / p.h : .8) * t.ratio;   // how many percent of the stage's width it takes for one percent of its height
  const bottom = first(4), shoes = first(5);
  if (bottom) { const s = at[bottom.kind === 'shorts' ? 'shorts' : 'bottom'], w = s.h * wide(bottom); out.push({p: bottom, x: 100 - s.r - w, y: 100 - s.b - s.h, w, h: s.h}); }
  tops.forEach((p, n) => { const s = at['t' + (n + 1)], h = Math.min(s.w / wide(p), s.max), w = h * wide(p); out.push({p, x: s.x + (s.w - w) / 2, y: s.y, w, h}); });   // a long one gets smaller and stays in the middle of its place
  if (shoes) { const s = at.shoes, h = s.w / wide(shoes); out.push({p: shoes, x: s.x, y: 100 - s.b - h, w: s.w, h}); }
  return out;
}
