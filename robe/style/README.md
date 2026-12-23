# Style guides for outfit ideas

What the worker reads when it writes about outfits or thinks up new ones. The app itself only knows the names (`app/packs.json`); somebody picks the guides
they like in the setup or under More > Settings (`packs_on`).

## Guidance, not rules
Style is looks, shaped by culture, place and taste. Use these files to suggest combinations worth trying, never to block or "fix" one.
What somebody decides after trying an outfit on beats every file here. Keep and Skip, "Wear this" and "How was it?" are that verdict.

## What counts first
1. Their own rules: `GET /api/runner/profile` (rules, runs, avoid_near_face, tonal, fitted_wide, work, about).
2. `principles.md`: proportion, colors, patterns, formality, layers, shoes.
3. `packs/<id>.md`: one style each. Only the ones in `packs_on`; none picked: any that suits the closet.

## Adding a guide
A new `packs/<id>.md` with the same head as the others, and its line in `app/packs.json` ({id, name, line}). tests/test_robe_anyone.py checks that both agree.
Tags in some of them: [C] widely agreed, [O] an opinion or a single source, [D] backed by data.

## The Looks (optional)
Outfits put together by stylists, each next to the nearest version from the closet. They need `looks.json` and the pictures in `looks/` in the data folder; neither
is in this repo. `tools/looks/build.py` makes the file from raw material somebody collected. Without it the feature is off and nothing in the app mentions it.
