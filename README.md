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

![Both apps on a phone, with made-up trips and clothes](docs/images/screens.png)

## Roam: trips
- **Time off**: vacation and sick hours, holidays, and the days that give the longest trips for the fewest hours.
- **Trip types**: weekends, long weekends, a week, two weeks or your own; at home or abroad.
- **Ideas**: places to go on days that suit you, by your travel style and your own words.
- **Flights and hotels**: prices are watched. You choose stops, layovers, cabin, bags and the kind of place to stay. Nothing is ever booked for you.
- **The trip itself**: bookings, reminders, weather, a packing list, tickets. Also without a connection.

## Robe: clothes
- **Closet**: add a piece from a photo; the type, color and warmth are filled in for you to check.
- **Today**: outfits for the weather, the day and what's clean.
- **Wear log, laundry, wishlist** with prices, and which outfits a new piece would open up.
- **Style**: guides from many places, and your own rules. They suggest; you decide.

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
| `deploy` | Docker files |
| `design` | what both pages share |
| `docs` | the APIs: [Roam](docs/api-roam.md), [Robe](docs/api-robe.md) |
| `tests` | The part that runs on made-up data: `for f in tests/test_*.py; do python3 "$f"; done` (the pages need Node, the jobs numpy, scipy and Pillow) |

## Status
Early: tested on one server and an Android phone. No license is chosen yet, so for now all rights are reserved. Fonts, icons and data by others: [THIRD-PARTY.md](THIRD-PARTY.md).
