# Concepts

PackagedIntelligence has four parts. Knowing what each one does makes every other page easier.

| Part | What it is | Where it lives |
| --- | --- | --- |
| **Bundle** | The `pi` folder you ship inside your app | Your app's install folder |
| **Shared store** | One copy of the runtime and model for every app on the PC | `%LOCALAPPDATA%\PackagedIntelligence` |
| **Host** | `pi-host` supervising a pinned `llama-server` on localhost | A background process, started on demand |
| **SDK** | The library your code calls | Inside your app (Python package, C# DLL or source) |

## The bundle

A bundle is a folder, usually called `pi`, that you copy next to your app:

```
pi/
  pi-host.exe                         the host program (6.5 MB)
  package.json                        manifest: versions, files, sizes, sha256, download URLs, server settings
  runtime/llama-b12844/cuda/          llama-server for NVIDIA GPUs (828 MB; downloaded by fetch on NVIDIA PCs)
  runtime/llama-b12844/vulkan/        llama-server for any GPU with Vulkan (95 MB)
  runtime/llama-b12844/cpu/           llama-server for CPU only (50 MB)
  models/gemma-4-E2B_q4_0-it.gguf     the model: Google's 4-bit QAT build (3.35 GB)
  models/mtp-gemma-4-E2B-it.gguf      speed add-on: multi-token prediction head (0.10 GB)
  NOTICE.md
```

A **full** bundle contains the models and works offline. A **slim** bundle leaves them out; the SDK downloads
them on first run (`connect(fetch=True)`). A bundle you build yourself includes the CUDA runtime by default. You can leave
it out to save 828 MB (NVIDIA cards then use Vulkan, about 25% slower), or list it as a download so that `pi-host fetch`
gets it from llama.cpp's release on NVIDIA PCs only. The project's release bundles do the latter, so they contain
no NVIDIA files. See [shipping.md](shipping.md).

## The shared store

The first app that runs copies what it needs from its bundle into the store:

```
%LOCALAPPDATA%\PackagedIntelligence\
  bin\pi-host.exe        the newest pi-host any installed app has shipped
  package.json           the newest manifest
  runtime\llama-b12844\  runtimes (one folder per llama.cpp build)
  models\                model files, verified by size and sha256 while copying
  apps\<app-id>.json     one file per app that uses the store
  host.json              written by the running host: address, token, backend (deleted when it stops)
  token                  the access token file llama-server reads
  logs\host.log          what pi-host decided and why
  logs\server.log        llama-server's own log (server.prev.log is the run before)
```

Later apps find everything already there, so installing a second app costs megabytes, not gigabytes.
`PI_HOME` moves the store, which is handy for tests.

**Updates.** Bundles carry a `package_version`. When an app ships a newer one, its `pi-host ensure` replaces
the store's `pi-host.exe` and `package.json` and copies any new runtime or model. Older apps then get the
newer host too. A host that is already running keeps running until it stops; the new version is used from
its next start.

## The host

`pi-host serve` is the supervisor. It:

1. takes a lock, so only one host runs per user;
2. chooses a backend (below);
3. writes a fresh random token to the `token` file and picks a free port on 127.0.0.1;
4. starts `llama-server` inside a Windows job object, so the server dies if the host dies;
5. waits until the model is loaded, sends one warm-up request, then writes `host.json`;
6. restarts the server if it crashes, up to 3 times in 10 minutes. If a backend fails to start at all,
   it tries the next one: CUDA, then Vulkan, then CPU.

Apps never start `serve` themselves. The SDK runs `pi-host ensure`, which starts `serve` detached (outside the
app's job object, so it survives a game launcher closing) and waits for `host.json`.

**Idle sleep.** After 300 idle seconds llama-server unloads the model and frees about 1.5 GB of graphics
memory. The next request wakes it in about 1.4 s. Call `warm()` / `WarmAsync()` when a scene that needs the
model loads, so players never see that delay.

**Stopping.** `pi-host stop` ends it. Otherwise it keeps running (asleep, using little memory) until logoff.

### Backend choice

| Order | Backend | Used when |
| --- | --- | --- |
| 1 | CUDA | the CUDA runtime is installed and an NVIDIA GPU has at least 3,500 MiB free |
| 2 | Vulkan | the Vulkan runtime is installed and a discrete GPU has at least 3,500 MiB free |
| 3 | CPU | nothing above fits |

A backend that fails to start (for example CUDA on an NVIDIA driver too old for CUDA 13.5) is skipped and the
next one is tried, so NVIDIA, AMD and Intel Arc cards all end up on a GPU when one has room.

Integrated GPUs (Intel UHD/Iris, AMD Radeon Graphics) are skipped: they report shared system memory as free
graphics memory but are slower than the CPU path for this model. `PI_BACKEND=cuda|vulkan|cpu` forces a backend.
The speed add-on (multi-token prediction) is used on every backend, including CPU, where it raised speed from
21 to 31 tokens/s.

The free-memory check happens once at start. If another program (a game, another AI tool) is holding the
GPU at that moment, the host runs on CPU until it is restarted.

## Security model

- The server listens on **127.0.0.1 only**, never on the network.
- Every request needs the **bearer token** from `host.json`. Web pages cannot read that file, so a malicious
  site cannot use the model through the browser.
- Other programs running as the same Windows user *can* read `host.json` and use the model. That is the same
  trust level as any file in the user's profile.
- The token and port change on every host start.

## API contract and versions

Three things version separately:

| Part | Example | Rule |
| --- | --- | --- |
| App-facing API | `api: 1` in host.json | Additive changes keep 1. A breaking change becomes 2, and the SDKs check it. |
| Runtime | `llama-b12844` | Pinned. A new llama.cpp build gets a new folder and must pass the tests first. |
| Package | `package_version: 0.1.0` | Newer bundles update the store; older bundles never downgrade it. |

The HTTP surface is llama-server's, which is OpenAI-compatible. The SDK features (`choose`, `answer`, date
grounding) are built on top of it in the SDKs, so they work the same with any compatible host.
