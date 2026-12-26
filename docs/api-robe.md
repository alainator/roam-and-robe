# Wardrobe: what the server gives and takes (one agent changes server.py and looks.py, another the page, at the same time: this is what you both keep to)

Reads
- `GET /api/state`: zipped, built once per change. As now, plus: `items[].check` [names of facts that were filled in or are missing: "type", "warmth", "layer"]; `types` [{name, category, layer_role, warmth, formality}]: the
  piece types the picks know, with their usual values; `removed` [{id, name, idea}]: the 30 last skipped ideas and removed outfits; `runner_away` true when the runner hasn't asked for work for 5 minutes;
  `ideas_paused` "" or a sentence (new weekly ideas wait until some of the open ones are decided); `jobs[]` as now.
- `GET /api/today?shuffle=N`: as now, plus: `outfits_for_today` only outfits whose pieces are all owned and clean and that suit the day's temperature; `picks[].temps` [min_c, max_c] for saving it;
  `picks[].saved` true when the same pieces are already one of their outfits; `note` "" or why there are fewer or no picks ("Your rain parka is in the wash."); `weather.old` true when the forecast couldn't be refreshed.
  Picks stay the same all day for the same shuffle number, unless a piece of that pick went to the wash. "Show 3 others" never repeats an outfit already shown that day while there are others.

Writes answer with the whole new state. Errors: `{"error": "a sentence for them"}` with 400, 404 (gone) or 500. Every request gets an answer.
- `X-Once: <key>` on any write: the same key a second time changes nothing (the phone sends a change again when no answer came).
- `X-Undoes: <key of another write>` (with an `X-Once` of its own): this write takes that one back, so it's only done when that one was done. If that one never arrived nothing is done, and it can't arrive any more.
  `PUT /api/forget` {} is for writes that can't be taken back (a new piece): 400 "It had arrived already, ..." when it had, else it never will.
- `PUT /api/items/<id>`: only the fields that changed (it already works that way). `subcategory` is stored in lower case. When a piece becomes owned without a type, warmth, formality or layer, the server fills in the
  usual ones for its type (or what its name says: "overshirt", "sweater") and lists them in `check`; editing one of those facts clears it from `check`. Becoming owned without `purchase_date` sets this month.
- `POST /api/items`: the same name, color, size and status again within 2 minutes is refused ("That's already in your closet."), unless it comes with `X-Waited: 1`:
  it waited on the phone, where it counts as done already, so two of the same are two.
- `PUT /api/items/laundry` {ids: [...], laundry: "clean" | "dirty"}: many at once.
- `POST /api/outfits` / `PUT /api/outfits/<id>` {name, occasion, min_temp_c, max_temp_c, notes, items: [{item_id}]}: needs at least one piece, min below max; the same pieces as one of their outfits is refused
  with its name. PUT keeps the look and changes only the fields sent (no `items` = the pieces stay). `PUT /api/outfits/<id>` {removed: true|false}: takes an outfit away, or back.
- `PUT /api/outfits/<id>/idea` {action: "keep" | "skip" | "undo"}: undo puts a skipped or kept idea back among the new ones.
- `PUT /api/review/<id>` {action: "approve" | "reject" | "undo"} (as now; undo also after approve while the new piece was never worn: it takes that piece out again).
- `POST /api/wear` {item_ids | outfit_id, date, replace}: `date` = the phone's day (up to one day ahead of the server's is fine); `replace: true` = instead of what's logged that day.
  `PUT /api/wear/day` {date, item_ids, onsite}: the whole day. The page always sends the date.
