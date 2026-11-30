# NPC decisions with `choose()`

**Goal:** turn game state (mood, reputation, the player's offer) into an NPC reaction from a fixed list, fast
enough for gameplay, with probabilities the game can use.

**Run:** `python examples\02-npc-decisions\main.py`

## Calls and why

| Call | Why |
| --- | --- |
| `choose(question, options, context=…)` | One forward pass, ~25 ms on a GPU. It cannot return anything outside the list, and it gives a probability per option. |
| `c.probabilities` → `random.choices` | Sampling gives variety: the same situation does not always play out the same way, but unlikely reactions stay rare. |
| `c.coverage < 0.5` → rule | Coverage is how much of the model's answer landed on an option letter. Low coverage means it was confused; use a game rule. |

## Pattern

- **Rules decide the extremes, the model the grey zone.** Left alone, the model made a known thief asking 60% off
  a counter-offer (0.82), not a refusal. If an outcome is a design rule ("never more than 50% off"), put it in
  code before calling `choose()`.
- Write game state into `context` as short plain facts ("Player reputation: known thief").
- Keep options short, distinct and in the NPC's voice of action. 2–6 options work best (up to 26 allowed).
- The model judges; the game applies the consequence. Never let free text decide game state.

## Pitfalls

- Do not use `chat()` and string matching for decisions: slower, and it can answer something not on the list.
- Option order matters slightly. If you notice bias, shuffle options and map back.
- Yes/no reveals ("does the barkeep tell them?") lean towards "no": a test app saw p≈0.43 for "yes" even after
  the player paid twice. Put the conditions that should unlock a secret into rules; use the model for flavour.
- Take the top option (`c.option`) when you need determinism (tests, replays); sample when you want life.
