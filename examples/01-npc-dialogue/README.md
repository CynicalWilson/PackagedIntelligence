# NPC dialogue

**Goal:** an NPC who answers the player in character, streams the reply like a typewriter, remembers the last
few exchanges and never invents facts about the world.

**Run:** `python examples\01-npc-dialogue\main.py`

## Calls and why

| Call | Why |
| --- | --- |
| `chat(messages=…, system=PERSONA, stream=True)` | Free text is the right tool for dialogue; streaming shows the first words in tens of milliseconds. |
| `warm()` when the dialogue opens | The host lets the model sleep after 5 idle minutes; waking takes ~1.5 s. Pay that before the player speaks. |
| `today=False` | A fantasy world has no real date. Grounding would add "Today is Monday, 2026-…" to the prompt. |
| `max_tokens` 80 on GPU, 40 on CPU | Short replies keep NPCs snappy; CPU is ~10x slower. |

## Pattern

- Everything the NPC may say about the world goes in the persona (`system`). Say "never invent prices or
  places". The model can only be as consistent as the facts it is given.
- Keep the persona text identical between calls: the server caches it, so long personas cost almost nothing.
- Send only the last N turns (`max_turns=6` here). Older turns slow every reply and dilute the persona.

## Pitfalls

- Facts come back paraphrased: in testing, "15 gold" in the persona came back as "fifteen gold". Fine for
  flavour; if the player must see an exact figure, show it in the UI from game data. Passing it to the model as
  a fact is not enough: in [08](../08-csharp-shopkeeper) "68 gold" once came back as "six gold".
- Do not parse the reply for game effects ("did she agree?"). Use `choose()` for decisions
  ([02](../02-npc-decisions)) and `json()` for intents ([08](../08-csharp-shopkeeper)).
- Temperature 0.7–0.9 gives variety. Use 0 only when you need repeatable output.
- One client per app; it is thread-safe. Several NPCs can talk at once (4 parallel slots).
