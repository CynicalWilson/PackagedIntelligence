# Third-party notices

PackagedIntelligence itself is licensed under the Apache License 2.0 ([LICENSE](LICENSE)). Bundles contain the
following third-party components. The licence texts are in [LICENSES/](LICENSES/README.md), which the bundle
builder copies into every bundle. Check each licence before you distribute an app that contains them.

| Component | Where in the bundle | Licence |
| --- | --- | --- |
| Gemma 4 E2B instruction-tuned, QAT Q4_0 GGUF (Google) | `models/gemma-4-E2B_q4_0-it.gguf` | Apache 2.0 ([Google's announcement](https://opensource.googleblog.com/2026/03/gemma-4-expanding-the-gemmaverse-with-apache-20.html), [model card](https://huggingface.co/google/gemma-4-E2B-it-qat-q4_0-gguf)) |
| Gemma 4 E2B multi-token-prediction head GGUF (converted by Unsloth) | `models/mtp-gemma-4-E2B-it.gguf` | Derived from the Gemma 4 weights, so Apache 2.0; check the licence field of the [repository](https://huggingface.co/unsloth/gemma-4-E2B-it-GGUF). |
| llama.cpp / ggml, build b12844 | `runtime/llama-b12844/*` | MIT, © The ggml authors |
| NVIDIA CUDA runtime libraries: `cudart64_13.dll`, `cublas64_13.dll`, `cublasLt64_13.dll` (CUDA 13.5) | `runtime/llama-b12844/cuda/` only, and only in full bundles you build yourself; downloaded by `pi-host fetch` otherwise | NVIDIA CUDA Toolkit EULA, redistributable components (see below) |
| LLVM OpenMP runtime (`libomp.dll`) | `runtime/*` | Apache 2.0 with LLVM exceptions |

## NVIDIA CUDA runtime

**Bundles published by this project contain no NVIDIA files.** They are built with `--public`: the manifest lists
the CUDA runtime as a download, and `pi-host fetch` downloads it from the
[llama.cpp b12844 release](https://github.com/ggml-org/llama.cpp/releases/tag/b12844) (pinned by size and sha256)
only on PCs with an NVIDIA GPU. [docs/cuda.md](docs/cuda.md) lists every way to get it, including offline. The conditions below apply to you when you build or fill a bundle that contains
the CUDA runtime (`build_bundle.py` without `--public`, or `pi-host fetch --to-bundle` on an NVIDIA PC) and ship it
in your app.

The CUDA runtime folder contains three NVIDIA files, unmodified and signed by NVIDIA Corporation. They come from
the `cudart-llama-bin-win-cuda-13.5-x64.zip` package of the llama.cpp b12844 release.

| File | Version | Attachment A component |
| --- | --- | --- |
| `cudart64_13.dll` | 6.14.11.13050 | CUDA Runtime (`cudart.dll`) |
| `cublas64_13.dll` | 6.14.11.13100 | CUDA BLAS Library (`cublas.dll`) |
| `cublasLt64_13.dll` | 6.14.11.13100 | CUDA BLAS Library (`cublasLt.dll`) |

All three are on the redistributable list in Attachment A of the
[CUDA Toolkit EULA, Release 13.5](https://docs.nvidia.com/cuda/pdf/EULA.pdf) (checked 2026-11-30). Attachment A
covers names with the version number embedded, such as `cudart64_13.dll`. No other NVIDIA files are bundled; the
NVIDIA display driver is not redistributable and is not included. It is already on every PC with an NVIDIA card.

Conditions from section 1.1.2 of that EULA that apply to anyone who ships this bundle:

1. Your application must have material functionality beyond the NVIDIA files.
2. The NVIDIA files may only be accessed by your application.
3. Your own licence terms must be consistent with NVIDIA's EULA, including its restrictions and the protection
   of NVIDIA's intellectual property.
4. Do not modify the files. Ship them as they are in the bundle.

Condition 2 and the shared host: pi-host installs one copy of the runtime per Windows user and every app that
uses PackagedIntelligence on that PC shares it. For apps you publish yourself this is your application using its
own component. If you distribute the bundle to other developers to ship in their apps, each of them is a
distributor under NVIDIA's EULA in their own right. Read the EULA yourself, or ask NVIDIA
(nvidia-compute-license-questions@nvidia.com) if your case is unusual. This note is not legal advice.

If you do not want to ship NVIDIA's files, build the bundle with `--backends vulkan,cpu` (NVIDIA cards then use
Vulkan, about 25% slower), or with `--download-backends cuda` so that each player's PC downloads the CUDA runtime
from llama.cpp on first run.
