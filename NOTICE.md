# Third-party notices

PackagedIntelligence bundles the following third-party components. Check each licence before you distribute
an app that contains them.

| Component | Where in the bundle | Licence |
| --- | --- | --- |
| Gemma 4 E2B instruction-tuned, QAT Q4_0 GGUF (Google) | `models/gemma-4-E2B_q4_0-it.gguf` | Gemma 4 licence terms on the [model card](https://huggingface.co/google/gemma-4-E2B-it-qat-q4_0-gguf). This project's research found Gemma 4 released under Apache 2.0 (April 2026); confirm on the model card before shipping. |
| Gemma 4 E2B multi-token-prediction head GGUF (converted by Unsloth) | `models/mtp-gemma-4-E2B-it.gguf` | Same terms as the Gemma 4 weights; see the [repository](https://huggingface.co/unsloth/gemma-4-E2B-it-GGUF). |
| llama.cpp / ggml, build b12844 | `runtime/llama-b12844/*` | MIT, © The ggml authors |
| NVIDIA CUDA runtime libraries (cudart, cuBLAS, cuBLASLt) | `runtime/llama-b12844/cuda/` only | NVIDIA CUDA Toolkit EULA (redistributable components) |
| LLVM OpenMP runtime (`libomp.dll`) | `runtime/*` | Apache 2.0 with LLVM exceptions |
