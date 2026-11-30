"""Assistant with tool calls: call_tools() picks the function, the SDK resolves dates, code executes."""
import datetime as dt
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
try:
    import packaged_intelligence as pi
except ImportError:  # running from a clone without pip install
    sys.path.insert(0, str(ROOT / "sdk" / "python"))
    import packaged_intelligence as pi

# The bundle: PI_BUNDLE, else the one build_bundle.py writes to dist\pi in this repo.
BUNDLE = os.environ.get("PI_BUNDLE") or str(ROOT / "dist" / "pi")

TOOLS = [
    {"type": "function", "function": {
        "name": "create_reminder", "description": "Create a reminder for the user",
        "parameters": {"type": "object", "properties": {
            "text": {"type": "string"},
            "date": {"type": "string", "description": "YYYY-MM-DD"},
            "time": {"type": "string", "description": "HH:MM, 24-hour, if the user gave one"}},
            "required": ["text", "date"]}}},
    {"type": "function", "function": {
        "name": "set_timer", "description": "Start a countdown timer",
        "parameters": {"type": "object", "properties": {"minutes": {"type": "integer", "minimum": 1}},
                       "required": ["minutes"]}}},
    {"type": "function", "function": {
        "name": "search_notes", "description": "Search the user's notes",
        "parameters": {"type": "object", "properties": {"query": {"type": "string"}}, "required": ["query"]}}},
]


# Your app's real functions. Validate arguments here: the schema guarantees the shape, not the sense.
def create_reminder(text, date, time=None):
    dt.date.fromisoformat(date)
    return f"reminder '{text}' on {date}" + (f" at {time}" if time else "")


def set_timer(minutes):
    return f"timer {minutes} min"


def search_notes(query):
    return f"searched notes for '{query}'"


HANDLERS = {"create_reminder": create_reminder, "set_timer": set_timer, "search_notes": search_notes}


def run(ai, request, now):
    calls = ai.call_tools(request, TOOLS, today=now,
                          system="You control a personal assistant app. Call exactly one function.")
    results = []
    for c in calls:
        fn = HANDLERS.get(c.name)
        if fn is None:
            results.append(f"unknown function {c.name}")
            continue
        try:
            results.append(fn(**c.arguments))
        except (TypeError, ValueError) as e:
            results.append(f"rejected {c.name}{c.arguments}: {e}")
    return calls, results


def main():
    ai = pi.connect(app_id="pi-examples", bundle_dir=BUNDLE)
    now = dt.datetime(2026, 11, 30, 14, 5)   # Monday. Pinned so the checks below are repeatable.
    cases = [("Remind me to call the dentist on Friday", "create_reminder", {"date": "2026-12-04"}),
             ("remind me to take out the bins tomorrow at 7", "create_reminder", {"date": "2026-12-01"}),
             ("Set a timer for 12 minutes", "set_timer", {"minutes": 12}),
             ("Find my notes about the tax return", "search_notes", {})]
    for text, want_fn, want_args in cases:
        calls, results = run(ai, text, now)
        print(f"{text!r} -> {[(c.name, c.arguments) for c in calls]} -> {results}")
        assert calls and calls[0].name == want_fn, calls
        for k, v in want_args.items():
            assert calls[0].arguments.get(k) == v, (k, calls[0].arguments)
    print("OK")


if __name__ == "__main__":
    main()
