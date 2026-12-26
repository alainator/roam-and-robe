# Travel: what the server gives and takes now (server.py, planner.py, trips.py, tasks.py and risk.py are done and tested: tests/test_roam_*.py)

`GET /api/state` (zipped, built once per change). New or changed:
- `ledger.now` {pto, sick, date}: the balance today (cards "PTO now"/"Sick now"), estimated from the balance typed in on `settings.balance_as_of`. `ledger.min_pto`, `next_sick_reset`: from today on.
  `ledger.sick_unplanned`: old sick hours no trip uses yet; `ledger.sick_use_by`: the last workday they're good for (their stated priority: say on the Time tab either
  "All sick hours are planned" or "24 sick hours aren't planned yet: use them by Fri Apr 16").
- `trips[].hours` {sick, pto, taken}: still to take, and already taken before the balance date. Total of a trip = the three together.
  The ledger runs as far as they plan, and always to the next sick reset: `sick_unplanned` is right all year, and a trip next spring costs its hours too.
- `trips[].idea_id` (link to the idea; use it instead of matching titles or places). `trips[].notes_auto` also says when trips overlap.
- `trips[].failed` [{kind, part, error, date, job_id}]: the latest attempt that failed, only when it's newer than the last good result and nothing is waiting. kind: itinerary, prep, brief
  (part "initial"/"recheck"), points, hotels (part = stay id), hotelwatch (part = booking id). Show it where that thing is shown, with Try again. `job_errors`/`hotel_errors` are gone.
- `trips[].itinerary` is the last check that worked (`checked` = its day), also when a newer one failed.
- `trips[].flights_for`: [out, back], the days the picked flights are for when these aren't the trip's days (any more), else null: say so instead of showing their price. The weekly check waits then.
  The same rule as in `legs`, `gaps` and `booked`; when they typed no days for flying, any flight that suits their days off is fine.
  `trips[].gflights_url`: a Google Flights search for the trip's own days, to `fly_into` (the idea's airports; for a trip made by hand the ones they looked for last).
  `trips[].portal_flight.old` true: typed in for the flights they had before, don't compare it with these.
- `prep`, `brief`, `points` have `made_for` {fly_out, fly_back}: when these aren't the trip's dates any more, say "Made for Apr 30 – May 9" with a button to build it again.
- `trips[].stays[]` have an `id`: `hotels[].stay`, `pending` ("hotels:<id>") and the job field `stay` are that id, not the place in the list. Send the ids back when saving stays (a new stay has none).
  Saving without a stay removes its hotels: ask first when it has any. `stays[].old_prices` true: its hotel prices are for other dates, offer to search again.
  `hotels[].price_for` / `portal_for`: [check-in, check-out] the direct / the typed points-site price is for, when the stay has other dates now, else null: say which dates, and don't compare the two.
  A new search keeps the row (`id`) of a hotel it finds again, and everything they touched.
- `trips[].prep.packing[].items[]` and `trips[].brief.checklist[]` have `done`; `trips[].deadlines[]` have `key`, `done`, `overdue`. Ticks live on the server now (phone and laptop show the same).
- `trips[].bookings[]`: `cancel_by` is a day; `refundable` is true when there is one. `watch.checked` = day of the last price, `watch.tried` = last try.
- `windows[]`: `sick_hours` (how many of `hours` sick time covers as the plan stands), `others_pto` (PTO the later trips need more, because these days take their sick hours), `overlaps` [trip names]
  (hours and `balance_before` are in place of these trips), `onsite_conflicts` and `blocked_by_onsite` (dates; not shown yet).
- `ideas[]`: `hours` {total, sick, pto, others_pto, left} or null (`pto` + `others_pto` is what it costs in the plan, `left` the PTO after it), `overlaps` [trip names] as above; `onsite` [dates]; `last_check` {job_id, status, date} or null; `flight` only for the idea's own dates: `from_usd` = the cheapest they could take
  (as they like to fly, `settings.flights`, and at hours they can take), `any_usd` = a cheaper one that leaves earlier (or null), `fits` false = no option leaves at a good time, `nonstop_usd`, `nonstop_any_usd` = the cheapest nonstop when all of them leave too early, `checked`, `job_id`.
