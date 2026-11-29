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
For a game world with its own calendar, pass `today=` / `Now =` or switch grounding off.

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
