# Shipping your app

## 1. Choose a bundle flavour

| Flavour | Contents | Size | Works offline | Speed on NVIDIA |
| --- | --- | --- | --- | --- |
| **Full** | runtime (CUDA + Vulkan + CPU) + models | 4.4 GB | yes | 369 tokens/s |
| Full without CUDA | runtime (Vulkan + CPU) + models | 3.6 GB | yes | 274 tokens/s (Vulkan) |
| Slim | runtime + no models | about 0.7 GB zipped with CUDA, 0.2 GB without | first run downloads 3.45 GB | same as above |

Recommendation: ship the **full** bundle with CUDA. It is the default of `build_bundle.py` and needs nothing
installed on the player's PC beyond the graphics driver they already have. Leave CUDA out only when download size
matters more than speed on NVIDIA cards.

The host picks the backend on each PC by itself:

| PC | Backend used |
| --- | --- |
| NVIDIA card with 3.5 GB free | CUDA |
| NVIDIA card whose driver is too old for CUDA 13.5, or CUDA fails to start | Vulkan |
| AMD or Intel Arc card with 3.5 GB free | Vulkan |
| Integrated graphics only, or not enough free graphics memory | CPU |

If a backend fails to start, the host tries the next one in that order, so a CUDA problem falls back to Vulkan
rather than straight to the CPU.
Slim only if your installer cannot carry 3.5 GB; it needs internet on first run and depends on the download
URLs in `package.json` staying up (they point at Hugging Face).

```powershell

python tools\build_bundle.py --out dist\pi                       # full, with CUDA (downloads what it needs once)
python tools\build_bundle.py --out dist\pi --backends vulkan,cpu # full, without CUDA
python tools\build_bundle.py --out dist\pi --slim                # slim: models listed (pinned hashes) but not copied
python tools\build_bundle.py --out dist\pi --download-backends cuda  # CUDA runtime downloaded from llama.cpp on NVIDIA PCs
python tools\build_bundle.py --out dist\pi --public              # what the project releases: slim, no NVIDIA files
# --model main=PATH --model draft=PATH uses model files you already have instead of downloading them
```

With a slim bundle, connect with `fetch=True` (Python) / `fetch: true` (C#), or run `pi-host fetch` from your
installer, and show the user that a 3.5 GB download is happening. A bundle built with `--download-backends cuda`
works the same way for the CUDA runtime: `pi-host fetch` downloads 0.66 GB from the llama.cpp release, only on PCs
with an NVIDIA GPU, and until then NVIDIA cards use Vulkan. All the options (automatic, offline with `--from`, inside
your installer, or none) are in [cuda.md](cuda.md).

## 2. Put the bundle in your app

Copy the whole `pi` folder next to your executable. The SDKs look for `<app folder>\pi` automatically;
otherwise pass `bundle_dir` / `bundleDir` or set `PI_BUNDLE`.

| Engine / app | Where |
| --- | --- |
| .NET app | `pi\` in the output folder (`<Content Include="pi\**" CopyToOutputDirectory="PreserveNewest" />`; for a bundle outside the project folder `<Content Include="..\pi\**" LinkBase="pi\" CopyToOutputDirectory="PreserveNewest" />`) |
| Unity | `Assets/StreamingAssets/pi/`, then `Path.Combine(Application.streamingAssetsPath, "pi")` |
| Unreal | Project Settings → Packaging → Additional Non-Asset Directories to Copy → `pi` |
| Python app | next to your entry script, or wherever your packager puts data files |

The bundle may live in a read-only location such as `Program Files`: pi-host only reads it and copies into the
user's `%LOCALAPPDATA%`.

## 3. Installer (optional but recommended)

The SDK installs on first `connect`, which costs 10-20 seconds the first time (it copies 3.5 GB; disk speed decides). To move that
into your installer, run as the installing user:

```
"{app}\pi\pi-host.exe" install --bundle "{app}\pi" --app my-app
```

Example for Inno Setup:

```ini
[Run]
Filename: "{app}\pi\pi-host.exe"; Parameters: "install --bundle ""{app}\pi"" --app my-app"; Flags: runhidden waituntilterminated

[UninstallRun]
Filename: "{app}\pi\pi-host.exe"; Parameters: "uninstall --app my-app --purge"; Flags: runhidden; RunOnceId: "pi-uninstall"
```

Run these as the user, not as an elevated admin account, because the store is per user. If your installer
runs elevated for all users, skip the `[Run]` step and let the first `connect` install per user.

## 4. Uninstall

`pi-host uninstall --app my-app --purge` removes your app's registration. If no other app is registered, it
stops the host and deletes the models and runtime (about 4.4 GB). If other apps remain, it leaves everything.
Without `--purge` it only unregisters.

## 5. Updating

Ship a new bundle with a higher `package_version` (`--version 0.2.0`). On the next `connect`, the store takes
the newer `pi-host`, manifest, runtime and models. Older bundles never downgrade the store. A running host keeps
its old version until it next starts; to switch at once, run `pi-host stop` from your updater.

## 6. Licences

The bundle contains third-party software and model weights. Ship `NOTICE.md` and `LICENSES/` (the builder copies both into the
bundle) and check the licences yourself before distributing:

- **Gemma 4** model weights (Google) — see NOTICE.md and the model card.
- **llama.cpp** (MIT).
- **NVIDIA CUDA runtime** (`cudart64_13.dll`, `cublas64_13.dll`, `cublasLt64_13.dll`), only in the CUDA runtime
  folder. All three are on the redistributable list (Attachment A) of NVIDIA's CUDA 13.5 EULA. The EULA requires
  that your app does more than the NVIDIA files, that only your app uses them, that your own terms are consistent
  with NVIDIA's, and that you ship the files unmodified. NOTICE.md has the details.
- Multi-token-prediction head file from Unsloth's Gemma 4 GGUF repository.
