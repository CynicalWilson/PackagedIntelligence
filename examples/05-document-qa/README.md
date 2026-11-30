# Document Q&A with `answer()`

**Goal:** in-app help that answers from a manual and says "I don't know" exactly when the manual does not say,
including for trick questions about similar facts.

**Run:** `python examples\05-document-qa\main.py`

## Calls and why

| Call | Why |
| --- | --- |
| `answer(question, document)` | Returns the answer, or exactly `NOT_IN_DOCUMENT` when the document has none. |
| `strict=True` (default) | The model must quote its evidence; code checks the quote really is in the document. A made-up or borrowed answer fails the check. |
| `detailed=True` | Also returns `.found` and `.evidence`, so the UI can show the source sentence. |

## Pattern

- Map `NOT_IN_DOCUMENT` to a UI message ("The manual doesn't cover that") or a hand-off to support.
- Show the evidence quote next to the answer. Users trust answers they can check.
- Documents up to ~30k tokens fit in one request and take about a second on a GPU. Split larger ones by section
  and ask the most relevant section (or use `choose()` to pick the section first).

## Pitfalls

- Do not ask `chat()` to "say NOT_IN_DOCUMENT if unsure": the model often ignores that instruction.
- A trick question near a similar fact ("watts of the toaster" in a kettle manual) is where the plain model
  answers confidently and wrongly. `answer()` returned `NOT_IN_DOCUMENT` for it in testing; when the model does
  borrow a fact, the evidence check is the second line of defence. It cannot catch a real quote used for the
  wrong question, so keep documents focused on one product or topic.
- Keep the document as plain text. Strip HTML and boilerplate first.
