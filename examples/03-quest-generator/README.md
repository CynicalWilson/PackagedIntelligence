# Quest generator with `json()`

**Goal:** generate side quests that only use NPCs, places and items that exist in the game, with rewards the
game controls.

**Run:** `python examples\03-quest-generator\main.py`

## Calls and why

| Call | Why |
| --- | --- |
| `json(prompt, QUEST_SCHEMA, temperature=0.9)` | A schema makes generation grammar-constrained: every reply parses and has every required key. High temperature for variety. |
| `enum` built from the game's lists | The model can only pick NPCs, places and items that exist. No invented content to clean up. |
| `minimum` / `maximum` / `maxLength` | Bounds keep numbers and text sizes playable. |
| reward computed in `reward_gold()` | Balance is game logic. The model never sets numbers that affect the economy. |

## Pattern

1. Build the schema at runtime from the game's data (items the player has unlocked, NPCs in this region).
2. Let the model fill in creative fields (`title`, `intro`) and pick from enums.
3. Compute everything balance-related in code, and validate before you spawn the quest.

## Pitfalls

- A schema guarantees shape, not sense. Check combinations your game cannot handle (for example "deliver" a
  quest item to the NPC who gives the quest).
- Raise `max_tokens` if objects are large; a cut-off reply raises `PIError` instead of returning broken JSON.
- Long enums (hundreds of items) work but make the prompt bigger. Filter to what is relevant first.
