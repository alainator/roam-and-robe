<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/images/name-dark.svg">
    <img src="docs/images/name-light.svg" width="520" alt="Roam &amp; Robe">
  </picture>
</p>
<p align="center">
  <img src="docs/images/roam.svg" width="84" alt="Roam: a map pin whose line runs on"><img src="docs/images/robe.svg" width="84" alt="Robe: the same line becomes a hanger"><br>
  <b>Plan the trip. Pack the look.</b>
</p>

Two apps for your own server. **Roam** plans trips around your time off. **Robe** knows your closet and what to wear today. Each works alone; together, Roam packs from the clothes you own and Robe dresses you for the place you're in.

<table align="center"><tr>
<td align="center"><img src="docs/images/roam.gif" width="330" alt="Roam: from an idea to a trip to a packed bag"><br><b>Roam</b>: an idea, a trip, a packed bag</td>
<td align="center"><img src="docs/images/robe.gif" width="330" alt="Robe: today's outfits, the closet, the lookbook"><br><b>Robe</b>: today's outfit, and the closet behind it</td>
</tr></table>

## Meet Claude, who travels for bookshops
The pictures here show a demo traveler: Claude, from Chicago, who owns one good coat and packs one small backpack. The trips, prices and bookings are made up, and the clothes and places are generated pictures. You can look around in Claude's trips and closet before you install anything. It needs only Python 3.11 or newer:

```
git clone https://github.com/alainator/roam-and-robe
python3 roam-and-robe/demo/demo.py
```
Then open http://127.0.0.1:8080 (Roam) and http://127.0.0.1:8081 (Robe). Tap whatever you like: when you stop it, everything is thrown away.

| The trip | What to pack | Ideas | The lookbook |
|---|---|---|---|
| ![A trip to Montréal](docs/images/roam-trip.png) | ![The packing list, with clothes from the closet](docs/images/roam-packing.png) | ![Trip ideas with prices](docs/images/roam-ideas.png) | ![Outfits for different weather](docs/images/robe-outfits.png) |

## Roam: trips
- **Time off**: vacation and sick hours, holidays, and the days that give the longest trips for the fewest hours.
- **Trip types**: weekends, long weekends, a week, two weeks or your own; at home or abroad.
- **Ideas**: places to go on days that suit you, by your travel style and your own words.
- **Flights and hotels**: prices are watched. You choose stops, layovers, cabin, bags and the kind of place to stay. Nothing is ever booked for you.
- **The trip itself**: bookings, reminders, weather, a packing list, tickets. Also without a connection.
- **From your photos**: link your [Immich](https://immich.app), and in the evenings of a trip Roam looks through the new photos and asks what you ate, drank and saw. You say yes or no. A model on your own machine looks at them; Claude only if you choose that.
- **Timeline**: where you were, day by day, kept on your own server. It needs the Android app.

## Robe: clothes
| Wishlist | Measurements and size charts |
|---|---|
| <img src="docs/images/robe-wishlist.png" width="260" alt="A wishlist in two lists, with prices and sizes"> | <img src="docs/images/robe-sizes.png" width="260" alt="Which size fits, and the measurements behind it"> |

- **Closet**: add a piece from a photo; the type, color and warmth are filled in for you to check.
- **Today**: outfits for the weather, the day and what's clean.
- **Plans**: say what's on and how dressy it is, from very casual to formal. The outfits follow.
- **Work days**: say where you work that day. The outfits follow the weather there, and you hear about the rain at home.
- **Lookbook**: the outfits you wore and liked, with your own photos, by season and trip. Next to it: what to try next, and looks you like from anywhere, each with the nearest version from your closet. Your photos stay on your server.
- **Wishlist**: lists of your own, sorted by dragging, with prices, and which outfits a new piece would open up.
- **Your size**: type your measurements, or take them with a RENPHO Bluetooth tape (in Chrome or Edge). Add a shop's size chart, and Robe says which size to buy and why. The clothes you own count for more than the chart. Your measurements stay in Robe: Claude never gets them.
- **Wear log and laundry**.
- **Style**: guides from many places, and your own rules. They suggest; you decide.

## On a computer
The same two apps use the whole window: a side bar with names, details beside the lists, and keys for everything (press `?`).

![Robe on a computer: the closet with its filters](docs/images/robe-desk.png)
![Roam on a computer: a trip at a glance](docs/images/roam-desk.png)

## On an Android phone
Both apps also run in the browser of any phone. The Android apps add what a browser can't do: Roam keeps the timeline, and Robe talks to the Bluetooth tape. They are windows onto **your own server**, so install that first.

1. Get `roam.apk` and `robe.apk` from [Releases](https://github.com/alainator/roam-and-robe/releases), Android 10 or newer. Android asks once whether your browser may install apps.
2. Open the app and type the address of your server.
3. For the timeline: More, Timeline, turn it on. It's off until you do.

**What the timeline does with your location.** It asks for your location also in the background, because it works while the app is closed. The points go from the phone to your server and stay there; no map service is asked. If Robe is linked too, it gets the names of the places you were at, and when you're away from home a spot rounded to about 10 km, which it sends to Open-Meteo for the weather. You can delete a day or all of it. Use https for your server: over plain http, others in the same network can read along.

There's no store, so updates don't come by themselves: install the newer file over the old one. Building them yourself: [android/README.md](android/README.md).

## Install
You need Docker with Compose.

```
git clone https://github.com/alainator/roam-and-robe
cd roam-and-robe/deploy
cp .env.example .env
docker compose up -d --build
docker compose logs roam robe | grep "Setup code"
```
Open port 8080 (Roam) and 8081 (Robe), type the setup code and choose a password. The parts, backups, a reverse proxy and what leaves your machine: [deploy/README.md](deploy/README.md).

**Claude is optional.** Ideas, research, packing lists and clothes from photos need a Claude account or an API key. Everything else works without, and what isn't set up isn't shown.

## What's in here
| Folder | |
|---|---|
| `roam`, `robe` | the two apps: Python's standard library and one page each |
| `runner`, `worker` | the jobs in the background |
| `android` | the two Android apps, one project |
| `deploy` | Docker files |
| `design` | what both pages share |
| `demo` | Claude's trips and closet, and what records the films above |
| `docs` | the APIs: [Roam](docs/api-roam.md), [Robe](docs/api-robe.md) |
| `tests` | The part that runs on made-up data: `for f in tests/test_*.py; do python3 "$f"; done` (the pages need Node, the jobs numpy, scipy and Pillow) |

## Status
Early: tested on one server, an Android phone and Chrome on a computer.

## License
[GNU AGPL 3.0](LICENSE), © 2026 alainator. Use it, change it, share it. If you give a changed version to others, or let them use it over a network, share its source under the same license. Fonts, icons and data by others keep their own: [THIRD-PARTY.md](THIRD-PARTY.md).
