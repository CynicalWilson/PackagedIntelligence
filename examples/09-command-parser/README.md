# Command parser: `choose()` + code

**Goal:** turn free-text commands ("slip the barkeep a coin", "head back where the boats are") into game actions
fast and reliably. The same pattern fits command bars and chat-driven app actions.

**Run:** `python examples\09-command-parser\main.py` (prints both approaches side by side)

## Result on this recipe's 12 commands (RTX 4090, three runs)

| Approach | Correct | Median time |
| --- | --- | --- |
| `choose()` for the verb + names found in code + `json()` only for unusual place wording | **12/12** | **~23 ms** |
| one `json()` call with action, place and person in a schema | 9/12 | ~235 ms |

An independent test app reported the same shape: 12/12 at 35 ms versus 7/12 at 610 ms with a five-field schema.

## Calls and why

| Step | Why |
| --- | --- |
| unambiguous verbs (`go`, `look`, `i`) routed in code | No model call. Also protects against an option text pulling a clear command elsewhere. |
| `choose(question, action_descriptions, context=…)` | One forward pass for the verb. It cannot return an action that does not exist. |
| names and places matched in code against the game's lists | String matching is exact and free. The model is only asked what code cannot decide. |
| `json()` with the place list as an `enum`, plus a one-line description per place | Only for wording like "where the boats are". The descriptions are what let the model map it. |
| `coverage < 0.5` → keyword fallback | The model did not really pick an option. |

## Pattern

1. Write each action as a short description **in the game's own words**. "Question someone about last night
   or the missing ledger" beat "Question someone about the crime", which lost "what did you see last night?"
   to "Chat". "Read the notice board" beat "Read the notices" for "what does the board say?".
2. Keep option texts free of nouns that also name places or people. An option mentioning "harbour" pulled
   "go to the quay" towards it in the dogfood app.
3. Put the situation in `context`: where the player is and who is there.
4. Find entities in code first; ask the model only for what is left.

## Pitfalls

- One `json()` call for everything is slower (it generates every field token by token) and less accurate:
  it confused "ask Wren where the ledger went" with chatting, a bribe with questioning, and an accusation with
  questioning.
- `choose()` reads one token, so it cannot extract anything. Pair it with code or a tiny `json()`.
- Measure on your own commands. Twelve test lines are enough to see which option texts need rewording.
