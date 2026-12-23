"""What the travel tests share: a server without its own login, and the settings of a made-up person who gets time off every payday. (No tests in here.)"""
import json, os

os.environ["LOGIN"] = "proxy"          # the login has tests of its own: test_roam_login.py, test_gate.py
os.environ["TZ"] = "America/Los_Angeles"
SETTINGS = {"home": {"name": "Seattle", "lat": 47.6, "lon": -122.3, "tz": "America/Los_Angeles", "country_iso": "USA"}, "home_airports": ["SEA", "PAE"], "airport_minutes": {"PAE": 30},
            "currency": "USD", "temp": "F", "clock": "12", "setup_done": True, "time_off": "accrual", "leave_unit": "hours", "leave_name": "PTO", "hours_per_day": 8, "pto_per_year": 104,
            "paydays_per_year": 26, "pto_cap": 200, "pto_balance": 60, "sick": True, "sick_per_year": 40, "sick_balance": 40, "balance_as_of": "2026-12-19", "sick_reset_date": "2027-08-02",
            "sick_after": "07-20", "payday_anchor": "2026-12-25", "payday_every_days": 14, "payday_overrides": {"2026-12-25": "2026-12-23"}, "reserve_hours": 0, "plan_year": 2027, "onsite": True,
            "after_work": "15:00", "earliest_departure": "07:00", "land_and_work": True,
            "points": {"program": "Example Points", "card": "", "balance": None, "credits": ""}}
HOLIDAYS = [("2027-01-01", "New Year's Day"), ("2027-02-15", "Presidents Day"), ("2027-05-31", "Memorial Day"), ("2027-07-02", "Floating Holiday"), ("2027-07-05", "Independence Day"),
            ("2027-09-06", "Labor Day"), ("2027-11-25", "Thanksgiving Day"), ("2027-11-26", "Day after Thanksgiving"), ("2027-12-23", "Floating Holiday"), ("2027-12-24", "Christmas Day"),
            ("2027-12-31", "New Year's Day (2028, observed)")]
VISITED = [("Osaka", "JPN", 3, "2025-12", ""), ("Bombay (Mumbai)", "IND", 1, "", ""), ("Lisbon", "PRT", 1, "", "Tram 28")]


def fill(T) -> None:
    """The settings, holidays and places of that person, into the server's database."""
    with T.db() as c:
        c.executemany("INSERT OR REPLACE INTO settings VALUES (?, ?)", [(k, json.dumps(v)) for k, v in SETTINGS.items()])
        c.executemany("INSERT OR REPLACE INTO holidays VALUES (?, ?)", HOLIDAYS)
        if not c.execute("SELECT 1 FROM visited").fetchone():
            c.executemany("INSERT INTO visited (place, country_iso, visits, last_visit, notes) VALUES (?, ?, ?, ?, ?)", VISITED)
    T.set_clock(T.load()[0])
    T.CHANGES += 1
