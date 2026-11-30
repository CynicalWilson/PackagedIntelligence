# pi-host reference

`pi-host.exe` is a 6.5 MB Go program with no dependencies. Apps normally only call `ensure` through the SDK.

## Commands

| Command | What it does |
| --- | --- |
| `ensure [--bundle DIR] [--app ID] [--fetch] [--timeout S]` | Install from the bundle if needed, register the app, start the host if it is not running, wait until the model is loaded, print host.json. Exit 0 = ready. |
| `install --bundle DIR [--app ID]` | Only the install and registration part (for installers). |
| `fetch [--bundle DIR] [--to-bundle]` | Download missing models listed in the manifest, verifying size and sha256, with progress (GB, %, MB/s, time left). With `--to-bundle`, save them into the bundle's `models` folder, which turns a slim bundle into a full offline one. Models already in the shared store (or, without `--to-bundle`, in the bundle) are copied and verified instead of downloaded. Runtimes the manifest lists under `runtime.downloads` (the CUDA runtime in release bundles) are downloaded too, verified against size and sha256, but only on a PC with an NVIDIA GPU (`--cuda` forces it). `--from DIR` uses model files and llama.cpp archives you downloaded yourself, verified the same way; see [cuda.md](cuda.md). |
| `serve` | Run the host in the foreground. Started by `ensure`; useful for debugging. |
| `status [--show-token]` | Print host.json and whether it answers. The access token is hidden unless you pass `--show-token`. It only grants access to the local model server for this Windows user, but don't paste it into bug reports. |
| `stop` | Stop the host and the model server. |
| `doctor [--bundle DIR] [--verify]` | Show the store, models, runtimes, GPUs with free memory, the backend that would be chosen and the exact llama-server command line. With `--bundle`, also check that bundle (pi-host, runtimes, model files and sizes; `--verify` checks the sha256 of each model, reading 3.4 GB) and, if nothing is installed yet, list GPUs with the bundle's runtime. |
| `uninstall --app ID [--purge]` | Unregister an app; with `--purge`, delete models and runtime when no app is left. |
| `version` | Print the version. |

## Environment variables

| Variable | Effect |
| --- | --- |
| `PI_HOME` | Location of the shared store (default `%LOCALAPPDATA%\PackagedIntelligence`). |
| `PI_BACKEND` | `auto` (default), `cuda`, `vulkan` or `cpu`. A forced GPU backend skips the free-memory check. |
| `PI_BUNDLE` | Used by the SDKs as the default bundle folder. |

## package.json

Written by `tools/build_bundle.py`; one in every bundle, the newest one in the store.

```json
{
  "package_version": "0.1.0",
  "api": 1,
  "runtime": {"id": "llama-b12844", "backends": ["cuda", "vulkan", "cpu"]},
  "models": [
    {"id": "gemma-4-e2b-it-qat-q4_0", "role": "main", "file": "gemma-4-E2B_q4_0-it.gguf",
     "size": 3349516256, "sha256": "…", "url": "https://huggingface.co/google/gemma-4-E2B-it-qat-q4_0-gguf/resolve/main/gemma-4-E2B_q4_0-it.gguf"},
    {"id": "gemma-4-e2b-it-mtp", "role": "draft", "file": "mtp-gemma-4-E2B-it.gguf",
     "size": 97817664, "sha256": "…", "url": "https://huggingface.co/unsloth/gemma-4-E2B-it-GGUF/resolve/main/mtp-gemma-4-E2B-it.gguf"}
  ],
  "server": {"ctx": 32768, "parallel": 4, "sleep_idle_seconds": 300, "min_free_vram_mib": 3500,
             "draft_n_max": 2, "alias": "gemma-4-e2b"}
}
```

### `server` settings

| Key | Default | Meaning |
| --- | --- | --- |
| `ctx` | 32768 | total context in tokens, shared by all slots |
| `parallel` | 4 | requests processed at the same time |
| `sleep_idle_seconds` | 300 | unload the model after this much idle time (-1 = never) |
| `min_free_vram_mib` | 3500 | free graphics memory needed to use a GPU |
| `draft_n_max` | 2 | tokens drafted by the speed add-on per step (2 measured fastest) |
| `no_draft_on_cpu` | false | switch the speed add-on off on CPU |
| `cpu_threads` | half the logical cores, at most 8 | CPU threads (more does not help: generation is memory-bandwidth bound) |
| `alias` | gemma-4-e2b | model name reported by the API |
| `extra_args` | [] | extra llama-server arguments, appended last |

Fixed flags (from the benchmark): `--jinja --reasoning-budget 0 -fa on --swa-full --ctx-checkpoints 64
--checkpoint-min-step 16 --kv-unified --fit off --no-webui`. `--swa-full` and the checkpoint flags let the
server reuse cached prompt prefixes with Gemma's sliding-window attention, which halves decision latency.

## host.json

Written when the model is ready, deleted when the host stops. See [http-api.md](http-api.md#1-find-or-start-the-host) for
the fields.

## Logs

| File | Contains |
| --- | --- |
| `logs\host.log` | backend notes, the chosen backend and full command line, ready time, crashes, fallbacks |
| `logs\server.log` | llama-server output for the current run |
| `logs\server.prev.log` | the run before |