- `POST /api/items/<id>/image`: the page shrinks the photo first (longest side 1600 px, JPEG); a file that isn't a whole picture is refused and the old one stays. `POST /api/items/<id>/image/undo`: the photo before.
- `POST /api/find`: the same search while one waits or runs is refused. `POST /api/jobs/<id>/retry` after an error; `DELETE /api/jobs/<id>` while it waits, or to clear an error.
- `PUT /api/profile` {key: text}: sizes and fit rules (exists).
- `target_price` of an item ("Tell me at $__") exists on the server: the price watch sends a push when it's reached.
- Runner only (127.0.0.1, not through the proxy): `/api/runner/next`, `/api/runner/done/<id>`, `/api/runner/reset` (at the runner's start: running checks go back in line once, the second time they become an error),
  `/api/runner/back/<id>` (Claude or the network was out: wait for the next turn), `/api/picks/today` answers {stored: [[names...]...]} with what was really stored.

# The next version : everything above still holds, this comes next to it.

Reads
- `GET /api/state`, new in `items[]`: `short` (tile name), `nick`, `hex`, `tone`, `rank` (0 base, 1 base or mid, 2 mid, 3 jacket, 4 bottom, 5 shoes, 9 not in the picture), `cut` and `offer` {src, w, h, made} or null, `asked` "" | "waiting" |
  a sentence, `wash` {since, every, due} (every 0 = never), `worth` or null, `keep_out`, `wears`, `fits`; `check` may also name "fits". `history[]`: `said` "" | good | warm | cold | never, `low_f`, `high_f`.
  Top level: `flat` (where the pieces lie in an outfit picture), `no_pairs` [[a, b]], `feel` {shift_f, n, text} or null, `sizes_learned`, `away` or null. `jobs[].result.picks[]`: `worth` when there's something to say.
- `worth` {looks, ids (6 looks), with (5 pieces of theirs), spot (a sentence or ""), near {id, sim} or null, say (the short of it)}.
- `GET /api/today?shuffle=N&day=YYYY-MM-DD&with=<id>` (all optional): `day` (the day it's about), `if_holds`, `head` {title, words, line}, `weather.week` (7 days), `weather.hours` [[hour, °F]] of that day, `low` (0 to 2 lines), `with` {id, note} or null.
  Each pick: `title` (what to call it: the words of the tiles; `name` stays as it was), `line`, `pieces` [[id, a few words]], `swapped`, `wash` (names of what's in the wash now). `line` "" and `pieces` [] on picks of an older morning job.
  A day further than six ahead: 400. `with`: unknown 404, not theirs yet or a keepsake 400. Nothing of `with` is kept.
  `why` and `note` of an automatic pick go with the forecast of the moment, like `line`. What they changed themselves (`swapped`) stays in its set all day whatever the forecast does; `note` says it when the weather
  turned against it (days with plans). `picks` can be more than three when they changed more than three of a set. `everyday: true`: an everyday outfit on a day with casual plans.
  On the last days of a trip the days after it are marked `home: true` in `weather.week` and have the weather at home; asked for one, `weather.place` is the name of the home and `now_f`, `feels_f` are null.
- `taste` in the state holds `top_worn_pairs`, `skipped_sets`, `kept`, `skipped` and `wear_days`; what only the picks need isn't sent any more.
- `GET /api/today/swap?ids=1,2,3&out=2&day=`: {out, title, options [{id, why, ok}], note}. id 0 = no jacket. No options: `note` says so.
- `GET /api/looks`: also `goes` {id: [[partner, days worn together, looks with both]]} and `in_looks` {id: n} (missing = 0).
- `GET /api/worth?pid=487220` ("321-487220" is fine): {name, pid, category, price_usd, regular_usd, on_sale, image_url, url, size, colors [{name, code, worth}]}. It can take up to four seconds longer when two are asked in a row.

Writes (answer with the whole state unless said otherwise)
- `PUT /api/today/swap` {day, shuffle, n, ids, out, in} or {day, shuffle, n, ids, undo: true}: answers like `GET /api/today` for that day and set. `ids` = `item_ids` of the pick as it's shown.
- `POST /api/today/no` {item_ids, name, look}: "Not my style". It's in `removed` with `idea: true`; `PUT /api/outfits/<id>/idea` {action: "undo"} takes it back.
- `PUT /api/plan` {date, name, dress}: what's on that day; {date, remove: true} takes it away. `dress` is 1 very casual, 2 casual, 3 smart casual, 4 semi-formal, 5 formal: the same scale as `formality` of a piece and `dressy` of a look. The same name again changes only how dressy; another name joins the first, and the dressier one decides. On a work day it's at least 3.
- `PUT /api/pairs` {a, b, together: false | true}. `PUT /api/wear/verdict` {date, said}. `PUT /api/feel` {reset: true}. `PUT /api/away` {all: true | false}.
- `PUT /api/items/<id>`: also `nick` (40 characters), `keep_out`, `wears` (0 to 60, null = usual), `fits` ("" | right | small | big).
- `PUT /api/items/<id>/picture` {do: use | keep | photo | cut | make}. "cut" a second time goes back to the one before.
- After any of these the picks can be others: ask for `/api/today` again.

Runner and helper only (403 through the proxy)
- `GET /api/runner/todo` {todo: [...]}, `POST /api/runner/file?item=12` (raw picture) {name}, `POST /api/runner/did` {task, ok, result | error, again}. With `again` the task is left out until then; without it nobody asks again.
  A cut that comes back empty (somebody wears the piece) is followed by one `make` for that photo, only to offer it.
- `POST /api/runner/stops` {timeline: {day: [names]}, places: {day: [names]}}: where they were, names only; `stops` in the state has them for days with something in the wear log.
- `POST /api/runner/away`: the travel app's `on-trip`, or {} at home, with `here` {lat, lon, tz} (to 0.1 degree, good for 3 hours) when they're somewhere else without a trip; answers {ok, away}. 400 while the city's position or time zone isn't known: then everything stays as at home.
- `GET /api/picks/candidates`: also `weather.hours`, `weather.week`, `feel`, and `shown: true` on what they saw already: the first set in its order, then what they changed in later sets (more than three then).
  `POST /api/picks/today`: also `line`, `pieces` [[id, text]], and `auto: true` for one nobody wrote about (it keeps the app's own text). What they changed and isn't in the sets stays where it was, first in its set.
- `GET /api/packing-context`: also `short` {id: name}, `not_together` [lines], `unworn` (a sentence or ""), `learned` [lines].

# For anyone : everything above still holds, this comes next to it.

Who gets in
- `LOGIN=password` (standard): every request needs the login (a cookie) or `X-Runner-Key`; without: 401 `{"error", "login": "/login"}`, a page is sent to /login. `/api/runner/*`, `/api/picks/candidates` stay for the worker: a signed-in browser gets 403 at `/api/runner/*`
  and `POST /api/picks/today`. `LOGIN=proxy`: as before. The key is made at the first start (`runner.key` next to the database, 0600).
- `APP_NAME` fills in `/manifest.webmanifest`, the title of the page and its `data-name`.

Settings
- `GET /api/state` -> `settings`: {home {name, lat, lon, tz, country_iso} | null, currency, temp "C"|"F", clock "12"|"24", week_start "mon"|"sun", about, languages, setup_done, tz (the phone's, while there's no home), rules, runs "warm"|"normal"|"cold", work {on, label, rule},
  avoid_near_face [colors], tonal, fitted_wide, packs_on [ids], shops ["uniqlo"]}. `PUT /api/settings`: only what's sent changes (also inside `work`); an unknown or odd one: 400. The first home, during the setup, brings currency, units, clock and week along.
  tonal false: a layer always has another color than the top and the bottom. fitted_wide false: a fitted top over wide pants only under something open.
- A change of home, runs, tonal, fitted_wide, avoid_near_face or work makes today's and later picks anew.
- `GET /api/places/search?q=`: {places [{name, region, lat, lon, tz, country_iso}]}; 500 with a sentence when the search can't be reached.
- Money: columns and fields named `*_usd` and `price` hold amounts in `settings.currency`. Nothing is converted. Temperatures and wind in the API stay °F and mph; sentences the server writes are in their units.
- `features` {name: true | false}: claude, browser, push, cutout, comfy, deals, orders (as the worker said), worker, login, weather (there's a home), work, uniqlo, looks (there's a looks.json), describe, find, prices (both need the browser), ideas. The page shows only what's on.
- `packs` [{id, name, line}]: the style guides to choose from. `colors`: the names a draft can have.

Clothes
- `category` also "dress" (dresses, jumpsuits: one piece for the place of a top and a bottom; `rank` 4). New types: dress, jumpsuit, skirt, leggings, blouse, bodysuit, heels, flats, tights, scarf, hat, gloves, bag, jewelry, tie, glasses, watch.
- `items[]`: `work` 0 | 1 (for work days too) | 2 (only for them), `no_rain` 0 | 1; both in `PUT /api/items/<id>`. `tone` also green, pink, yellow, purple. `worth` is null without looks when there's nothing else to say.
- `onsite_days` is empty while `settings.work.on` is false. The setting's label is what a work day is called.
- Without a home `/api/today` has picks for a mild day, and `weather.error` says what's missing. `/api/picks/candidates` answers 503 then.

New clothes from photos
- `POST /api/drafts?color=navy` (raw JPEG, PNG or WebP; `color`: a first guess, one of `colors`; X-Once works): a photo that waits. What a camera writes into a JPEG (the place) is taken out.
- `drafts[]` in the state: {id, image, facts {category, subcategory, color_name, brand, name, fabric, pattern, warmth, formality, season, size, price, notes, work, no_rain, layer_role, fit}, sure 0-1 | null, note, state "" | "looking" | "error"}.
- `POST /api/drafts/save` {items [{id, and what they changed}]}: into the closet; the category is enough. Once is enough: a saved one is left alone. `POST /api/drafts/unsave` {ids}: back again (400 when it was worn or is in an outfit).
  `PUT /api/drafts/<id>` {removed: true | false}. `POST /api/drafts/describe` {ids}: Claude looks (again).
- `PUT /api/onsite` {date, on, site}: site is the number of a place they work at (`sites` in the state), null for none; left out it stays. `work_sites` says {date: site}.
- `PUT /api/sites` {name, lat, lon, date} adds a place and marks the day; {id, name} renames; {id, removed} takes it off the list. Only the position goes to Open-Meteo.
- A day of `weather.week` with `site` and `base`: from 8 to 5 the weather there, before and after that the one at home. Rain counts only there; `base.wet` says when it rains at home.
- Looks of their own: `POST /api/looks` (raw JPEG) or `/api/looks/new` {pieces: [{type, color}], trick, url, warmth, dressy}; `PUT /api/looks/<id>` changes one, {removed} takes it off the list, {describe} asks Claude again. `own_looks` in the state, with `look_types` and `look_colors` to choose from. They get numbers from 95000001 and are in `/api/looks` with `own: true` as soon as their pieces are known. The job is `describe` with `look` in its params.
- The look book: `book` in the state, the newest page first: {id, date, name, place, note, item_ids, photo, low_f, high_f, trip, site, onsite}. A day they called good is a page by itself (id `d2026-12-24`); what they add to it makes it one with a number.
  `POST /api/book?day=&page=` (raw JPEG): a photo of them. `PUT /api/book/<page>` {name, date, place, note, item_ids}, {photo: false} (the file is deleted), {removed}. Photos lie in `book/` in the data folder; no job and no prompt ever gets one.

The worker
- `GET /api/runner/profile`: {home, currency, temp, clock, about, languages, rules, runs, work, sizes, shops, packs_on, avoid_near_face, tonal, fitted_wide, features, app_name}. `sizes` is `size_profile` without empty lines; from the setup: sizing "women" | "men" | "both", size_system, top_regular, dress, pants_waist, pants_length, shoe_us | shoe_eu | shoe_uk | shoe_cm.
- `POST /api/runner/hello` {claude, browser, push, cutout, comfy, deals, orders, version}. `runner_away` after 15 minutes without a word (30 for a worker that never said hello).
- Job `describe`: params {photos [{draft, src}] (at most 8), categories, subcategories {category: [types]}, colors, at}. It's handed out first of all, 2.5 seconds after its last photo. The answer {status, items [...]}: each fact is checked by itself, an odd one is left out; a photo without an item is "error".

# Measurements and size charts. How a chart is read and what it says: robe/app/fit.py

For the page only
- Everything under `/api/fit` is for the app's own page: a caller with `X-Runner-Key` gets 403, also for changes. With `LOGIN=proxy` and a `runner.key` there, so does whoever didn't come through the proxy (no `X-Forwarded-For`), for reading too.
- The numbers of a body are in no other answer, no job, no push and no line of the log. The sentences in `says` and `advice` have them too, so they stay here as well. When something breaks under `/api/fit`, the log has the kind of error and the place in the code, not its text.

Reads
- `GET /api/fit`: {unit "in"|"cm", body {key: {cm, text, at, how, old}}, measures [{key, name, hint, kind "length"|"girth"}], charts [...], advice {item id: which} for wishes and ordered pieces, habit "" | a sentence, finding [{job, brand, type, who, name, waits: true when nothing has been done for ten minutes}], failed [the same with error]}.
  `body` has only what was measured. `old`: a girth from more than a year ago. `unit` until they choose: inches in the US, Liberia and Myanmar, without a home by `temp`.
  A chart: {id, brand, who, type, name, kind "body"|"garment", unit (the shop's), rows [{size, also, chest [from, to] in cm, null for an open end, ...}], url, how "found"|"pasted", note, at, removed, created, says, table}. `says`: {size, also, sure "yes"|"between"|"off"|"", lines, why}, null while nothing at all was measured;
  size "" when a measurement is missing, and the line says which. `table`: the chart as text with tabs, for the edit box.
  Shoes with columns for men and for women keep both (`us_men`, `us_women`, also for uk and eu); `rows` here has only the one of whoever the chart is for, else of the sizes they buy, as `us` and as the size's name. When nobody said, both are there and a size is called "M 7.5 / W 9".
  Pants in several lengths have `inseam_short`, `inseam_petite`, `inseam_long`, `inseam_tall` beside `inseam` (the regular one), with `g_` in front when the clothes were measured.
  `which`: {size, also, from "rule"|"pieces"|"chart"|"", lines, chart (id or null), sure}. `failed` leaves out what was asked for again, and what they have a chart for by now.
- `POST /api/fit/read` {text, unit, type, who}: {unit, kind, type, rows, measures, problems, says}; saves nothing. No rows: `problems[0]` says what to do. With several tables in the text, `type` and `who` say which one is meant; `problems` names the others.
- `POST /api/fit/which` {pieces [{brand, name, category, fit, sizes}]}, at most 12: [which].

Writes (answer with the whole state unless said otherwise; X-Once and X-Undoes work)
- `PUT /api/fit` {unit, body {key: null | {value "40 1/2", unit, at, how "tape"|"scan"|"said"}}}: all or nothing. Without `unit` a number is in theirs, without `at` it's from today.
- `POST /api/fit/charts` {brand, who, type, name, text | rows, kind, unit, url}: {id}. The one there was for the same brand, who, type and name becomes `removed`. `unit` and `kind` only when they said so: they win over what the text says.
- `PUT /api/fit/charts/<id>`: only what's sent changes; another `type` reads the table again. {removed: true|false}: off the list and back; back it takes the place of one for the same clothes.
- `POST /api/fit/find` {brand, who, type, name, url}: only with `features.charts` (claude and browser). Refused while the same one waits or runs, or when three do. Without `who`: whose sizes they buy, without `type`: all.

The worker
- Job `chart`: params {brand, who, type, name, url} and nothing else. The answer {status, brand, who, type, kind, unit, columns [headings], rows [{size, <heading>: "36-38"}], url, note} has the values as printed; the server reads them like a pasted table. It becomes a chart (`how` "found"), or the job
  is an error with the reason and the old chart stays. So it is when they pasted or corrected that chart themselves after asking, or when what was found is for other clothes than they asked for and they added a chart for those themselves. `jobs[]` in the state has of it only params {brand, who, type, name} and result {status, note}, the note at most 400 letters.

# The wishlist is theirs to sort (`wish`)

Reads (`GET /api/state`)
- `wish_lists` [{id, name}]: their lists, in their order. There's always one; everybody begins with 1 "Soon" and 2 "Someday". `wish_last`: the list the next wish goes on when nobody says which: where the wish they added last stands (none yet: the first list).
- `items[].shelf`: the list a wish is on, always one of `wish_lists`. `items[].priority`: its place, 1, 2, 3 ... through all lists. What was a wish and isn't one now (ordered, bought) keeps its `shelf`, and a number between those of the others (2.0001):
  sorted by `priority` it stands where it stood as soon as its `status` is "wishlist" again. `shelf` null: it never was on a list.
- `wishes_off` [{id, status "wishlist" | "ordered", name, brand, color_name, image, at (UTC), shelf, priority}]: the last 50 they removed, the newest first; all of the last removal when those were more. A removed one isn't in `items` any more; `shelf` and `priority` say where it comes back to. Its photo is still served.

Writes (answer with the whole state; X-Once and X-Undoes work as everywhere)
- `PUT /api/wishes` {lists, knew, shelf, order}: one, two or all of them, done in this sequence, all of it or nothing.
  - `order` [ids]: wishes in their new order, through all lists or only those of one. Who isn't named (added on another device meanwhile) stays where it is: the named ones of a list share out the places they had. So one id alone changes nothing: "To the top" sends its whole list.
  - `shelf` {id: list}: goes to the end of that list; when `order` names it too, right behind the one before it there. null, or a list that's gone: the last list. One that's on that list already stays where it is.
  - `lists` [{id, name}]: all of them, in their order: 1 to 12, each name only once (big or small letters are the same), at most 40 characters. One without an id is new and gets the highest number plus one; if there's one with that name already which isn't named otherwise, it's that one, so sent twice it's still one.
    An id that isn't there is a list that comes back (Undo), or a number the page made up, so that wishes can go on it before it was sent. A list that's missing is removed and its wishes go to the one before it, behind what's there; those of the first one go to the one after it, before what's there.
    `knew` [ids]: the lists the sender knew when it made this change. One that's missing in `lists` and in `knew` was made on another device meanwhile: it stays, with its wishes, where it stood. (Is its name now one of those in `lists`, it's
    the same list: its wishes go there.) Without `knew` every missing one is removed. The page always sends it.
    Undo of a removed list: `lists`, `shelf` of its wishes and `order` as they were, in one request.
- `POST /api/wishes/remove` {ids}: wishes, and orders that don't come. `PUT /api/wishes/back` {ids}: there again under the same id, with all their facts and pictures, in their place, whatever was moved meanwhile (a removed list: on the one that got its wishes).
- Ids that are no wishes any more (bought or removed on another device), or not yet (below 0), are left alone in all of these: that's no error. Nothing that's theirs can be removed this way. A price check that's running goes on; what it says about a removed one is ignored.
- `POST /api/items` {status: "wishlist"} and `POST /api/finds/<job>/<n>/add`: also `shelf` ("" or none: `wish_last`). A new wish goes to the end; a `priority` that comes with it doesn't count.
- `PUT /api/items/<id>` with `status` "owned" or "ordered" for a wish that was removed on another device: it's back, and bought. Anything else about a removed one is a 404 that says where it is.
- `PUT /api/items/<id>`: `shelf` moves a wish to the end of that list. `priority` (the forms don't send it any more) moves it to that place, 1, 2, 3 ... through all lists, but never out of its own list. `status` "wishlist" again, for "Not coming" or Undo of "Bought it": back to its place; something that never was a wish: to the end of `wish_last`.

The worker: price checks and searches get the wishes in this order, what they want first comes first. A search is told about all wishes, also those whose price isn't watched.
