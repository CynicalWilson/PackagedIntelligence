# Licence texts

These files are copied into every bundle (`pi/LICENSES/`) so that the licence text travels with the
components it covers. [NOTICE.md](../NOTICE.md) says which component uses which licence.

| File | Covers |
| --- | --- |
| `Apache-2.0.txt` | PackagedIntelligence itself (pi-host, SDKs), the Gemma 4 E2B weights (Google), and the multi-token-prediction head derived from them |
| `llama.cpp-MIT.txt` | llama.cpp / ggml (`llama-server.exe` and the `ggml*.dll` / `llama*.dll` libraries) |
| `nlohmann-json-MIT.txt` | JSON for Modern C++, compiled into `llama-server.exe` |

The LLVM OpenMP runtime's licence (`LICENSE-LLVM-OpenMP`) ships inside each runtime folder, as it comes in the
llama.cpp release archives. `llama-server` compiles in a few more small third-party libraries; their notices are in
the [`licenses/` folder of llama.cpp at build b12844](https://github.com/ggml-org/llama.cpp/tree/b12844/licenses).
NVIDIA's CUDA runtime is covered by the NVIDIA CUDA Toolkit EULA (see NOTICE.md); public bundles do not contain it.
