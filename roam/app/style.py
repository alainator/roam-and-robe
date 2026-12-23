"""Their travel style: what they tapped, what they wrote, and what they did on purpose (loved, not again, liked, skipped). Nothing is guessed: what's empty stays empty.
The text Claude gets about them is made by person.py, the worker's own module; the page shows it word for word ("What the AI gets")."""
from __future__ import annotations

STYLES = ("food", "nightlife", "festivals", "culture", "history", "art_design", "nature", "hiking", "beach", "adventure", "wildlife", "city", "road_trip", "wellness", "shopping", "sports", "music", "photography",
          "family", "romantic", "luxury", "backpacking", "slow", "offbeat")
ONE = {"pace": ("relaxed", "balanced", "packed"), "known": ("famous", "mix", "hidden"), "company": ("solo", "couple", "friends", "family", "varies"), "social": ("meet_people", "either", "keep_to_myself"),
       "walking": ("little", "some", "a_lot"), "spend": ("low", "middle", "high"), "crowds": ("fine", "avoid"), "drinks": ("yes", "some", "none")}
EMPTY = {"styles": []} | {k: "" for k in ONE} | {"diet": [], "access": ""}
WORDS = {"about": (3000, "About you"), "loves": (1500, "What you loved"), "dislikes": (1500, "What you don't want again"), "wish_list": (1500, "Your wish list")}


def line(v, n: int) -> str:
    return " ".join(str(v or "").split())[:n]


def clean(v) -> dict:
    v = v if isinstance(v, dict) else {}
    out = {"styles": list(dict.fromkeys(x for x in v.get("styles") or [] if x in STYLES)) if isinstance(v.get("styles"), list) else []}
    for k, words in ONE.items():
        x = v.get(k) or ""
        if x and x not in words:
            raise ValueError("Pick one of the list.")
        out[k] = x
    diet = v.get("diet") if isinstance(v.get("diet"), list) else str(v.get("diet") or "").split(",")
    out["diet"] = list(dict.fromkeys(line(x, 60) for x in diet if line(x, 60)))[:12]
    if len(str(v.get("access") or "")) > 500:
        raise ValueError("What you need: that's too long, at most 500 characters.")
    return out | {"access": str(v.get("access") or "").strip()}


def this_time(v) -> dict | None:
    """What's different for one search only: {"company", "styles", "text"}."""
    if not isinstance(v, dict):
        return None
    out = {"company": v.get("company") if v.get("company") in ONE["company"] else "", "styles": [x for x in v.get("styles") or [] if x in STYLES] if isinstance(v.get("styles"), list) else [], "text": line(v.get("text"), 300)}
    return out if any(out.values()) else None


def learned(c, off=()) -> list[dict]:
    """Only what they did on purpose: [{key, kind: loved | not_again | skipped, text, from}], the newest first. off: the entries they took out."""
    out = []
    for r in c.execute("SELECT trip_id, item, value, city FROM marks WHERE list='place' AND value IN ('loved', 'no') ORDER BY at DESC, item LIMIT 200"):
        out.append({"key": f"place|{r[0]}|{r[1]}", "kind": "loved" if r[2] == "loved" else "not_again", "text": f"{r[1]} ({r[3]})" if r[3] else r[1], "from": "place"})
    for r in c.execute("SELECT id, title, status, place FROM ideas WHERE status IN ('liked', 'planned', 'skip') ORDER BY id DESC LIMIT 200"):
        out.append({"key": f"idea|{r[0]}", "kind": "skipped" if r[2] == "skip" else "loved", "text": line(r[1], 160), "from": "idea"})
    return [x for x in out if x["key"] not in set(off)]


def lists(rows: list[dict]) -> dict:
    """The same as the worker gets it: {"loved": [...], "not_again": [...], "skipped": [...]}."""
    return {k: list(dict.fromkeys(x["text"] for x in rows if x["kind"] == k))[:40] for k in ("loved", "not_again", "skipped")}
