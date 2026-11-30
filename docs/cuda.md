# NVIDIA CUDA runtime

PackagedIntelligence runs fastest on NVIDIA cards with llama.cpp's CUDA backend (369 tokens/s on an RTX 4090, against
274 with Vulkan). That backend needs three NVIDIA libraries: `cudart64_13.dll`, `cublas64_13.dll` and
`cublasLt64_13.dll`. **The bundles this project publishes do not contain them.** This page explains why, and the
ways to get them.

## Why they are not in the release bundle

NVIDIA lets these files be redistributed only as part of *your application*, used only by that application, under
the conditions of the [CUDA Toolkit EULA](https://docs.nvidia.com/cuda/pdf/EULA.pdf) (section 1.1.2; NOTICE.md lists
them). A public download of this project is not an application, so it does not carry NVIDIA files. Your own app can
carry them if you accept those conditions (option 3 below).

Without the CUDA runtime nothing breaks: NVIDIA cards use Vulkan, about 25% slower, and AMD, Intel and CPU-only PCs
never need it.

## Ways to get it

| | How | Downloads | Who it suits |
| --- | --- | --- | --- |
| 1. Automatic | `pi-host fetch`, or connect with `fetch=True` (Python) / `fetch: true` (C#) | 0.66 GB from the [llama.cpp b12844 release](https://github.com/ggml-org/llama.cpp/releases/tag/b12844), once per PC, only if an NVIDIA GPU is found | most apps and developers |
| 2. Offline or locked down | download the two archives elsewhere, then `pi-host fetch --from <folder>` | none on the target PC | PCs without internet, studios that mirror downloads |
| 3. In your app's bundle | `pi-host fetch --bundle pi --to-bundle --cuda`, or `build_bundle.py` without `--public` | none for players | apps that must work offline on first run; you then ship NVIDIA's files under their EULA |
| 4. Not at all | `build_bundle.py --backends vulkan,cpu` | none | apps that want no NVIDIA files and no extra download |

Every archive is checked against the size and SHA-256 pinned in `package.json` before anything is extracted. Only
`llama-server.exe`, its libraries and licence files are kept.

### 1. Automatic download

```powershell
pi\pi-host.exe fetch --bundle pi        # models if missing, plus the CUDA runtime on NVIDIA PCs
```

It goes into the shared store (`%LOCALAPPDATA%\PackagedIntelligence\runtime\llama-b12844\cuda\`), so every app on
the PC uses the same copy. Until it is there, the host uses Vulkan. After it arrives, run `pi-host stop`; the next
connect picks CUDA.

### 2. Offline or locked-down PCs

On any PC with internet, download these two files (do not unpack them):

- [llama-b12844-bin-win-cuda-13.5-x64.zip](https://github.com/ggml-org/llama.cpp/releases/download/b12844/llama-b12844-bin-win-cuda-13.5-x64.zip) (233 MB)
- [cudart-llama-bin-win-cuda-13.5-x64.zip](https://github.com/ggml-org/llama.cpp/releases/download/b12844/cudart-llama-bin-win-cuda-13.5-x64.zip) (426 MB)

Copy them to the target PC, for example into `D:\pi-downloads`, then:

```powershell
pi\pi-host.exe fetch --bundle pi --from D:\pi-downloads
```

`--from` is also checked for the model files (`gemma-4-E2B_q4_0-it.gguf`, `mtp-gemma-4-E2B-it.gguf`), so one folder
can make a slim bundle complete without any download.

### 3. Shipping CUDA inside your app

```powershell
pi\pi-host.exe fetch --bundle pi --to-bundle --cuda     # fills pi\runtime\llama-b12844\cuda\ (and pi\models\)
```

`--cuda` fetches it even on a build machine without an NVIDIA GPU. From then on your installer carries NVIDIA's
files, so the EULA conditions in [NOTICE.md](../NOTICE.md#nvidia-cuda-runtime) apply to you: your app does more
than the NVIDIA files, only your app uses them, your terms are consistent with NVIDIA's, and the files are
unmodified. If you are unsure whether your case fits, ask NVIDIA (nvidia-compute-license-questions@nvidia.com).

## The driver

The CUDA runtime also needs an NVIDIA display driver new enough for CUDA 13 (driver 580 or newer). The driver is not
redistributable and is never bundled; every PC with an NVIDIA card has one, and players update it through the NVIDIA
App or nvidia.com. If the driver is too old, the CUDA backend fails to start and the host falls back to Vulkan by
itself. `pi-host doctor --bundle pi` shows which backend it picks and why.

You do **not** need to install the CUDA Toolkit.
