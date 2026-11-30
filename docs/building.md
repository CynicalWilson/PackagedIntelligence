# Building and testing

## Requirements

| For | Needs |
| --- | --- |
| pi-host | Go 1.22+ (no modules to download) |
| Bundle | Python 3.9+, internet the first time (llama.cpp release zips), the two model files |
| C# SDK | .NET SDK 8 or newer |
| Tests | a Windows x64 PC; a GPU for the GPU paths |

## pi-host

```powershell
cd host
$env:GOOS="windows"; $env:GOARCH="amd64"
go build -trimpath -ldflags "-s -w" -o ..\dist\pi-host.exe .
```

It cross-compiles from Linux or macOS the same way.

## Models

| File | Source |
| --- | --- |
| `gemma-4-E2B_q4_0-it.gguf` (3.35 GB) | [google/gemma-4-E2B-it-qat-q4_0-gguf](https://huggingface.co/google/gemma-4-E2B-it-qat-q4_0-gguf) |
| `mtp-gemma-4-E2B-it.gguf` (0.10 GB) | [unsloth/gemma-4-E2B-it-GGUF](https://huggingface.co/unsloth/gemma-4-E2B-it-GGUF) |

## Bundle

```powershell
python tools\build_bundle.py --out dist\pi --version 0.1.1 --backends cuda,vulkan,cpu `
  --model main=path\to\gemma-4-E2B_q4_0-it.gguf --model draft=path\to\mtp-gemma-4-E2B-it.gguf
```

`--model` is optional: without it the models are downloaded from Hugging Face into `.cache\models\` once
(3.45 GB). If `dist\pi-host.exe` is missing, the script builds it with Go. So `python tools\build_bundle.py`
on its own produces a full bundle in `dist\pi`.

Runtimes are downloaded from the pinned llama.cpp release (b12844) into `.cache\runtime\` once. Only
`llama-server.exe` and the DLLs it needs are copied into the bundle.

## C# SDK

```powershell
dotnet build sdk\csharp\PackagedIntelligence -c Release
```

## Tests

| Command | Checks | Time |
| --- | --- | --- |
| `python -m unittest discover tests` | date grounding (no host needed) | < 1 s |
| `python tests\e2e.py --bundle dist\pi` | fresh install, start, every Python SDK feature, 2 apps sharing, 6 concurrent requests, crash recovery, stop (14 checks) | ~30 s |
| `python tests\e2e.py --keep --backend vulkan` (and `cpu`) | the same on another backend, reusing the install | ~30 s each |
| `dotnet run --project sdk\csharp\Demo -- dist\pi` | every C# SDK feature, plus the date-grounding cases shared with `tests/test_dates.py` | ~10 s |
| `python tests\eval_tools_grounding.py --bench <bench>\gemma` | tool-calling accuracy with and without date grounding | ~1 min |

The end-to-end test uses a throwaway store in `.test-home` (`PI_HOME`), so it never touches the real one.

## Upgrading llama.cpp

1. Change `LLAMA_BUILD` in `tools/build_bundle.py`. The runtime id becomes `llama-<build>`, so the new runtime
   installs beside the old one.
2. Check that the flags in `host/backend.go` still exist (`llama-server --help`).
3. Rebuild the bundle with a higher `--version` and run all tests on every backend.
