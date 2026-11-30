# Invoice extraction with `json()`

**Goal:** turn an invoice (here German, with German number formats) into clean structured data and catch
extraction mistakes automatically.

**Run:** `python examples\04-invoice-extraction\main.py`

## Calls and why

| Call | Why |
| --- | --- |
| `json(text, SCHEMA, temperature=0)` | Grammar-constrained output with fixed keys and types. 98% of fields were correct in this project's tests. |
| `enum` for currency | Closed sets remove normalisation work. |
| date copied as written, converted in `parse_date()` | Reformatting is a calculation. Code does it reliably. |
| invoice number checked against the text | Catches values the model invented instead of copied. |
| line sum computed with `Decimal` in code | The model reads numbers well and adds them badly. Code checks that the lines add up to the total. |
| `today=False` | Dates here are in the document; today's date is irrelevant and would only add noise. |

## Pattern

- Instruct "copy values exactly; do not calculate anything". Extraction is reading, not maths.
- Cross-check extracted values against each other in code (sum of lines vs total, tax rate vs tax amount).
  On mismatch, send the document to a human instead of guessing.
- Works the same for receipts, order emails, forms, CVs: change the schema.

## Pitfalls

- **Do not ask the model to convert formats; copy, then convert in code.** Tested on this invoice: with
  `"description": "YYYY-MM-DD"` the model ignored the hint and copied `12.11.2026`. With
  `"pattern": "^[0-9]{4}-[0-9]{2}-[0-9]{2}$"` the grammar forced the shape, and the model filled it with
  scrambled digits: `1211-20-26`. A pattern guarantees the shape of a value, not that it is right. Copying the
  date as written and parsing it in code is reliable.
- Number formats: ask for plain numbers in the system prompt. `1.249,50` must become `1249.5`.
- Missing fields: make them `["string", "null"]` instead of required strings, or the model will invent a value
  to satisfy the schema.
- Do not ask for a summary when you need numbers: summaries drop specific figures. Extract, then phrase.
