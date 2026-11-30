# Shopkeeper NPC in C# and Unity

**Goal:** a shop NPC that understands what the player wants, decides how to react to haggling, and speaks a
line, while prices and gold stay in game code. One brain class, used by a console test and a Unity script.

**Run (console):** `dotnet run --project examples\08-csharp-shopkeeper -- <path to pi bundle>`
(defaults to `PI_BUNDLE`, then `dist\pi` in this repo)

| File | What it is |
| --- | --- |
| `ShopkeeperBrain.cs` | Plain C# using the SDK. Copy it into a Unity project unchanged. |
| `Program.cs` | Console runner with checks; exit code 0 means everything passed. |
| `Unity/ShopkeeperNpc.cs` | `AIService` (connect once, keep the client) and a `ShopkeeperNpc` MonoBehaviour. Not compiled here: it needs UnityEngine. |

## Calls and why

| Call | Why |
| --- | --- |
| `JsonAsync(line, schema)` with the shop's items as an `enum` | Turns "three health potions, please" into `{intent: buy, item: health potion, quantity: 3}`. The model cannot name an item the shop does not sell. |
| rule check, then `ChooseAsync(question, reactions, context)` | Design limits (more than 50% off, very bad reputation) are refused in code. The rest is decided by the model in ~25 ms, from a fixed list, with a probability. `Coverage < 0.5` falls back to a rule. |
| `StreamChatAsync` with the facts in `System` | The model phrases a line around facts the game decided. Prices are shown by the UI, not spoken. |
| `ShopkeeperBrain.Total()` | Price maths in code. |
| `WarmAsync()` when the player approaches | Hides the 1.5 s wake-up after idle sleep. |
| `GroundDates = false` | A fantasy shop has no real date. |

## Unity setup

1. Copy `sdk/csharp/PackagedIntelligence/*.cs` to `Assets/Plugins/PackagedIntelligence/`.
2. Copy `ShopkeeperBrain.cs` and `Unity/ShopkeeperNpc.cs` into `Assets/Scripts/`.
3. Put the bundle in `Assets/StreamingAssets/pi/`.
4. Add `AIService` to a bootstrap object; add `ShopkeeperNpc` to the NPC with a trigger collider, a `Text`
   and an `InputField`, and call `OnPlayerSubmit` from the input's submit event.

## Pitfalls

- **Do not route exact numbers through generated text.** Given "3 health potions cost 68 gold" as a fact to
  mention, the model said "68 gold" in one run, "sixty-eight gold" in another and **"six gold"** in a third.
  The game shows prices in the UI and tells the model not to mention amounts; the test checks it doesn't.
- Left alone, the model is lenient: it offered a known thief half of a 70% discount. Hard limits belong in code
  before the model is asked (same lesson as [02](../02-npc-decisions)).
- After `await`, Unity continues on the main thread, so UI updates in the stream callback are safe.
- Cancel the stream (`CancellationTokenSource`) when the player walks away or opens another dialogue.
- If `ConnectAsync` throws, keep the game playable with scripted lines. The Unity script does this.
- The Unity script has not been run inside a Unity project yet; the brain it uses is tested by the console runner.
