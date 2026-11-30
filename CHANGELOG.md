# Changelog

## 0.1.1 (2026-11-30)

- The standard bundle includes NVIDIA's CUDA runtime (828 MB), so NVIDIA cards get the fastest path with nothing
  to install. Vulkan and CPU stay in the bundle for other PCs.
- If a backend fails to start, the host now tries the next one (CUDA, then Vulkan, then CPU) instead of going
  straight to the CPU.
- NOTICE.md lists the three NVIDIA files, confirms they are on the CUDA 13.5 EULA redistributable list, and
  states the EULA's conditions for shipping them.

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
