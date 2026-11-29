# HTTP API (any language)

There is no SDK for C++, Unreal, Godot, Rust or JavaScript yet, and you do not need one: the host speaks plain
HTTP with JSON. This page is everything an SDK does, so you can do it yourself in any language.

## 1. Find or start the host

Run `pi-host ensure` and read its JSON from standard output:

```
pi\pi-host.exe ensure --bundle "C:\Games\MyGame\pi" --app my-game
```

```json
{
  "api": 1,
  "host_version": "0.1.0",
  "package_version": "0.1.0",
  "pid": 41200,
  "server_pid": 41236,
  "base_url": "http://127.0.0.1:49714",
  "port": 49714,
  "token": "9f0c4e…",
  "backend": "cuda",
  "device": "CUDA0",
  "device_name": "NVIDIA GeForce RTX 4090",
  "model": "gemma-4-e2b",
  "draft": true,
  "ctx": 32768,
  "parallel": 4,
  "started_at": "2026-11-29T15:02:11+01:00"
}
```

Exit code 0 means the host is up and the model is loaded. Anything else: the reason is on standard error.
Run it with no console window (`CREATE_NO_WINDOW`) and allow up to `--timeout` seconds (default 180) plus copy
time on the very first run.

**Fast path.** If you do not need to install or register anything, read
`%LOCALAPPDATA%\PackagedIntelligence\host.json` directly and check `GET {base_url}/health`. If either fails,
fall back to `pi-host ensure`.

**Reconnect.** If a request fails to connect, the host may have restarted on a new port. Run `ensure` again
(it returns at once if the host is healthy) and retry once.

## 2. Send requests

Every request carries `Authorization: Bearer <token>`. Bodies are JSON. Always send
`"chat_template_kwargs": {"enable_thinking": false}` with chat requests.

### Chat

```http
POST {base_url}/v1/chat/completions
{
  "messages": [
    {"role": "system", "content": "You are Brenna, a gruff blacksmith. Reply in one short sentence.\n\nToday is Sunday, 2026-11-29, 14:00."},
    {"role": "user", "content": "Can you fix my sword before nightfall?"}
  ],
  "max_tokens": 60,
  "temperature": 0.7,
  "chat_template_kwargs": {"enable_thinking": false}
}
```

Reply text is at `choices[0].message.content`. Add `"stream": true` for server-sent events: each line
`data: {...}` carries `choices[0].delta.content`; the stream ends with `data: [DONE]`.

### Structured JSON

Add a JSON Schema. The output is constrained by a grammar, so it always parses and matches:

```json
"response_format": {"type": "json_schema", "json_schema": {"name": "output", "strict": true, "schema": { … }}}
```

Use `{"type": "json_object"}` for any valid JSON without a schema.

### Decisions in one pass (`choose`)

1. Write the options as lettered lines and ask for the letter:
   `Question: …\nOptions:\nA) …\nB) …\n\nAnswer with the letter of the best option only.`
2. `POST /apply-template` with `{"messages": [...], "chat_template_kwargs": {"enable_thinking": false}}`
   returns `{"prompt": "<the formatted prompt>"}`.
3. `POST /completion` with `{"prompt": prompt + "Answer:", "n_predict": 1, "n_probs": 40, "temperature": 0, "cache_prompt": true}`.
4. In `completion_probabilities[0].top_logprobs`, add `exp(logprob)` for each token that is a single option letter
   (strip spaces and `)`), then divide by the sum. The sum before dividing is the **coverage**: below about 0.5
   the model did not really answer with a letter.

### Function calling

Add OpenAI-style `"tools": [...]` and `"tool_choice": "auto"` or `"required"`. Calls are at
`choices[0].message.tool_calls[i].function` with `name` and `arguments` (a JSON string).
Resolve relative dates in the user's text yourself first (see [prompting-gemma.md](prompting-gemma.md#dates)).

### Other useful endpoints

| Endpoint | Use |
| --- | --- |
| `GET /health` | 200 when the model is ready |
| `POST /tokenize`, `POST /detokenize` | count tokens before sending a long document |
| `GET /props` | server settings (context size, slots) |
| `POST /completion` | raw text completion with no chat template |

The full list is in llama.cpp's server documentation for build b12844.

## Examples

### curl (PowerShell)

```powershell
$h = & .\pi\pi-host.exe ensure --bundle .\pi --app curl-test | ConvertFrom-Json
$body = @{ messages = @(@{ role = "user"; content = "Say hello in five words." }); max_tokens = 20;
           chat_template_kwargs = @{ enable_thinking = $false } } | ConvertTo-Json -Depth 5
Invoke-RestMethod "$($h.base_url)/v1/chat/completions" -Method Post -Body $body -ContentType "application/json" `
  -Headers @{ Authorization = "Bearer $($h.token)" } | % { $_.choices[0].message.content }
```

### C++ (Windows)

Run `pi-host ensure` with `CreateProcessW` (pipe stdout, `CREATE_NO_WINDOW`), parse the JSON with your JSON
library, then POST with WinHTTP, libcurl or cpr. Any HTTP client works; nothing here is Windows-specific
except launching `pi-host.exe`.

### Unreal Engine (sketch, not yet tested in a project)

```cpp
// Build.cs: PublicDependencyModuleNames.AddRange(new[] { "HTTP", "Json", "JsonUtilities" });
FString Out, Err; int32 Code = -1;
FString Exe = FPaths::ProjectDir() / TEXT("pi/pi-host.exe");
FString Args = FString::Printf(TEXT("ensure --bundle \"%s\" --app my-game"), *(FPaths::ProjectDir() / TEXT("pi")));
FPlatformProcess::ExecProcess(*Exe, *Args, &Code, &Out, &Err);   // call from a background thread
TSharedPtr<FJsonObject> Host; FJsonSerializer::Deserialize(TJsonReaderFactory<>::Create(Out), Host);

auto Req = FHttpModule::Get().CreateRequest();
Req->SetURL(Host->GetStringField(TEXT("base_url")) + TEXT("/v1/chat/completions"));
Req->SetVerb(TEXT("POST"));
Req->SetHeader(TEXT("Authorization"), TEXT("Bearer ") + Host->GetStringField(TEXT("token")));
Req->SetHeader(TEXT("Content-Type"), TEXT("application/json"));
Req->SetContentAsString(TEXT(R"({"messages":[{"role":"user","content":"Hello"}],"max_tokens":60,"chat_template_kwargs":{"enable_thinking":false}})"));
Req->OnProcessRequestComplete().BindLambda([](FHttpRequestPtr, FHttpResponsePtr Resp, bool bOk) { /* parse choices[0].message.content */ });
Req->ProcessRequest();
```

Package the `pi` folder as a non-asset directory (Project Settings → Packaging → "Additional Non-Asset
Directories to Copy") so it ships next to the game.

### Godot 4 (GDScript, sketch)

```gdscript
var out := []
OS.execute(ProjectSettings.globalize_path("res://pi/pi-host.exe"), ["ensure", "--bundle", ProjectSettings.globalize_path("res://pi"), "--app", "my-game"], out)
var host = JSON.parse_string(out[0])
var http := HTTPRequest.new(); add_child(http)
http.request(host.base_url + "/v1/chat/completions",
    ["Authorization: Bearer " + host.token, "Content-Type: application/json"], HTTPClient.METHOD_POST,
    JSON.stringify({"messages": [{"role": "user", "content": "Hello"}], "max_tokens": 60, "chat_template_kwargs": {"enable_thinking": false}}))
```

In exported games `res://` is packed; ship `pi` next to the executable and use `OS.get_executable_path().get_base_dir()`.