- `jobs[]`: newest 40 plus every check a shown idea price comes from; `result` of prep/brief/hotels/points is only {status, note, _meta, found (hotels), changed (re-check)}.
- `runner_away` true: there is a worker, but it wasn't heard for 15 minutes: say so when checks wait. False when there never was one.
- `year` follows the calendar and the balance date; from the middle of November it's the next one.

The answers with the state have a header `X-Version`: it changes with every new index.html (the page has its own in `<meta name="version">`, filled in by the server). An app that stays open for days loads the new page when they come back to it.
**Nothing is sent twice**: every `GET` has an `ETag` (made from the content, so it's the same after a restart); with `If-None-Match` the answer is 304 when nothing changed. Whoever says which state it has (`X-Have`: its ETag; also on writes)
gets only what changed since, when the server still knows that one (the last 12): `{"since": <X-Have>, "patch": ...}`, see `patch()` in server.py and `patched()` in index.html. A tick then costs 200 bytes instead of 140 KB. Without `X-Have` everything is as before.

Writes answer with the whole new state. Errors are always `{"error": "a sentence for them"}` with 400 (not possible), 404 (gone, deleted elsewhere: reload the state), 409 (only with `notes_were`: another device changed the notes) or 500.
- What they type is kept whole or refused ("Notes: that's too long, at most 60,000 characters."), never cut off. A trip: name 300, city 120, notes 60,000; a reminder 1,000; a booking: title 300, notes 5,000; links 2,000. A request may have 1 MB.
- `PUT /api/settings`: send only what changed. A changed PTO or sick balance without `balance_as_of` gets today's date. When only one of the two is sent and the date moves, the other one becomes what it is on that day. 
- `POST /api/trips` + `idea_id`: links it and marks the idea planned (no second PUT needed). The same name and start twice is refused. `PUT /api/trips/<id>`: only the fields that change
  (name, start, end, use_sick, city, country_iso, fly_out, fly_back ("" = automatic), notes). `DELETE`: also removes its bookings and hotels and puts the idea back to liked.
- `PUT /api/bookings/<id>`: only the fields that change (an edit that waited on a phone doesn't undo what another device changed since). `PUT /api/trips/<id>/itinerary` with another link takes the waiting check of the old one out of the line.
- `PUT /api/trips/<id>/ticks` {list: "pack"|"todo"|"deadline", items: [{item, qty, done}]}: pack = the item's text and qty, todo = the checklist item's `item`, deadline = its `key`.
  Several at once are fine: use that once to bring over the old ticks from localStorage (`pack-<id>`: ["category|item"], `todo-<id>`: [item]), then remove those keys.
- `POST /api/trips/<id>/reminders` {date, item, url}; `PUT .../reminders` {key, remove: true} (only deadlines of kind "mine").
- `POST|DELETE` one row: `/api/onsite` {date, note} | `/api/onsite/<date>`; `/api/holidays` {date, name} | `/<date>`; `/api/visited` {place, country_iso, visits, last_visit, notes} | `/<id>`. Don't PUT whole lists.
- `POST /api/jobs/<id>/retry`; `DELETE /api/jobs/<id>` for one that waits (or an error, to clear it). `POST /api/jobs` {kind: "flights", idea_id, ...}: send the idea_id when the form was filled from an idea and
  its airports and dates are unchanged, that gives the idea its price; the same with trip_id (a trip made by hand: any airports). Impossible dates and airports are refused with a reason.
- `GET /api/risk/country/<ISO>`: a part that couldn't be fetched is null (NOT "0 alerts": say "not available"), the reasons are in `errors`; `old` {part: why} = shown from an older answer because it couldn't
  be refreshed (`as_of`). `alerts.total`/`conflicts.total` are the real counts, the lists are only the first page.

## The page as an app: what may wait without a connection
The table `CAN` in index.html: ticks, reminders, notes and trip edits, bookings, onsite days, holidays, places, status and tracking of ideas, status and points-site price of hotels, places/strategy/wishes/points-site price/flights link of a trip.
Each row does on the device what server.py makes of the same request (`tests/test_roam_app.py` compares the two): a rule that changes in server.py changes there too, also how much text fits (the table `TYPED`). All of it may be sent twice: doubles are refused with "... already ...", that counts as done when the row there is just like the one sent; else they're told.
What the server refuses later is told, and what they typed goes back into its form; when the thing itself is gone, the message keeps the text ("Copy what you wrote").
Notes wait by themselves, apart from other changes of the trip. `PUT /api/trips/<id>` {notes, notes_were: `mark()` of the notes that page knows} answers 409 when another device changed them since; the page then loads them, puts both versions together
(`together()`, by lines and sentences) and sends that. Without `notes_were` (scripts) they're replaced.
Everything else (checks, searches, new trips, stays, balances, deleting a trip or an idea) needs a connection.
- `/api/runner/*` answers only to this machine (127.0.0.1:8095): not through the proxy and not to other containers.

## New for the new pages
Everything above stays as it is. What can't be worked out is null (a list: []), never an error; the rest of the trip is there all the same.

**`trips[]`**
- `legs` [{dir, date, from, to, depart, arrive, lands, depart_at, arrive_at, leave_by, leave_at, flights, stops, minutes, source, booking_id, text, other_days}]: the flights in order, each once, also when it's in two bookings
  (`booking_id` is the one with the confirmation number then). `dir`: out | back | on (in between); changing planes in bookings of their own stays out or back. `other_days` true: booked, but not on the trip's days (any more): show it
  apart or mark it, it doesn't count as their way there or home. A landing is always after the departure, also when they typed the day they leave: the booking keeps what they typed, so take the times from here. `date` (the day it leaves) and `text` are always there. `depart`, `arrive`, `leave_by` are local ("2027-03-05T21:15"), `*_at` the same with the offset of the place (null while its city isn't
  looked up). `lands` = the day it lands (compare with `date` for "+1 day"). `leave_by` is null for a change of planes, for an old flight that was booked anew for the trip's days, and for the way home of a round trip in one booking, as long as only its end time is known.
  `source`: booking | picked. A leg comes from flight bookings first; what's missing there is filled in from the picked flights of the same day.
- `rides` {out, back, own}: minutes to the airport that count; `own` = which ones they typed (["back"]). `PUT /api/trips/<id>/rides` {out, back}: 5 to 300, null = back to the usual; send only what changed.
- `beds` one per night [{date, on, city, stay, booking_id}]: `on` hotel | plane | train | bus | "" (nothing yet); `sure: false` = only assumed (the first or last night, that flight isn't known yet). Nights at home aren't in it:
  there can be fewer than `away.nights` when the days for flying were only suggested.
- `gaps` [{key, kind, tone, text, sub, do}], kind flights | bed | ticket | night | early | passport, tone warn | info. `do` {go, ...}: go = flights | hotels (+ stay) | stays (+ stay) | booking (+ kind, date, title: the form filled in; with an `id`: open that booking to change it) | settings.
  `gaps_hidden` = how many they hid, `gaps_off` = those lines (same shape), to show them again. `PUT /api/trips/<id>/gaps` {key, hide: true | false}. Not for past trips.
- `booked` {done, of} ("0 of 5 booked"); `say` ("Flights picked, hotel still open.", "" when it's over); `next` {label, go, ...} or null: the button; the other fields as in `do`. What they hid is never the next step and isn't in `say`.
- `pack` {n, done, bags, groups [{name, kind, items}], hidden [item]} or null (no list yet and nothing of their own): the list to draw. kind must | clothes | other | last. An item: {item, qty, why, done, ids, short, pic, own},
  `short` and `pic` only for pieces from the closet (null: show `item`), `own` = they added it, `was` = the number on Claude's list when they changed it. Tick with `item` and the shown `qty` as before (`ticks`, list "pack").
  `hidden` also has what they hid and the newest list left out; `show` brings that back as a line of their own.
  `PUT /api/trips/<id>/pack-list` {do, item, id, qty}: add (own words, or a piece: id) and drop for their own lines, hide and show for the others, qty ("" = back). The same twice changes nothing. `GET /api/closet` {pieces [{id, short, category, pic, w, h}]}.
  `prep.packing` stays Claude's list, for the page of today.
- `wear` [{for, ids, pic}]: outfits the bag makes, `pic` null until it's drawn.
- `weather` {checked, days [{date, city, high_f, low_f, rain_chance}]} or null: the daily forecast, from 14 days before until they're back. It also replaces the older one in `prep.weather`; `prep.weather.moved` = "9° warmer than when this list was made".
- `photo` {id, of, src, small, w, h, title, author, license, license_url, page_url} or null, the trip's own, else its idea's. Choose: `GET /api/photos?of=<photo.of>` {photos, shown}, `PUT /api/photos/<id>` {show: true}. The same `photo` on `ideas[]`.
- `tz` of the city they're in, or arrive in first; `near_ok` = enough places of that city have a position for "Near you"; `near_cities` = all cities where that's so.
- `marks` {place: {name: been | loved | no}, taste: {name: "had"}}. `PUT /api/trips/<id>/ticks` with list "place" (`qty` = been | loved | no) or "taste"; `done: false` takes it back. They stay when the guide is built again and when the trip is removed.
- `brief.places[]` + lat, lon, address, area, have, on [days], starts, ends ("19:30"), closed [0 = Monday], open (seven lists of [from, to] in minutes, `to` past 1440 = after midnight; null = not known), url,
  now {status: changed | cancelled | not announced, what, url, checked} from a re-check (a changed day is already in `on`; the line is gone when a later one says it takes place after all).
- `brief.tastes[]` {name, local, say, kind dish | drink, what, where, odd 1 to 5} + pic (or null), credit {title, author, license, license_url, page_url} (or null), done. `brief.emergency` {number, ambulance, police, embassy_phone, note, official_url} or null.
- `hotels[]` + lat, lon, address, near {n, of} ("11 of 16 places within 15 min"; null when fewer than 5 are known).
- `bookings[]` + address, address_local, phone; found {address, local_name, phone, lat, lon} or null, from the map: show it only where theirs is empty (the position always helps); files [{id, name, kind pdf | picture, src, pic, size, added}],
  `pic` = page 1 of a PDF as a picture (null until it's made, or when it can't be). An edit without the three new fields keeps them.
- `itinerary.judged`, `fares.judged`, `ideas[].flight.judged` {usual [low, high] | null, verdict low | usual | high | "", cheap, saves, seen}. `points.cash_usd` = the cash price it was compared with, the cheapest of all,
  also when it leaves during work. `points.fits_usd` = what the flights they can take cost now, the price shown on top; null when that isn't known. Compare the points with `fits_usd`, else with `cash_usd`.
- `PUT /api/trips/<id>/move` {days, trip {start, end, fly_out, fly_back}, stays [ids], reminders [keys], bookings [ids]}: the trip to its new dates, and what they ticked moves `days` along (of a booking also its last free day: tell them to check it).
  All of it or nothing. Undo = the same with -days, the old dates and the new keys (`mine|<new date>|...`). The same twice changes nothing: when the trip has these dates already, nothing moves.
  So send it instead of `PUT /api/trips/<id>` when they move a trip, never after it.

**Tickets**: `POST /api/bookings/<id>/files?name=Ticket.pdf` with the raw file (PDF, JPEG, PNG, WebP, up to 10 MB, 10 per booking), needs `X-Page` like every write. HEIC, AVIF and GIF are refused with a sentence that says what to do;
better they never get there: with `accept="image/jpeg,image/png,image/webp,application/pdf"` an iPhone should hand its photos over as JPEG by itself (not tried on a phone yet); the page can also turn them into one before sending. `DELETE /api/files/<id>`, Undo: `PUT /api/files/<id>` {booking_id}. A deleted booking takes its
tickets with it; when it's put back with Undo it has a new id: `PUT` each file to it. They can come back for 30 days. `/file/` and `/pic/` addresses never change what they show: cache first.

**`ideas[]`** + event_from, event_to, date_status ("" | official | fixed | rule | open | cancelled: no days then, `date_note` says why), official_url, look_again, date_note, dates_checked. `POST /api/jobs` {kind: "eventdate", idea_id} looks again (its row in `jobs[]` has `params.event`, `idea_id`).

**Top level**: `year_plan` [{name, days_off, taken, pto_low, breaks [{start, end, days_off, take, sick, pto, holidays}]}], at most three, call it a suggestion. `ledger.off` [{date, trip, use: sick | pto | taken}].
`marks` = all rows, also of removed trips [{trip_id, list, item, value, at, kind, local, city, country_iso, pic}]: "Tasted". `settings.passport_expires` "" or a day.

`GET /api/trips/<id>/places.csv` has Latitude and Longitude at the end. `/world.json` comes as JSON.

**For the helper and the jobs (refused through the proxy)**: `GET /api/runner/todo`, `POST /api/runner/file?to=pics|files`, `POST /api/runner/did`, `GET | POST /api/runner/closet`, `GET /api/runner/on-trip`, `POST /api/runner/trips/<id>/home`,
`POST /api/runner/ideas/dates`.

## Photos and timeline
**What their photos show** (`finds.py`): `GET /api/finds` {finds [{id, kind: dish | drink | eat | see, name, note, country_iso, city, first, last, times, pic, choices [names], maybe [{name, what, pic, by}]}]}: those without an answer. `GET /api/finds/<id>`: one with its photos (`shots`).
`POST /api/finds` {answers [{id, yes: true | false | null (take it back), name, city, country_iso, keep}]}: `keep` changes only what it says. At most 1,000 at once. `found` in the state: {open, fresh, taste, places}, only what they said yes to.

**Immich** (`immich.py`): `POST /api/immich` {url, key}: tried first, then kept in `immich.json` (0600) next to the database; the key is in no answer to the page. `POST /api/immich/check` {days: 1 to 60}, `POST /api/immich/ai` {ai: local | claude}, `DELETE /api/immich`. For the worker: `POST /api/runner/photos/next`, `POST /api/runner/photos`.

**Timeline** (`timeline.py`): `POST /api/timeline` {points [[seconds, lat, lon, accuracy in m, still 0 | 1, time zone]]}, at most 2,000 at once; the same second twice is one. `GET /api/timeline?day=2027-03-06`: {days, day, stays [{name, maybe, lat, lon, from, to, minutes, now}], km, line}.
`POST /api/timeline/name` {lat, lon, name}: what they call a spot ("" takes it away). `DELETE /api/timeline/<day>`, `DELETE /api/timeline`: all of it. Any app that sends points with a sign-in can fill it. For the worker, names only: `GET /api/runner/stops`.

# For anyone

**Money**: every column and field whose name ends in `_usd` keeps its name and holds an amount in `settings.currency`. Nothing is converted. Temperatures are stored in °F and shown as `settings.temp` says; times that the server writes ("6:20 AM") are turned into the 24-hour clock by the page.

**Who may ask**: `gate.py`. LOGIN=password: a signed-in browser (cookie) or the key (`X-Runner-Key`), else 401 `{"error", "login": "/login"}`. LOGIN=proxy: as before. `/healthz`, the manifest and the icons are open. The key `runner.key` (0600) is made at the first start.
The name of the app comes from APP_NAME: `app_name` in the state, `%APP%` in index.html, name and short_name of the manifest.

**`GET /api/state`**, new at the top: `features` {claude, browser, push, deals, time_off, balance, sick, onsite, points, risk, closet, login}: the page shows only what's true. `browser` needs `claude` too. `learned` [{key, kind: loved | not_again | skipped, text, from: place | idea}]. `app_name`.

**`settings`** (PUT only what changes; a wrong value is refused with a sentence). An old database without a key gets the standard.
| key | standard | |
|---|---|---|
| home | null | {name, lat, lon, tz, country_iso (3 letters)}; its time zone is the one of the whole app |
| home_airports, airport_minutes | [], {} | up to 5 codes; {"ORD": 50}, else 60 minutes |
| currency, temp, clock, week_start | USD, C, "24", mon | |
| about, loves, dislikes, wish_list, languages, luggage, booking | "" | their words: 3000, 1500, 1500, 1500, 200, 1500, 1000 characters |
| style | all empty | `unlearned`: keys of `learned` they took out |
| passport_country, passport_expires | "" | the day stays on the server, the worker only gets "ok" or "short" |
| points | {program: "", card, balance, credits} | no program: the feature is off |
| where, flights, stays | any, any | how they like to travel, always whole |
| trip_types | six | see below |
| time_off | none | accrual, yearly, unlimited, none |
| leave_unit, leave_name, hours_per_day | days, "Time off", 8 | the API always speaks hours |
| pto_per_year, pto_balance, balance_as_of, reserve_hours | 0 | |
| payday_every ("", week, 2weeks, halfmonth, month), payday_anchor, pto_cap | "", …, null | null: no limit. "" = every `payday_every_days` |
| leave_reset "MM-DD", carry_over | 01-01, 0 | yearly; null: everything goes along |
| sick, sick_per_year, sick_balance, sick_reset_date, sick_after | false | sick_after "MM-DD": sick time renews with the first pay period after it |
| workdays, onsite, onsite_label, avoid | Mon-Fri, false | avoid [{from, to, why}], "MM-DD" = every year |
| after_work, earliest_departure, latest_arrival, land_and_work | 17:00, "", "", false | after_work "" = never on a workday. `wfh_travel` is read only now, a PUT of it sets after_work |
| holiday_country, holiday_region, plan_year, setup_done | | |

**Trip types** `settings.trip_types` [{id, name, on, nights_min, nights_max, max_leave, only_holidays, start_days (0 = Monday), reach {max_hours, where}, by, per_year, flights {}, stays {}}]: PUT the whole list, in its order; one without an id gets one. `flights` and `stays` only hold what differs.
- `windows[]`: `type`, no longer only around holidays, for a year from tomorrow. `per_day_taken` is null when nothing is taken. `length` is gone. Not in it: days to avoid. The same days belong to one type (the first in the list).
- `trips[]`: `type` (what counts), `own_type` ("" = the one that fits its length; "other"), `way` = `by` ("" | plane | train | car), `domestic`, `prefs` {flights, stays} (what this trip wants differently), `likes` {flights, stays} (all levels put together). `PUT /api/trips/<id>/prefs` {flights, stays, notes}: a kind that's sent is replaced, {} = back to the usual.
- `ideas[]`: `type`, `by`, `way_hours`, `cost_note`, `but`, `styles`. `kind` short/long from before still counts when there is no type.
- `year_plan[].breaks[].type`. With `per_year` in a type: up to two plans, "The best days" and "Spread over the year".

**Results**: an option of `fares.options` has `fits`, `reasons` [text], `layovers` [{at, minutes}], `cabin`, `bag`, `overnight` (null = not known), `unconfirmed`, `minus`; `fits` is worked out from the choices of today, so it changes with them. Read from the worker: layovers [{where, hours}], bag_included, why_not.
`ideas[].flight.reasons`. `hotels[]`: `kind`, `musts` {has, missing, unsure}, `misfits`, `cancel_by`, and `portal_cash`, `portal_points`, `portal_note`, `portal_for`, `portal_brand` (named after one bank before; the old names are still taken in a PUT). A stay with `own: true` has nothing to search or book; its nights are `on: "own"`.

**Asking**
- `GET /api/places/search?q=Leeds, UK` {places [{name, region, country, country_iso, lat, lon, tz}]}; `GET /api/holidays/suggest?country=GB&year=2027` {regions [{code, name}], holidays [{date, name, local, regions, public, have}]}, asked outside once per country and year; `POST /api/holidays/many` {add [{date, name}], remove [dates]}.
- `POST /api/jobs` {kind: "ideas", type, from, to | windows [{start, end, fly_out, fly_back}], how_many 1-4, where, land: any | home_country | abroad, by, prefs {flights, stays}, this_time {company, styles, text}}. `flights`: `prefs` (partial) for this search only, `back_from` for open_jaw; without `adults`, `max_stops` they come from the choices. `hotels`: `prefs` (partial).
  A job the worker can't do is refused with a sentence, as soon as a worker has said what it can.
- `POST /api/prices` {trip_id | idea_id, price_usd, airlines, stops}: a price they found; it counts like a check for these days.
- `GET /api/about-them` {text}: word for word what the prompts say about them (person.py, the same file as the worker's).
- `GET /api/risk/countries`: all countries also without a TravelRisk key.

**For the worker** (key): `POST /api/runner/hello` {claude, browser, push, cutout, comfy, deals, vision, version}, `GET /api/runner/profile`. Params of `ideas`: {type, windows [{start, end, fly_out, fly_back, leave_days}], how_many, where, by, prefs {flights, stays}, this_time, visited, countries, existing, taste}; `type.reach.where` is resolved. `flights`: prefs. `hotels`: prefs, adults, children, notes, domestic.
`brief`, `prep`: domestic. `points`: from, program, card, portal_cash, portal_points.
