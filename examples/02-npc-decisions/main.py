"""NPC decisions: choose() turns game state into a reaction in one forward pass, with probabilities."""
import random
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

REACTIONS = ["Accepts the offer", "Makes a counter-offer", "Refuses and ends the conversation"]


def merchant_reaction(ai, discount_pct, reputation, mood, rng=random):
    # Hard limits are game design, not model judgement: rules decide the extremes, the model the grey zone.
    # (Left to itself, the model counter-offers even a known thief asking 60% off.)
    if discount_pct > 50:
        return ("Refuses and ends the conversation", None, "rule")
    # Game state goes into context as plain facts. The model does the judgement; the game owns the outcome.
    context = (f"A travelling merchant is haggling with the player.\n"
               f"Merchant mood: {mood}.\nPlayer reputation with the merchant: {reputation}.\n"
               f"The player offers {discount_pct}% below the asking price.")
    c = ai.choose("How does the merchant react?", REACTIONS, context=context)
    if c.coverage < 0.5:            # the model did not really answer: use a rule instead
        return ("Makes a counter-offer", c, "rule")
    # Sample instead of always taking the top option, so the same situation does not always play out the same.
    pick = rng.choices(range(len(REACTIONS)), weights=c.probabilities)[0]
    return (REACTIONS[pick], c, "sampled")


def main():
    ai = pi.connect(app_id="pi-examples", bundle_dir=BUNDLE)
    rng = random.Random(7)
    cases = [(5, "trusted friend", "cheerful"), (60, "known thief", "irritable"), (25, "stranger", "neutral")]
    tops = []
    for discount, rep, mood in cases:
        reaction, c, how = merchant_reaction(ai, discount, rep, mood, rng)
        if c is None:
            print(f"{discount:>2}% off, {rep}, {mood}: {reaction} ({how})")
            tops.append(reaction)
            continue
        probs = ", ".join(f"{o.split()[0]} {p:.2f}" for o, p in zip(REACTIONS, c.probabilities))
        print(f"{discount:>2}% off, {rep}, {mood}: {reaction} ({how}; top={c.option}; {probs}; coverage {c.coverage:.2f})")
        tops.append(c.option)
    assert tops[0] == REACTIONS[0], "a small discount from a friend should be accepted"
    assert tops[1] == REACTIONS[2], "the rule refuses more than 50% off"
    assert tops[2] != REACTIONS[0], "a stranger asking 25% off should not simply be accepted"
    print("OK")


if __name__ == "__main__":
    main()
