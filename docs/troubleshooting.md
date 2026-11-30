# Troubleshooting

Start with `pi-host doctor --bundle <your pi folder>` (run the `pi-host.exe` inside the bundle). It checks the
bundle's files, shows what is installed, every GPU with its free memory, the backend it would choose and why,
and the exact server command. It works before anything is installed, which is when a first connect usually fails.
Then read `logs\host.log` and `logs\server.log` in the store.

| Symptom | Likely cause | Fix |
| --- | --- | --- |
| `pi-host not found` | no bundle passed and nothing installed | pass `bundle_dir` / `bundleDir`, set `PI_BUNDLE`, or put the bundle at `<app>\pi` |
| `model … is not installed` | slim bundle, no download yet | connect with `fetch=True` or run `pi-host fetch` |
| `sha256 mismatch` while installing | corrupt or wrong model file in the bundle | rebuild the bundle; the bad copy was not kept |
| Backend is `cpu` on a gaming PC | another program held the GPU when the host started (`doctor` shows free memory), or no GPU runtime in the bundle | close it, then `pi-host stop` and connect again; or ship the Vulkan/CUDA runtime |
| Backend is `vulkan` on NVIDIA | the CUDA runtime is not installed yet (release bundles leave it out), or the NVIDIA driver is older than 580 | run `pi-host fetch` (offline: `--from <folder>`), then `pi-host stop`; update the driver. See [cuda.md](cuda.md) |
| `fetch` says "no NVIDIA GPU found" on a build machine | you are preparing a bundle for other PCs | add `--cuda` |
| First reply after a break takes ~1.5 s | the model went to sleep after 5 idle minutes | call `warm()` when a scene loads, or set `sleep_idle_seconds: -1` |
| `host did not become ready` | the server crashed while loading | read `logs\server.log`; try `PI_BACKEND=cpu` to rule out the GPU driver |
| Requests fail right after an update | an old host is still running | `pi-host stop`; the next connect starts the new version |
| `HTTP 400 … context` | prompt plus reply longer than the context | shorten the input or raise `server.ctx` |
| JSON cut off | `max_tokens` too small for the schema | raise `max_tokens` |
| `choose()` coverage below 0.5 | options unclear, or the question invites free text | shorter, more distinct options; add context |
| Wrong dates in tool calls | grounding switched off, or an unsupported phrase | keep grounding on; pass `today=`; resolve other phrases in your code |
| Antivirus quarantines `pi-host.exe` | unsigned executable starting a local server | sign `pi-host.exe` with your code-signing certificate |
| Python waits ~20 s per request | a client used `localhost`, which resolves to IPv6 first on some PCs | the SDKs always use `127.0.0.1`; do the same in your own HTTP code |
