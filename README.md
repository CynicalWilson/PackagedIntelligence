# PackagedIntelligence

**A local LLM that ships inside your app.** PackagedIntelligence bundles Google's Gemma 4 E2B with a small
host program and client SDKs, so your app or game gets built-in language intelligence with no cloud, no API
keys and nothing for the user to set up.

Every app that uses it shares **one** copy of the model on the PC: installed once, loaded into graphics memory
once, used by all of them.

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
```

## Status

Version 0.1.1. Windows x64 only for now. The standard bundle includes the NVIDIA CUDA runtime; Vulkan and CPU are automatic fallbacks. Tested end to end on CUDA, Vulkan and CPU on one PC (RTX 4090).
Not yet tested: AMD and Intel discrete GPUs, low-end laptops, Unity and Unreal projects (the C# SDK is built
to drop into Unity, but no Unity project has run it yet). See [CHANGELOG.md](CHANGELOG.md).

Third-party components and their licences: [NOTICE.md](NOTICE.md).
