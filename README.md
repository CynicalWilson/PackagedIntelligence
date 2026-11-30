# PackagedIntelligence

[![CI](https://github.com/CynicalWilson/PackagedIntelligence/actions/workflows/ci.yml/badge.svg)](https://github.com/CynicalWilson/PackagedIntelligence/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/CynicalWilson/PackagedIntelligence)](https://github.com/CynicalWilson/PackagedIntelligence/releases)
[![License: Apache-2.0](https://img.shields.io/badge/license-Apache--2.0-blue)](LICENSE)
![Platform: Windows x64](https://img.shields.io/badge/platform-Windows%20x64-lightgrey)

**A local LLM that ships inside your app.** PackagedIntelligence bundles Google's Gemma 4 E2B with a small
host program and client SDKs, so your app or game gets built-in language intelligence with no cloud, no API
keys and nothing for the user to set up.

![PackagedIntelligence in 30 seconds: NPC dialogue, one-pass decisions, schema-checked JSON and dates resolved in code](docs/media/demo.gif)

Every app that uses it shares **one** copy of the model on the PC: installed once, loaded into graphics memory
once, used by all of them.

> **AI coding agent?** Read [For AI agents](#for-ai-agents): step-by-step integration into another project and
> the rules for using the model.

```python
import packaged_intelligence as pi

ai = pi.connect(app_id="my-game", bundle_dir="pi")          # finds, installs or starts the shared host
print(ai.chat("Can you fix my sword before nightfall?",
              system="You are Brenna, a gruff blacksmith. Reply in one sentence."))
# -> "Bring the blade over before the sun sets."   (0.15 s on an RTX 4090)
```

```csharp
using PackagedIntelligence;

var ai = await PiClient.ConnectAsync("my-game", bundleDir: "pi");
var choice = await ai.ChooseAsync("The player insulted the captain. What does he do?",
                                  new[] { "Laughs it off", "Arrests the player", "Ignores it" });
// choice.Option == "Arrests the player", choice.Probability == 0.99, in ~25 ms
```

## What you get

| Feature | Python | C# / Unity | Any language (HTTP) |
| --- | --- | --- | --- |
| Free-text chat, streaming | `chat()` | `ChatAsync`, `StreamChatAsync` | `/v1/chat/completions` |
| JSON that always matches your schema | `json()` | `JsonAsync`, `JsonStringAsync` | `response_format` |
| One-pass decisions with probabilities | `choose()` | `ChooseAsync` | `/completion` + `n_probs` |
| Answers only from a document, exact "not found" | `answer()` | `AnswerAsync` | build it from JSON mode |
| Function calling with dates resolved in code | `call_tools()` | `CallToolsAsync` | `tools` |
| Wake the model before a scene | `warm()` | `WarmAsync` | any request |

The SDKs also fix two things Gemma 4 E2B is weak at: they **resolve relative dates** ("Friday", "in two hours",
"übermorgen") in code before the model sees them, and they **enforce exact output formats** with grammars
instead of hoping the model complies. On the benchmark's tool-calling set this took accuracy from 84% to 94%.

## How it works

```mermaid
flowchart TB
    A["Game (Unity / Unreal)"] -- localhost HTTP + token --> H
    B["Desktop app (C#)"] -- localhost HTTP + token --> H
    C["Tool or script (Python)"] -- localhost HTTP + token --> H
    H["pi-host + llama-server on 127.0.0.1<br/>OpenAI-compatible API, 4 parallel slots"]
    H --> R["Backend picked at start<br/>CUDA, then Vulkan, then CPU"]
    H --> M["Shared model store<br/>%LOCALAPPDATA%\PackagedIntelligence"]
```

1. Your app ships a `pi` folder (the **bundle**): `pi-host.exe`, `package.json`, the llama.cpp runtime and the model.
2. On start, the SDK runs `pi-host ensure`. It copies whatever is missing into the shared store, starts the host if
   it is not running, and returns the address and access token.
3. The host runs a pinned `llama-server` on a random localhost port with a random token. It picks the fastest
   working backend, restarts the server if it crashes, and lets the model sleep after 5 idle minutes.
4. Every other app on the PC finds the same host and shares it.

Read [docs/concepts.md](docs/concepts.md) for the full picture.

## For AI agents

This section is written for a coding agent that has been pointed at this repository to add local AI to
another project. Everything needed to integrate and use PackagedIntelligence is here; the linked docs only add
detail. Follow the steps in order. Do not skip step 5.

### 0. Check the target first

| Requirement | Why |
| --- | --- |
| The app runs on **Windows x64** | pi-host and the bundled llama.cpp runtime are Windows x64 builds only (v0.1.x). |
| The app is Python 3.9+, C# (.NET 8, .NET Standard 2.1 / Unity 2021.2+), or anything that can start a process and send HTTP | These are the supported integration paths. |
| About 4.5 GB of disk for the bundle on the developer machine | The model is 3.45 GB. |
| Graphics: NVIDIA, AMD or Intel Arc with 3.5 GB free memory, or any CPU | No GPU still works, about 10x slower (31 tokens/s). |

If the app is not on Windows, stop and tell the user: this version cannot run there.

### 1. Get the `pi` bundle

The bundle is a folder named `pi` that the app ships. It is **not in git** (it holds a 3.45 GB model). Get it one
of two ways, then put it where step 2 says.

**A. From the release (no toolchain needed).** The release bundle is about 55 MB: pi-host, the Vulkan and CPU
runtimes and the manifest. `fetch` adds the models and, on a PC with an NVIDIA GPU, the CUDA runtime from
llama.cpp's release. NVIDIA's files are not in the release itself: [docs/cuda.md](docs/cuda.md) explains why, and
how to get them offline or ship them inside your app.

```powershell
Invoke-WebRequest https://github.com/CynicalWilson/PackagedIntelligence/releases/latest/download/pi-bundle-windows-x64.zip -OutFile pi-bundle.zip
Expand-Archive pi-bundle.zip -DestinationPath .                  # creates .\pi
.\pi\pi-host.exe fetch --bundle .\pi --to-bundle                 # models (3.45 GB) + CUDA runtime if NVIDIA (0.66 GB), all verified
```

**B. From source.** Needs Python 3.9+ and Go 1.22+.

```powershell
git clone https://github.com/CynicalWilson/PackagedIntelligence
cd PackagedIntelligence
python tools\build_bundle.py --out dist\pi     # builds pi-host, downloads runtimes and models once, writes dist\pi
```

Either way the result is a **full** bundle (about 4.4 GB on an NVIDIA PC, 3.6 GB without CUDA; works offline): `pi-host.exe`, `package.json`,
`NOTICE.md`, `runtime\llama-b12844\{cuda,vulkan,cpu}\`, `models\`. Never edit files inside it; `package.json`
pins sizes and sha256 hashes. Add `pi/` to the target project's `.gitignore`.

### 2. Add the SDK and place the bundle

Pick the row that matches the target project. The SDKs have no dependencies.

| Stack | Add the SDK | Put the bundle at | Connect |
| --- | --- | --- | --- |
| Python | `pip install <this repo>\sdk\python` (package `packaged-intelligence`), or copy `sdk/python/packaged_intelligence/` into the project | `pi\` next to the main script or executable, or set `PI_BUNDLE` | `pi.connect(app_id="…")` |
| .NET app | `<ProjectReference Include="…\sdk\csharp\PackagedIntelligence\PackagedIntelligence.csproj" />`, or copy the four `.cs` files | output folder: `<Content Include="pi\**" CopyToOutputDirectory="PreserveNewest" />` (bundle elsewhere: add `LinkBase="pi\"`, see below) | `await PiClient.ConnectAsync("…")` |
| Unity | copy `sdk/csharp/PackagedIntelligence/*.cs` (not the .csproj) to `Assets/Plugins/PackagedIntelligence/` | `Assets/StreamingAssets/pi/` | `await PiClient.ConnectAsync("…", Path.Combine(Application.streamingAssetsPath, "pi"))` |
| Unreal, C++, Godot, Rust, JS, anything else | none; use HTTP ([docs/http-api.md](docs/http-api.md)) | `pi\` next to the executable | run `pi\pi-host.exe ensure --bundle <pi> --app <id>`, read the JSON it prints |

`app_id` is a stable, unique id for the app (for example `"acme-dungeon"`). Keep it the same across versions.

**Several projects on one developer PC:** keep one bundle (for example the repo's `dist\pi`) and point each
project at it instead of copying 4.4 GB around: set `PI_BUNDLE`, or create a directory junction
(`New-Item -ItemType Junction pi -Target C:\path\to\dist\pi`). If the bundle is outside a .NET project folder,
copy it with `<Content Include="..\pi\**" LinkBase="pi\" CopyToOutputDirectory="PreserveNewest" />`; without
`LinkBase` the files land in the output root and the SDK cannot find them. Expect the models on disk twice on a
dev PC (bundle and shared store), three times if a build copies the bundle into its output folder.

### 3. Connect once at startup and keep the client

```python
import packaged_intelligence as pi

try:
    ai = pi.connect(app_id="acme-dungeon")      # first run on a PC: copies 3.5 GB, 10-20 s; later: ms to ~2 s
except pi.HostUnavailable as e:
    ai = None                                   # keep the app working without AI; log str(e)
```

```csharp
using PackagedIntelligence;

PiClient ai = null;
try { ai = await PiClient.ConnectAsync("acme-dungeon"); }     // one client per app; thread-safe; Dispose on exit
catch (PiException e) { /* keep the app working without AI; log e.Message */ }
```

HTTP clients: every request needs `Authorization: Bearer <token>` from the `ensure` JSON, goes to its
`base_url` (always `127.0.0.1`, random port), and chat requests must send
`"chat_template_kwargs": {"enable_thinking": false}`. If a request cannot connect, run `ensure` again and retry once.

The connect call is safe to run every launch: it installs only what is missing, shares one running model between
all apps on the PC, and picks CUDA, then Vulkan, then CPU by itself. Do not start `llama-server` yourself,
pick ports, or hard-code a backend.

### 4. Pick the right function for each task

| The app needs to… | Python | C# | Do not |
| --- | --- | --- | --- |
| write free text: dialogue, descriptions, replies | `chat(prompt, system=…, max_tokens=…)`; `stream=True` for typewriter output | `ChatAsync`, `StreamChatAsync` | parse free text for data |
| get data in a fixed shape (extraction, parsing, settings) | `json(prompt, schema, system=…)` | `JsonAsync` / `JsonStringAsync` | ask for JSON in the prompt without a schema |
| parse free-text commands into actions | `choose()` over action descriptions + names matched in code (recipe 09) | `ChooseAsync` + code | one big `json()` per command |
| make a decision or classify into a fixed set | `choose(question, options, context=…)` → `.option`, `.probability`, `.probabilities`, `.coverage` | `ChooseAsync` | use `chat` and match strings |
| answer a question from a document or help text | `answer(question, document)` → the answer or exactly `"NOT_IN_DOCUMENT"` | `AnswerAsync` → `.Text`, `.Found` | trust the model to say "not found" itself |
| turn a user request into a function call | `call_tools(prompt, tools)` → list of `ToolCall(name, arguments)` | `CallToolsAsync` | resolve "Friday" or "in two hours" yourself in the prompt |
| hide the wake-up delay before a scene or dialog | `warm()` | `WarmAsync` | call it in a tight loop |

Schemas and tools use the OpenAI JSON-schema format. Full signatures:
[Python reference](docs/reference-python.md), [C# reference](docs/reference-csharp.md).

**Before planning, read the closest recipes in [examples/](examples/README.md).** Each is a small, tested
program with a README (goal, calls and why, pattern, pitfalls): NPC dialogue, NPC decisions, quest generation,
invoice extraction, document Q&A, an assistant with tool calls, support triage, a C#/Unity shopkeeper, and a
command parser.
Their pitfalls sections record what the model actually got wrong in testing.
For free-text commands use recipe 09: `choose()` for the verb plus code for names was 12/12 at ~23 ms, one
`json()` call 9/12 at ~235 ms.

### 5. Rules for using the model

Gemma 4 E2B is small and fast. Let it do language; let code do arithmetic, dates and formats.

1. **Formats come from schemas, not from instructions.** Any output the code reads goes through `json()`,
   `choose()` or `call_tools()`. Use `enum` for closed sets. A schema guarantees shape, not truth: validate
   prices, ids and other values that matter. Keep schemas small: every required field is generated token by
   token (and often filled by echoing the input), so split large extractions when latency matters. Supported
   keywords: [Python reference → JSON Schema support](docs/reference-python.md#json-schema-support).
2. **Dates are resolved in code.** Leave date grounding on (the default). The SDK rewrites "Friday",
   "in two hours", "übermorgen" to real dates and adds today's date to the system prompt. If the app has its own
   calendar (a game world, even 1847 works), pass `today=` (Python) or `ChatOptions.Now` (C#), or turn
   grounding off. Only the phrases listed in [Using Gemma well → Dates](docs/prompting-gemma.md#dates) are
   resolved ("at the end of the month" is not): validate dates the model returns. HTTP
   clients must do this themselves: put `Today is <weekday>, <YYYY-MM-DD>, <HH:MM>.` in the system prompt and
   replace relative dates with absolute ones before sending.
3. **Arithmetic and format conversion are done in code.** Extract numbers and dates as written, then compute
   and convert in code; let the model phrase the result. Forcing a converted format with a schema `pattern`
   gives the right shape with wrong digits (`12.11.2026` became `1211-20-26` in testing). Exact numbers a
   user must see (prices, totals) are shown from your data, not spoken by the model: given "68 gold" to repeat,
   it once said "six gold".
4. **Copied values are checked against the source.** Ids, numbers and names the model extracts can be
   invented even when the field is nullable. Keep a value only if it appears in the input text.
5. **Rules decide the extremes, the model the grey zone.** If an outcome is a design rule ("never more than
   50% off"), enforce it in code before asking the model; it is lenient on its own.
6. **Documents go through `answer()`.** It checks that the model's quoted evidence really is in the document
   and returns the exact not-found string otherwise. The plain model gives confident wrong answers to trick
   questions.
7. **Decisions go through `choose()`.** One forward pass (about 25 ms on a GPU), cannot return an invalid
   option. If `coverage < 0.5`, the model is unsure: fall back to rules. 2–6 short, distinct options work best.
8. **Keep prompts short and stable.** Put the persona and rules in `system` and keep it the same between calls
   (it is cached). Cap `max_tokens`. On `backend == "cpu"` use about a third of the GPU length.
9. **Prefer English prompts.** German works (about 73% vs 93% in English on this project's tests); keep
   non-English text short and simple.
10. **Thinking mode is off** and should stay off; it costs seconds and did not help.
11. **Context is 32,768 tokens** shared by 4 parallel requests. Check long documents with `/tokenize` first.
12. **The app must keep working without AI.** Catch `HostUnavailable` / `PiException` at connect and
    `RequestFailed` / `PiException` per request, and degrade to non-AI behaviour.

More patterns and measured strengths and weaknesses: [docs/prompting-gemma.md](docs/prompting-gemma.md).

### 6. Verify the integration

Run this once from the target project (Python shown; the C# equivalent is `sdk/csharp/Demo`):

```python
import packaged_intelligence as pi
ai = pi.connect(app_id="acme-dungeon")
print("backend:", ai.backend)                                    # cuda, vulkan or cpu
print(ai.chat("Say hello in five words.", max_tokens=20))
print(ai.choose("Is fire hot?", ["Yes", "No"]).option)            # Yes
print(ai.json("Bob is 42.", {"type": "object", "properties": {"age": {"type": "integer"}}, "required": ["age"]}))
```

If connect fails, run `pi\pi-host.exe doctor --bundle pi`: it checks the bundle's files, lists the GPUs,
and shows the backend it would choose, even before anything is installed (add `--verify` to check model hashes).
Logs are in `%LOCALAPPDATA%\PackagedIntelligence\logs\`.
More fixes: [docs/troubleshooting.md](docs/troubleshooting.md).

### 7. Ship it

- The installer copies the whole `pi` folder next to the app (Unity does this from StreamingAssets).
- On uninstall, run `pi\pi-host.exe uninstall --app <app_id> --purge`. It removes the model only when no other
  app still uses it.
- Ship `pi\NOTICE.md` and `pi\LICENSES\`. The bundle contains Gemma 4 weights (Apache 2.0), llama.cpp (MIT) and,
  if you filled it on an NVIDIA PC, NVIDIA's CUDA runtime, which is redistributable under conditions listed there.
- Details, installer examples and slim bundles: [docs/shipping.md](docs/shipping.md).

### Done when

- [ ] the app connects at startup and still works if connect fails (test with an empty `PI_HOME` and no bundle);
- [ ] every value the code reads comes from `json()`, `choose()`, `answer()` or `call_tools()`;
- [ ] no prompt asks the model to calculate, convert a format, or work out a date;
- [ ] values copied from user input (ids, amounts) are checked against that input;
- [ ] the verify script in step 6 runs and prints a GPU backend on a PC with a GPU;
- [ ] `pi/` is git-ignored, copied by the build or installer, and removed by the uninstaller.

## Measured on an RTX 4090 (i9-14900K, Windows 11)

| | CUDA | Vulkan | CPU (8 threads) |
| --- | --- | --- | --- |
| Generation speed | 369 tokens/s | 274 tokens/s | 31 tokens/s |
| One NPC line (≈15 tokens) | 0.18 s | 0.21 s | 1.9 s |
| `choose()` decision | 25–35 ms | 10–30 ms | 180 ms |
| Invoice → JSON | 0.33 s | 0.34 s | 1.35 s |
| Graphics memory (32k context) | 2.6 GB | 2.4 GB | 0 |

Details and method: [docs/performance.md](docs/performance.md).

## Documentation

| Read this | When you want to |
| --- | --- |
| [Quickstart: Python](docs/quickstart-python.md) | get a Python app talking to the model in five minutes |
| [Quickstart: C# and Unity](docs/quickstart-csharp.md) | add it to a .NET app or a Unity game |
| [HTTP API](docs/http-api.md) | use it from C++, Unreal, Godot, Rust, JavaScript or anything else |
| [Concepts](docs/concepts.md) | understand the host, the store, bundles and backends |
| [Using Gemma well](docs/prompting-gemma.md) | know what the model is good and bad at, and the patterns that work |
| [Shipping your app](docs/shipping.md) | build the bundle, choose full or slim, write the installer, uninstall cleanly |
| [Python reference](docs/reference-python.md) · [C# reference](docs/reference-csharp.md) | look up every function and option |
| [pi-host reference](docs/pi-host.md) | CLI commands, `package.json`, `host.json`, environment variables, logs |
| [NVIDIA CUDA runtime](docs/cuda.md) | understand why CUDA is not in the release and get it automatically, offline or inside your app |
| [Performance](docs/performance.md) | see the numbers and tune for your hardware |
| [Troubleshooting](docs/troubleshooting.md) | fix "host not found", slow replies, CPU fallback and more |
| [Building and testing](docs/building.md) | build pi-host, the bundle and the SDKs, and run the tests |

## Repository layout

```
host/                 pi-host (Go, no dependencies): install, discovery, backend choice, supervision
sdk/python/           Python SDK (standard library only)
sdk/csharp/           C# SDK (netstandard2.1 + net8.0, no dependencies; Unity-ready) and a demo/test app
tools/build_bundle.py builds the shippable 'pi' bundle
tests/                unit tests, end-to-end test, tool-calling evaluation
docs/                 developer documentation
examples/             tested recipes (Python and C#/Unity) with a README each; start at examples/README.md
AGENTS.md, llms.txt   entry points for AI agents (both point to "For AI agents" above)
```

## Status

Version 0.1.2. Windows x64 only for now. Release bundles carry Vulkan and CPU and download the NVIDIA CUDA runtime from llama.cpp on NVIDIA PCs; backends fall back CUDA, Vulkan, CPU. Tested end to end on CUDA, Vulkan and CPU on one PC (RTX 4090).
Not yet tested: AMD and Intel discrete GPUs, low-end laptops, Unity and Unreal projects (the C# SDK is built
to drop into Unity, but no Unity project has run it yet). See [CHANGELOG.md](CHANGELOG.md).

Third-party components and their licences: [NOTICE.md](NOTICE.md).

## Contributing and licence

Contributions are welcome: read [CONTRIBUTING.md](CONTRIBUTING.md) and the [Code of Conduct](CODE_OF_CONDUCT.md).
Report security problems privately as described in [SECURITY.md](SECURITY.md). Contact: [cynicalwilson13@gmail.com](mailto:cynicalwilson13@gmail.com).

PackagedIntelligence is licensed under the [Apache License 2.0](LICENSE). The model weights, llama.cpp and the
NVIDIA runtime in the bundle have their own licences: see [NOTICE.md](NOTICE.md).
