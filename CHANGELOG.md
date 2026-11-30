# Changelog

All notable changes are listed here. Versions follow [Semantic Versioning](https://semver.org/) (0.x: anything may change).

## 0.1.3 (2026-11-30)

- Licence (Apache-2.0), CONTRIBUTING, Code of Conduct, SECURITY policy, issue and pull-request templates.
- GitHub Actions CI: builds pi-host for Windows and Linux, runs Python unit tests on 3.9 and 3.13, builds the C# SDK.
- Removed a one-off benchmark script with machine-specific paths.
- Release bundles contain no NVIDIA files. `build_bundle.py --public` (or `--download-backends cuda`) lists the CUDA
  runtime in `package.json` under `runtime.downloads`; `pi-host fetch` downloads it from the llama.cpp b12844 release,
  verified by size and sha256, only on PCs with an NVIDIA GPU. The release download shrinks from 677 MB to about 55 MB.
- The release zip has a fixed name, `pi-bundle-windows-x64.zip`, so `releases/latest/download/…` always works, and is
  built by a GitHub Actions workflow on each `v*` tag.
- `LICENSES/` holds the licence texts (Apache 2.0 for this project and Gemma 4, MIT for llama.cpp and nlohmann/json)
  and is copied into every bundle with the runtime's own licence files. NOTICE.md states Gemma 4's Apache 2.0 licence.
- `build_bundle.py` pins the llama.cpp archives and model files by size and sha256; a slim bundle no longer downloads
  3.45 GB of models just to hash them.
- `pi-host fetch --from DIR` installs models and runtime archives you downloaded yourself (offline PCs, mirrors);
  `--cuda` gets the CUDA runtime on a build machine without an NVIDIA GPU. New page `docs/cuda.md`: why CUDA is not
  in the release, and every way to get it.
- pi-host has its first Go tests (runtime download, hash rejection, local copy, version order).

## 0.1.2 (2026-11-30)

Fixes from building two apps on the package using only its docs (a text mystery in Python, a receipt log in C#).

- Date grounding: "Friday next week", "next week on Friday", "a week from Friday", "two weeks from today" and the
  German forms now resolve to the right week (they were a week early); "next week" is annotated with its Monday.
  Python and C# share the same test cases. The supported phrases are listed in `docs/prompting-gemma.md#dates`.
- `pi-host doctor --bundle DIR [--verify]` checks a bundle and lists GPUs before anything is installed.
- `pi-host fetch` shows progress and copies models from the shared store (or bundle) instead of downloading
  them again.
- `pi-host status` hides the access token unless `--show-token` is given.
- The "model not installed" error names the SDK fix (`fetch=True` / `fetch: true`), not only the CLI one.
- New recipe `examples/09-command-parser`: `choose()` + code parses commands 12/12 at ~23 ms versus 9/12 at
  ~235 ms for one `json()` call.
- Docs: JSON Schema support table (measured), C# value types, four C# files (not five), one-command bundle builds
  everywhere, `LinkBase` for bundles outside a .NET project, sharing one bundle across dev projects, first
  connect 10-20 s, slim bundle size, `choose()` pitfalls.
- SDK versions aligned to 0.1.2.
- Release `v0.1.2` replaces the slim bundle download (README step 1A).

## 0.1.1 (2026-11-30)

- The standard bundle includes NVIDIA's CUDA runtime (828 MB), so NVIDIA cards get the fastest path with nothing
  to install. Vulkan and CPU stay in the bundle for other PCs.
- If a backend fails to start, the host now tries the next one (CUDA, then Vulkan, then CPU) instead of going
  straight to the CPU.
- NOTICE.md lists the three NVIDIA files, confirms they are on the CUDA 13.5 EULA redistributable list, and
  states the EULA's conditions for shipping them.
- README has a "For AI agents" section: integration per stack, which function for which task, usage rules,
  a verify script and a done checklist. `AGENTS.md` and `llms.txt` point to it.
- `build_bundle.py` downloads the models and builds pi-host itself when they are missing, so one command builds
  a bundle. `pi-host fetch --to-bundle` turns a slim bundle into a full one.
- `examples/`: eight tested recipes (NPC dialogue, NPC decisions, quest generator, invoice extraction, document
  Q&A, assistant with tool calls, support triage, C#/Unity shopkeeper), each with a README of pitfalls found in
  testing, and `examples/run_all.py`.
- Release `v0.1.1` carried a slim bundle (pi-host + runtimes, no models).

## 0.1.0 (2026-11-29)

First version.

- `pi-host`: shared store, install from bundles with sha256 verification, per-user single host with a lock,
  backend choice (CUDA → Vulkan → CPU, integrated GPUs skipped), random port and token, job object so the server
  dies with the host, crash restart, CPU fallback, warm-up before ready, idle sleep, `doctor`, `fetch`, `uninstall`.
- Runtime: llama.cpp b12844. Model: Gemma 4 E2B QAT Q4_0 + MTP speed add-on.
- Python SDK: chat (streaming), JSON with schemas, choose, answer with evidence check, tool calls, date grounding
  (English and German), warm, automatic reconnect.
- C# SDK: the same features, netstandard2.1 + net8.0, no dependencies.
- Docs, bundle builder, unit tests, end-to-end tests, tool-calling evaluation.

Known gaps: Windows x64 only; no C++/Unreal SDK (HTTP examples only); not yet run inside a Unity or Unreal
project; tested on one PC (RTX 4090) only.
