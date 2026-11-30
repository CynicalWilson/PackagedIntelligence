# Examples

Small, runnable recipes for the common ways to use PackagedIntelligence. Each folder has a `README.md` (goal,
which calls and why, pattern, pitfalls) and a program that checks its own results, so you can run it to confirm
your setup and copy it as a starting point.

**For AI agents:** read the README of every recipe close to your task before planning the integration. They show
which SDK call fits which job and where the model needs code around it. The rules behind them are in the main
[README → For AI agents](../README.md#for-ai-agents).

| # | Recipe | Kind | Main calls | Shows |
| --- | --- | --- | --- | --- |
| 01 | [NPC dialogue](01-npc-dialogue) | game | `chat(stream=True)`, `warm()` | persona in `system`, short history, streaming, no invented facts |
| 02 | [NPC decisions](02-npc-decisions) | game | `choose()` | game state as context, sampling by probability, low-coverage fallback |
| 03 | [Quest generator](03-quest-generator) | game | `json()` | schema enums built from game data, balance computed in code |
| 04 | [Invoice extraction](04-invoice-extraction) | app | `json()` | German formats to clean data, arithmetic cross-check in code |
| 05 | [Document Q&A](05-document-qa) | app | `answer()` | exact "not found", evidence quotes, trick questions |
| 06 | [Assistant with tools](06-assistant-tools) | app | `call_tools()` | relative dates resolved by the SDK, safe dispatch to app functions |
| 07 | [Support triage](07-support-triage) | app | `choose()` + `json()` | classify then extract, confidence threshold, 4 requests in parallel |
| 08 | [Shopkeeper in C# / Unity](08-csharp-shopkeeper) | game | `JsonAsync`, `ChooseAsync`, `StreamChatAsync` | one brain class for a console test and a Unity MonoBehaviour |
| 09 | [Command parser](09-command-parser) | game / app | `choose()` + code, small `json()` | 12/12 at ~23 ms vs 9/12 at ~235 ms for one big `json()` |

## Running them

You need a built bundle (see the main README, step 1). The examples look for `PI_BUNDLE`, then `dist\pi` in this
repository. They import the SDK from `sdk/python` if it is not pip-installed.

```powershell
python examples\run_all.py                      # every example; prints a pass/fail table
python examples\02-npc-decisions\main.py        # one example
dotnet run --project examples\08-csharp-shopkeeper
```

Each program prints what it did and ends with `OK`; any failed check exits with an error. Results depend on the
model, so a check can occasionally fail on a borderline case. The README of each recipe says which behaviour it
relies on.

## Adding a recipe

Keep it to one file that runs on its own, check the outcome in code, and write the README with the same four
parts: goal, calls and why, pattern, pitfalls. Add it to the table above and to `run_all.py`.
