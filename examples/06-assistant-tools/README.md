# Assistant with tool calls and dates

**Goal:** a command bar or voice assistant that turns "remind me to call the dentist on Friday" into a real
function call with a real date, and runs it safely.

**Run:** `python examples\06-assistant-tools\main.py`

## Calls and why

| Call | Why |
| --- | --- |
| `call_tools(request, TOOLS, today=now)` | Returns `ToolCall(name, arguments)` objects in the OpenAI tools format. |
| date grounding (on by default) | The SDK rewrites "Friday", "tomorrow", "in two hours" to absolute dates before the model sees them. Accuracy went from 84% to 94% on this project's set. |
| `today=now` | Pins "now" so results are repeatable. In a real app leave it out and the PC clock is used. |
| handler dict + `try/except` | The app, not the model, executes. Unknown functions and bad arguments are rejected, not run. |

## Pattern

- Describe each parameter's format in its `description` ("YYYY-MM-DD", "HH:MM, 24-hour"). Descriptions
  are hints, not guarantees: parse and check formats in the handler (this recipe's `create_reminder` parses
  the date and rejects the call if that fails).
- Validate arguments in the handler (parse the date, check ids exist) before doing anything.
- Confirm destructive actions (delete, send, pay) with the user before executing.

## Pitfalls

- Do not resolve dates in your own prompt text ("today is …, so Friday is …"). The SDK does it correctly,
  including German ("übermorgen", "in drei Tagen").
- Many similar tools confuse a small model. Keep the list short and the names distinct, or route first with
  `choose()` and then offer only that area's tools.
- With the HTTP API you must do the date grounding yourself (see the README's agent rules).
