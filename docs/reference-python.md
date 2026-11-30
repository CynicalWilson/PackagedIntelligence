# Python reference

`import packaged_intelligence as pi` — standard library only, Python 3.9+.

## `pi.connect(app_id=None, bundle_dir=None, *, timeout=180, fetch=False, ground_dates=True) -> Client`

Finds the shared host, installing from `bundle_dir` and starting it if needed.

| Argument | Meaning |
| --- | --- |
| `app_id` | Stable id for your app. Registers it in the store so uninstalling other apps keeps the model. |
| `bundle_dir` | Your shipped `pi` folder. Default: `PI_BUNDLE`, else `pi` next to the program. With no bundle, an already running host is used. |
| `timeout` | Seconds to wait for the model to load. |
| `fetch` | Download missing models (slim bundles) instead of failing. |
| `ground_dates` | Resolve relative dates in user messages (see [prompting-gemma.md](prompting-gemma.md#dates)). |

Raises `pi.HostUnavailable` with a readable reason when it cannot.

## `Client`

### `chat(prompt=None, *, messages=None, system=None, max_tokens=256, temperature=0.7, stop=None, stream=False, today=None, **extra)`

Returns the reply text, or an iterator of text pieces when `stream=True`.
`messages` is an OpenAI-style list (`{"role": "user"|"assistant"|"system", "content": str}`); `prompt` is
appended as a user message. `today` pins "now" for date grounding (`date` or `datetime`); `False` switches it
off for this call. `**extra` goes to llama-server unchanged (`top_p`, `seed`, `repeat_penalty`, …).

### `json(prompt=None, schema=None, *, messages=None, system=None, max_tokens=1024, temperature=0.0, today=None, **extra)`

Returns the parsed JSON value. With `schema` (a JSON Schema dict) the output is grammar-constrained to it.
Raises `PIError` if the reply was cut off by `max_tokens`.

#### JSON Schema support

Measured on v0.1.1 by asking for output each keyword forbids (llama.cpp b12844 grammar conversion). "Enforced"
means the output always has that shape; it never means the content is right.

| Keyword | Enforced | Note |
| --- | --- | --- |
| `type` (single or list, including `"null"`) | yes | `["string", "null"]` allows null but the model may still fill the field |
| `enum`, `const` | yes | `null` inside an `enum` works |
| `properties`, `required`, optional keys | yes | optional keys may be left out |
| `additionalProperties: false` | yes | |
| nested objects, `items`, arrays of objects | yes | |
| `minItems`, `maxItems` | yes | |
| `minLength`, `maxLength` | yes | text is cut, not shortened: ask for brevity in the prompt too |
| `pattern` | yes | shape only: an ISO pattern on a German date gave `1211-20-26` |
| `format`: `date`, `date-time`, `uuid` | yes | shape only (`date-time` gave the year 3333) |
| `anyOf`, `oneOf` | yes | |
| `$ref` / `$defs` | yes | |
| `minimum` / `maximum` on `integer` | yes | |
| `minimum` / `maximum` on `number` | **no** | asked for 42.5 with maximum 1, got 42.5: check in code |
| `multipleOf` | **no** | |
| `uniqueItems` | **no** | |

The C# `JsonAsync` / `JsonStringAsync` and the HTTP `response_format` use the same conversion.

### `choose(question, options, *, context=None, system=None) -> Choice`

One forward pass, no generation. `options`: 2–26 strings.

| `Choice` field | Meaning |
| --- | --- |
| `index`, `option` | the most likely option |
| `probability` | its probability (options sum to 1) |
| `probabilities` | one per option, in order |
| `coverage` | share of the model's raw next-token probability that fell on option letters; below ~0.5, treat as "unsure" |

### `answer(question, document, *, not_found="NOT_IN_DOCUMENT", strict=True, system=None, max_tokens=400, detailed=False)`

Returns the answer text, or exactly `not_found`. With `strict`, an answer whose quoted evidence is not in the
document is treated as not found. `detailed=True` returns an `Answer(text, found, evidence, raw)`.

### `call_tools(prompt=None, tools=(), *, messages=None, system=None, max_tokens=512, today=None, required=True, **extra) -> list[ToolCall]`

`tools` in OpenAI format. `required=False` lets the model answer without calling a tool (then the list is
empty). Each `ToolCall` has `name`, `arguments` (dict) and `id`.

### `warm() -> float`

Wakes the model if it went to sleep after 5 idle minutes. Returns the seconds it took (≈0.01 awake, ≈1.5 asleep).

### `complete(prompt, **params) -> dict`

Raw `/completion` call: no chat template, full control (`n_predict`, `grammar`, `n_probs`, …).

### Other members

| Member | Meaning |
| --- | --- |
| `backend` | `"cuda"`, `"vulkan"` or `"cpu"` |
| `info` | the host.json dict (base_url, device_name, ctx, parallel, …) |
| `health()` | `True` if the host answers |
| `reconnect()` | re-run ensure (done automatically once per failed request) |
| `ground_dates` | toggle date grounding for this client |

## Module functions

| Function | Meaning |
| --- | --- |
| `pi.ground_dates(text, now=None)` | the grounding the client applies, usable on its own |
| `pi.find_dates(text, now=None)` | list of `(start, end, text, date_or_datetime, is_offset)` |
| `pi.today_line(now=None)` | `"Today is Sunday, 2026-11-29, 14:00."` |
| `pi.home()` | path of the shared store |

## Errors

| Exception | When |
| --- | --- |
| `pi.PIError` | base class; also invalid arguments and cut-off JSON |
| `pi.HostUnavailable` | the host cannot be found, installed, started or reached |
| `pi.RequestFailed` | the server returned an HTTP error (`.status`, `.message`) |
