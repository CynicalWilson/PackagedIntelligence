# Support triage: classify, extract, in parallel

**Goal:** route incoming messages (support tickets, emails, chat) to the right queue, pull out the details a
human needs, and send uncertain cases to a person.

**Run:** `python examples\07-support-triage\main.py`

## Calls and why

| Call | Why |
| --- | --- |
| `choose(question, QUEUES, context=message)` | Classification in one forward pass (about 19 ms each), always a valid queue, with a confidence. |
| `c.probability < 0.6` → "Needs a human" | Low confidence is information. Do not force a guess. |
| `json(text, DETAILS)` | Urgency, order id and summary as typed fields. `["string", "null"]` lets the model say "no order id". |
| order id checked against the message | The model still invents ids for messages that have none. Code drops any id that is not in the text. |
| `ThreadPoolExecutor(max_workers=4)` | The host serves 4 requests in parallel. One shared client is thread-safe. |

## Pattern

- Classify first, then extract only what that class needs (no extraction for spam).
- Tune the confidence threshold on a few dozen real messages: count how often low-confidence items were right.
- Log the probabilities. They tell you which queues the model confuses.

## Pitfalls

- Invented values: in testing, messages without an order id came back with `"TICKET-20240521-001"` and `"N/A"`
  despite the nullable type and an instruction. Check every copied value (ids, emails, amounts) against the
  source text.
- Expect some misroutes with full confidence: "our whole team is locked out" went to "Technical problem" at
  1.00 instead of "Account and login". A high probability means the model is sure, not that it is right. Measure
  accuracy on your own messages before automating.
- `maxLength` cuts text mid-word rather than making the model write shorter. Ask for brevity in the prompt too.
- More than 4 workers just queue on the host; they do not go faster.
- Overlapping queue names ("Account" vs "Login problems") lower accuracy. Make them distinct, or merge them.
- For very high volume on CPU-only PCs, expect ~180 ms per `choose()`.
