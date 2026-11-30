"""Command parser: free-text player commands -> game actions. choose() picks the verb, code finds the names,
json() only maps unusual wording onto a known place. Compared with one json() call for the whole command."""
import statistics
import time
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

PLACES = {"quay": ["harbour", "docks", "pier"], "tavern": ["pub", "inn", "bar"],
          "counting house": ["office"], "cellar": ["basement", "downstairs"]}
PLACE_DESCRIPTIONS = {"quay": "the waterfront where the boats and ships are moored",
                      "tavern": "the Drowned Lantern, where people drink and eat",
                      "counting house": "the office with the ledgers and the clerk's desk",
                      "cellar": "the storage room under the tavern"}
NPCS = {"Ida": ["harbourmaster"], "Tobin": ["barkeep", "innkeeper"], "Wren": ["clerk"]}

# Option texts: short, distinct, in the player's terms. Avoid nouns that also name places or people in the
# game (an option mentioning "harbour" pulled "go to the harbour" towards it in testing). Do use the game's
# own situation words: "Question someone about the crime" lost "what did you see last night?" to "Chat".
ACTIONS = [("Move somewhere else", "go"), ("Chat with someone", "talk"),
           ("Question someone about last night or the missing ledger", "interrogate"), ("Pay or bribe someone", "pay"),
           ("Search this place or pick something up", "search"), ("Read the notice board", "read"),
           ("Accuse someone of stealing the ledger", "accuse"), ("Look around", "look"),
           ("Check inventory or money", "inventory")]
KEYWORD_VERBS = {"go": "go", "walk": "go", "head": "go", "look": "look", "l": "look", "i": "inventory",
                 "inventory": "inventory", "read": "read"}


def find(names, text):
    low = text.lower()
    return next((k for k, aliases in names.items() if k.lower() in low or any(a in low for a in aliases)), None)


def parse(ai, line, here, people_here):
    """Returns (action, place, npc)."""
    words = line.lower().split()
    # 1. Unambiguous verbs are routed in code: no model call at all.
    action = KEYWORD_VERBS.get(words[0]) if words else "look"
    if action is None:
        # 2. The verb: one forward pass over a fixed list.
        c = ai.choose("What does the player want to do?", [o for o, _ in ACTIONS],
                      context=f"The player is at the {here}. People here: {', '.join(people_here) or 'nobody'}. "
                              f'The player types: "{line}"')
        action = ACTIONS[c.index][1] if c.coverage >= 0.5 else "look"
    # 3. Names: plain string matching against the game's own lists.
    npc = find(NPCS, line) or (people_here[0] if len(people_here) == 1 and action != "go" else None)
    place = find(PLACES, line) if action == "go" else None
    if action == "go" and place is None:
        # 4. Only unusual wording ("back where the boats are") goes to json(), with the places as an enum.
        places = "\n".join(f"- {k}: {v}" for k, v in PLACE_DESCRIPTIONS.items())
        place = ai.json(f'Places:\n{places}\n\nWhere does the player want to go? "{line}"',
                        {"type": "object", "properties": {"place": {"type": "string", "enum": list(PLACES)}},
                         "required": ["place"]}, max_tokens=20, today=False)["place"]
    return action, place, npc


def parse_with_json(ai, line, here, people_here):
    """The obvious alternative: one json() call for everything. Slower and less accurate (see README)."""
    schema = {"type": "object", "properties": {
        "action": {"type": "string", "enum": [a for _, a in ACTIONS]},
        "place": {"type": ["string", "null"], "enum": list(PLACES) + [None]},
        "npc": {"type": ["string", "null"], "enum": list(NPCS) + [None]}},
        "required": ["action", "place", "npc"]}
    places = "; ".join(f"{k}: {v}" for k, v in PLACE_DESCRIPTIONS.items())
    d = ai.json(f"Places: {places}.\nThe player is at the {here}. People here: {', '.join(people_here)}. "
                f"Command: {line}", schema,
                system="Turn a text adventure command into a game action. Use null for fields that do not apply.",
                max_tokens=60, today=False)
    return d["action"], d["place"], d["npc"]


CASES = [  # (command, where the player is, people there, expected (action, place, npc))
    ("go to the tavern", "quay", ["Ida"], ("go", "tavern", None)),
    ("head back where the boats are", "tavern", ["Tobin"], ("go", "quay", None)),
    ("let's check out the pub", "quay", ["Ida"], ("go", "tavern", None)),
    ("hello there, nice weather", "quay", ["Ida"], ("talk", None, "Ida")),
    ("what did you see last night?", "quay", ["Ida"], ("interrogate", None, "Ida")),
    ("ask Wren where the ledger went", "counting house", ["Wren"], ("interrogate", None, "Wren")),
    ("slip the barkeep a coin", "tavern", ["Tobin"], ("pay", None, "Tobin")),
    ("search behind the barrels", "cellar", [], ("search", None, None)),
    ("what does the board say?", "tavern", ["Tobin"], ("read", None, "Tobin")),
    ("Wren stole it, I'm sure", "counting house", ["Wren"], ("accuse", None, "Wren")),
    ("how much money do I have", "quay", ["Ida"], ("inventory", None, "Ida")),
    ("look", "cellar", [], ("look", None, None)),
]


def score(ai, fn):
    ok, times = 0, []
    for line, here, people, want in CASES:
        t = time.perf_counter()
        got = fn(ai, line, here, people)
        times.append(time.perf_counter() - t)
        # the place only matters for "go", the person only for actions aimed at someone
        hit = (got[0] == want[0] and (want[0] != "go" or got[1] == want[1])
               and (want[0] in ("go", "search", "look", "inventory", "read") or got[2] == want[2]))
        ok += hit
        if not hit:
            print(f"   miss: {line!r} -> {got}, expected {want}")
    return ok, statistics.median(times) * 1000


def main():
    ai = pi.connect(app_id="pi-examples", bundle_dir=BUNDLE)
    ai.warm()
    a_ok, a_ms = score(ai, parse)
    print(f"choose() + code: {a_ok}/{len(CASES)} correct, median {a_ms:.0f} ms")
    b_ok, b_ms = score(ai, parse_with_json)
    print(f"one json() call: {b_ok}/{len(CASES)} correct, median {b_ms:.0f} ms")
    assert a_ok >= len(CASES) - 1, "choose() + code should get (almost) every command right"
    print("OK")


if __name__ == "__main__":
    main()
