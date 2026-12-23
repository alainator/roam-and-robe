#!/usr/bin/env python3
"""The lock on the unattended look into their Gmail (deals.py). Claude Code runs this before and after every tool it wants to use there:
only the searches below, word for word, and only mail that such a search found and that comes from one of the two senders. Anything else is refused.
  mailguard.py before|after FILE      (FILE: the ids that may be opened in this run; the hook's JSON comes on stdin)"""
import json, pathlib, sys

SENDERS = tuple("@".join(x) for x in (("hello", "deals.going.com"), ("noreply-travel", "google.com")))   # Going's deals, Google Flights' price alerts
SEARCHES = tuple(f"from:{s} newer_than:3d" for s in SENDERS)
GMAIL = "mcp__claude_ai_Gmail__"


def may(tool: str, given: dict, known: set) -> str:
    """"" when it's allowed, else why not."""
    if tool == "StructuredOutput":
        return ""
    if tool == GMAIL + "search_threads":
        return "" if " ".join(str(given.get("query") or "").split()) in SEARCHES and not given.get("includeTrash") else "Only these searches: " + " | ".join(SEARCHES)
    if tool in (GMAIL + "get_thread", GMAIL + "get_message"):
        i = str(given.get("threadId") or given.get("messageId") or given.get("id") or "")
        return "" if i and i in known else "Only mail that one of the allowed searches found."
    return "Not in this job."


def found(answer) -> set:
    """The ids in a search's answer whose every message comes from one of the senders."""
    while isinstance(answer, (str, list)):
        if isinstance(answer, str):
            try:
                answer = json.loads(answer)
            except ValueError:
                return set()
        else:
            answer = next((x.get("text") for x in answer if isinstance(x, dict) and x.get("text")), None)
    if isinstance(answer, dict) and "threads" not in answer:
        return found(answer.get("structuredContent") or answer.get("content")) if answer.get("structuredContent") or answer.get("content") else set()
    out = set()
    for t in answer.get("threads") or [] if isinstance(answer, dict) else []:
        m = t.get("messages") or []
        if m and all(str(x.get("sender") or "").lower() in SENDERS for x in m):
            out |= {t["id"], *(x["id"] for x in m)}
    return out


def main() -> None:
    way, f, d = sys.argv[1], pathlib.Path(sys.argv[2]), json.load(sys.stdin)
    known = set(f.read_text().split()) if f.exists() else set()
    if way == "after":
        if d.get("tool_name") == GMAIL + "search_threads":
            q = " ".join(str((d.get("tool_input") or {}).get("query") or "").split())   # (the search itself is noted too: proof that somebody looked)
            f.write_text("\n".join(sorted(known | found(d.get("tool_response")) | ({f"searched:{SEARCHES.index(q)}"} if q in SEARCHES else set()))))
        return
    no = may(d.get("tool_name") or "", d.get("tool_input") or {}, known)
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny" if no else "allow", "permissionDecisionReason": no}}))


if __name__ == "__main__":
    try:
        main()
    except Exception as e:   # (whatever goes wrong: closed)
        print(f"mailguard: {type(e).__name__}", file=sys.stderr)
        sys.exit(2)
