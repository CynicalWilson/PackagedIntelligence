# C# reference

Namespace `PackagedIntelligence`. No dependencies; `netstandard2.1` and `net8.0`.

## `PiClient`

```csharp
static Task<PiClient> ConnectAsync(string appId = null, string bundleDir = null, bool fetch = false,
                                   TimeSpan? timeout = null, CancellationToken ct = default)
```

Same meaning as the Python `connect` ([reference-python.md](reference-python.md)). Default bundle:
`PI_BUNDLE`, else `<AppContext.BaseDirectory>\pi`. Throws `PiException`.

| Method | Returns |
| --- | --- |
| `ChatAsync(string prompt, ChatOptions o = null, ct)` | reply text |
| `ChatAsync(IList<ChatMessage> messages, ChatOptions o = null, ct)` | reply text |
| `StreamChatAsync(string prompt, ChatOptions o = null, IList<ChatMessage> messages = null, ct)` | `IAsyncEnumerable<string>` of pieces |
| `JsonAsync(string prompt, object schema, ChatOptions o = null, messages = null, ct)` | `Dictionary<string, object>` (MiniJson values) |
| `JsonStringAsync(...)` | the raw JSON text, for System.Text.Json / Newtonsoft |
| `ChooseAsync(string question, IList<string> options, string context = null, string system = null, ct)` | `Choice` |
| `AnswerAsync(string question, string document, string notFound = NotInDocument, bool strict = true, ct)` | `AnswerResult { Text, Found, Evidence }` |
| `CallToolsAsync(string prompt, object tools, ChatOptions o = null, bool required = true, messages = null, ct)` | `List<ToolCall> { Name, Arguments, ArgumentsJson, Id }` |
| `WarmAsync(ct)` | wakes a sleeping model |
| `IsHealthyAsync(ct)` | `bool` |

Properties: `Info` (`HostInfo`), `Backend`, `GroundDates` (default `true`). `PiClient` is thread-safe and
`IDisposable`; keep one per app.

`schema` and `tools` accept a JSON string, a `RawJson`, or MiniJson dictionaries/lists.

## `ChatOptions`

| Field | Default | Meaning |
| --- | --- | --- |
| `System` | null | system prompt |
| `MaxTokens` | 256 | reply length cap (JSON/tools default to 1024/512 when no options are given) |
| `Temperature` | 0.7 | 0 for deterministic output |
| `Stop` | null | stop strings |
| `Now` | `DateTime.Now` | "now" for date grounding |
| `GroundDates` | client setting | per-call override |
| `Extra` | null | extra llama-server parameters |

## `Choice`

`Index`, `Option`, `Probability`, `Probabilities` (`double[]`), `Coverage` — as in Python.

## `Dates`

`Dates.Ground(string text, DateTime now)`, `Dates.Find(text, now)`, `Dates.TodayLine(now)`. Same rules as Python.

## `MiniJson`

`MiniJson.Parse(string)` → `Dictionary<string, object>` / `List<object>` / `string` / `double` / `bool` / `null`.
`MiniJson.Write(object)` serializes those, plus any `IDictionary` / `IEnumerable`, numbers and `RawJson`.

## `PiHost`

Low-level: `PiHost.Home`, `PiHost.ReadHostFile()`, `PiHost.EnsureAsync(...)`, `PiHost.DefaultBundleDir()`.

## `PiException`

Thrown for every SDK failure. `Status` holds the HTTP status when the server rejected a request, else 0.
