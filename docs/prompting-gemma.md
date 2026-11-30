# Using Gemma 4 E2B well

Gemma 4 E2B is small (about 2.3 billion parameters active per token) and fast. It is good at short,
well-framed tasks and weak at a few specific things. The rule of thumb: **let the model do language, let your
code do arithmetic, dates and formats.** The SDKs already do some of this for you.

## What it is good and bad at

From this project's evaluation on an RTX 4090 (20–40 items per task, written and graded by the project, so
treat a few points either way as noise):

| Task | Result | Use it for |
| --- | --- | --- |
| Pull fields out of invoices and emails as JSON | 98% of fields correct | forms, imports, receipts |
| Sort commands, emails, sentiment | 92%, about 19 ms each with `choose()` | routing, triage, NPC reactions |
| Find a fact buried in a long document | every time, up to 100k tokens | search, "where does it say…" |
| Answer from a help manual when the answer is there | every question | in-app help |
| Write a long guide (1,000+ tokens) | coherent, no looping, about 4 s | lore, descriptions, drafts |
| Pick the right app function and arguments | 84% plain, **94% with SDK date grounding** | assistants, command bars |
| Say exactly "NOT_IN_DOCUMENT" when told to | often ignores it | use `answer()` instead |
| Trick questions near a similar fact | 2 confident wrong answers | use `answer()` with `strict=True` |
| Short summaries | drop specific numbers | ask for the numbers explicitly or extract them with `json()` |
| German | 73% vs 93% in English | prefer English prompts; keep German UI text short and simple |

## Patterns

### Personas and NPC lines

Put the persona and the rules in `system`, keep it stable, and cap the length:

```python
persona = ("You are Brenna, the blacksmith of Elmstead. Gruff, honest, proud of her work. "
           "Reply in at most two short sentences. Never mention being an AI.")
ai.chat(player_line, system=persona, max_tokens=60, temperature=0.8)
```

A system prompt that stays the same is processed once and then reused from the server's cache, so long
personas cost almost nothing after the first line. On CPU, lower `max_tokens` (about 40): generation is ~10x
slower there. Check `ai.backend`.

### Decisions: use `choose()`, not free text

`choose()` reads the model's probabilities for each option letter in one forward pass. It is faster (25 ms vs
150+ ms), cannot produce an invalid answer, and gives you probabilities you can use:

```python
c = ai.choose("How does the merchant react to the haggling?",
              ["Accepts the offer", "Counter-offers", "Refuses and turns away"],
              context=f"Merchant mood: {mood}. Player reputation: {rep}. Offer: 40% below price.")
if c.coverage < 0.5:           # the model did not really answer with a letter
    fall_back_to_rules()
reaction = random.choices(range(3), weights=c.probabilities)[0]   # sample for variety
```

Keep options short and distinct. Up to 26 are supported; 2–6 work best.

Pitfalls found by testing apps built on this package:

- **Option texts attract words they share with the input.** "go to the quay" was classified as "Ask about
  harbour notices" because both mentioned the harbour. Route unambiguous keywords in code first, and keep option
  texts free of nouns that name places or people in your data.
- **Write options in the situation's own words.** "Question someone about the crime" lost "what did you see last
  night?" to "Chat"; "Question someone about last night or the missing ledger" got it.
- **Yes/no reveals lean towards "no".** "Does the barkeep tell them?" stayed at p≈0.43 even after the player paid
  him twice. Decide reveals that depend on game state with rules, and use `choose()` for the grey zone only.

### Commands: `choose()` + code, not one big `json()`

To turn free-text commands into actions, let `choose()` pick the verb from short action descriptions, match
names and places in code, and call `json()` only for what code cannot map (unusual place wording). On
[recipe 09](../examples/09-command-parser) this was 12/12 correct at ~23 ms, against 9/12 at ~235 ms for one
`json()` call with action, place and person fields. A test app with a five-field schema saw 7/12 at 610 ms.

### Structured output: always give a schema

`json()` with a schema constrains generation with a grammar, so the reply always parses and has the right
keys and types. Use `enum` for closed sets and `required` for every key you read.

```python
schema = {"type": "object", "properties": {
    "intent": {"type": "string", "enum": ["buy", "sell", "ask_quest", "small_talk"]},
    "item": {"type": "string"}, "quantity": {"type": "integer"}},
    "required": ["intent"]}
```

A schema guarantees the *shape*, not the *truth*. Validate values that matter (prices, ids) in code.

