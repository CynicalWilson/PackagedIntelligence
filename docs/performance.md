# Performance

All numbers measured on 2026-11-29 on one PC: Intel i9-14900K, 96 GB DDR4-2666, NVIDIA RTX 4090 (driver 621.24),
Windows 11, llama.cpp b12844, Google's Gemma 4 E2B QAT Q4_0 with the MTP speed add-on, 32k context. Other
hardware will differ; run `tests/e2e.py` and `tools/vk_vs_cuda.py` on yours.

## Backends

500-token generation, greedy, 3 runs each; NPC line = a persona reply of about 15 tokens, end to end.

| Backend | Tokens/s | + speed add-on | NPC line | Graphics memory | Server start |
| --- | --- | --- | --- | --- | --- |
| CUDA | 291 | **369** | 0.18 s | 2.6 GB | 1.7 s |
| Vulkan | 263 | 274 | 0.21 s | 2.4 GB | 3.5–5.7 s |
| CPU, 8 threads | 21 | 31 | 1.9 s | 0 | 1.8 s |

The speed add-on (multi-token prediction, `--spec-type draft-mtp`) helps everywhere, most on CUDA (+27%) and
CPU (+47%). Vulkan's first request after start compiles shaders (up to 2 s); the host sends a warm-up request
before reporting ready, so apps do not see it.

## SDK operations (CUDA unless noted)

| Operation | Time |
| --- | --- |
| `connect`, first ever on the PC (copies 4.4 GB, starts host) | 8.9 s |
| `connect`, host already running | 0.02 s |
| `chat`, one NPC line | 0.14–0.33 s |
| `json`, invoice extraction | 0.33 s (CPU 1.35 s) |
| `choose`, 4 options | 24–36 ms (Vulkan 10–30 ms, CPU 183 ms) |
| 6 concurrent chats from 2 apps | 0.66 s total (Vulkan 3.2 s, CPU 5.3 s) |
| Recovery after the model server is killed | 2.4 s |
| Waking from idle sleep | 1.4 s |

## Memory

| Context | Graphics memory (CUDA, without add-on) |
| --- | --- |
| 4k | 1.9 GB |
| 32k | 2.5 GB |
| 64k | 3.1 GB |
| 128k | 4.3 GB |

About 1.7–1.9 GB of the model's lookup tables stay in normal RAM on every backend. During idle sleep the
server keeps about 0.5 GB of graphics memory.

## Quality

See the table in [prompting-gemma.md](prompting-gemma.md). Tool calling on the benchmark's 32-item set:
84% without date grounding, 94% with it (`tests/eval_tools_grounding.py`); the remaining two misses were
optional arguments the model left out.

## Tuning

| Goal | Change |
| --- | --- |
| Smaller download | ship without CUDA (Vulkan is ~25% slower) |
| Less graphics memory | lower `server.ctx` |
| More simultaneous NPCs | raise `server.parallel` (context is shared, so raise `ctx` with it) |
| Never pay the wake-up delay | `sleep_idle_seconds: -1`, or call `warm()` when a scene loads |
| Weak CPU-only machines | lower `max_tokens`; prefer `choose()` over generation |
