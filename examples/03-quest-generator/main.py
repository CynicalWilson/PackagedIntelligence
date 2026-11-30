"""Quest generation: json() with a schema built from the game's own data, then validation in code."""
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

# The game owns these lists. Putting them in the schema as enums means the model cannot invent an NPC,
# a place or an item that does not exist.
NPCS = ["Brenna the blacksmith", "Old Tomas", "Captain Ilse", "Mira the herbalist"]
PLACES = ["the old mine", "Elmstead market", "the river ford", "the watchtower"]
ITEMS = ["iron ingot", "healing herb", "wolf pelt", "lost ring", "sealed letter"]

QUEST_SCHEMA = {
    "type": "object",
    "properties": {
        "title": {"type": "string", "maxLength": 40},
        "giver": {"type": "string", "enum": NPCS},
        "location": {"type": "string", "enum": PLACES},
        "objective": {"type": "string", "enum": ["fetch", "deliver", "investigate"]},
        "item": {"type": "string", "enum": ITEMS},
        "quantity": {"type": "integer", "minimum": 1, "maximum": 10},
        "intro": {"type": "string", "maxLength": 300},
    },
    "required": ["title", "giver", "location", "objective", "item", "quantity", "intro"],
}


def reward_gold(quest, player_level):
    # Balance is game logic, not model output: compute it in code.
    base = {"fetch": 10, "deliver": 8, "investigate": 20}[quest["objective"]]
    return base * quest["quantity"] + 5 * player_level


def make_quest(ai, player_level, hint):
    q = ai.json(f"Player level {player_level}. Hint: {hint}", QUEST_SCHEMA,
                system="You design short side quests for a medieval village RPG. The intro is 1-2 sentences "
                       "spoken by the quest giver.", temperature=0.9, today=False, max_tokens=400)
    q["reward_gold"] = reward_gold(q, player_level)
    return q


def main():
    ai = pi.connect(app_id="pi-examples", bundle_dir=BUNDLE)
    for level, hint in [(3, "something about wolves"), (8, "a secret at the watchtower")]:
        q = make_quest(ai, level, hint)
        print(q)
        assert q["giver"] in NPCS and q["location"] in PLACES and q["item"] in ITEMS
        assert 1 <= q["quantity"] <= 10 and q["intro"]
    print("OK")


if __name__ == "__main__":
    main()