`json()` costs time per output token, not per call: every required field is generated, and the model fills
fields it has nothing for, often by echoing the input. Keep schemas to the fields you need, make optional ones
nullable, and split one big extraction into smaller calls when latency matters. Which keywords are enforced:
[reference-python.md](reference-python.md#json-schema-support).

### Questions about documents: use `answer()`

`answer()` asks for the supporting sentence, the answer and a found flag as JSON, then checks in code that the
sentence really is in the document. When the model invents or borrows an answer, the quote does not match and
you get the exact `not_found` string you chose. That covers both weaknesses in the table above.

### Dates

The model often fails to work out "Friday" or "in two hours" even when told today's date. The SDKs fix this
before the text reaches it (on by default):

| User writes | Model sees |
| --- | --- |
| remind me on Friday | remind me on Friday (2026-12-04) |
| in two hours | at 2026-11-29T16:00 |
| in 3 days | on 2026-12-02 |
| übermorgen um 10 | übermorgen (2026-12-01) um 10 |
| vor 2 Tagen | am 2026-11-27 |

They also add `Today is Sunday, 2026-11-29, 14:00.` to the system prompt. Offsets are *replaced* rather than
annotated, because the model otherwise adds the offset a second time. English and German are supported.

**What is resolved** (examples for Monday 2026-11-30):

| Kind | English | German | Becomes |
| --- | --- | --- | --- |
| named day | Friday, on Friday, this/coming Friday, **next Friday** | Freitag, am Freitag, nächsten/kommenden Freitag | `Friday (2026-12-04)` |
| day of a week | Friday next week, Friday of next week, next week (on) Friday, Friday this week | Freitag nächste Woche, nächste Woche (am) Freitag | `Friday 2026-12-11` |
| weeks from a day | a week from Friday, two weeks from today/tomorrow | eine Woche nach Freitag, zwei Wochen ab heute | `Friday 2026-12-11` |
| a whole week | next week, this week, coming week | nächste Woche, diese Woche | `next week (week of 2026-12-07)` |
| fixed words | today, tonight, tomorrow, the day after tomorrow, yesterday, the day before yesterday | heute, morgen, übermorgen, gestern, vorgestern | `tomorrow (2026-12-01)` |
| offsets | in 3 days, in two weeks, 2 days ago | in drei Tagen, in zwei Wochen, vor 2 Tagen | `on 2026-12-03` / `am 2026-12-03` |
| time offsets (need a time of day) | in two hours, in 30 minutes, in half an hour | in zwei Stunden, in einer halben Stunde | `at 2026-11-30T16:00` |
| month and day | Dec 5, December 5th 2026, 5th of December | 5. Dezember | `Dec 5 (2026-12-05)` |

Rules worth knowing:

- **"next Friday" means the coming Friday**, also on a Monday (2026-12-04 above), and so does "nächsten Freitag".
  "Friday next week" is the Friday of next week. A named day is never today: "Monday" said on a Monday is in
  7 days. If your users mean otherwise, change `_upcoming` / `Upcoming`, or ask them.
- Weeks start on Monday.
- **Not resolved** (passed to the model unchanged, so validate its answer): end of the month, next month,
  the weekend, in the evening, around Easter, numeric dates like 12/05, and anything not in the table.
- Any calendar works, including historical or fictional ones: `ground_dates("tomorrow", now=date(1847, 3, 14))`
  gives 1847-03-15. Pass your world's date as `today=` (Python) / `ChatOptions.Now` (C#), or switch grounding off.
- `pi.find_dates(text)` / `Dates.Find(text, now)` return what was recognised, so your app can show or check it.

### Numbers

Do arithmetic in code. Ask the model to extract the numbers (`json()`), compute, then let it phrase the
result if you need prose.

### Long documents

The default context is 32,768 tokens, shared by the 4 parallel slots; a single request can use all of it if
the others are idle. Reading is fast (about 38,000 tokens/s for short prompts and still 22,000 tokens/s at 100k
on a 4090), so a 30k-token document takes about a second. Check sizes with `/tokenize` first. For longer
documents raise `server.ctx` in `package.json`: graphics memory is about 2.5 GB at 32k, 3.1 GB at 64k and
4.3 GB at 128k.

### Thinking mode

Thinking is switched off in the host (`--reasoning-budget 0`) because it costs seconds and helped little on
these tasks. The SDKs always send `enable_thinking: false`.
