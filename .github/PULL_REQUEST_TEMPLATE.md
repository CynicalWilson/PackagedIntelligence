## What and why

<!-- One or two sentences. Link the issue if there is one: "Fixes #123". -->

## How it was tested

- [ ] `python -m unittest discover tests`
- [ ] `go vet ./...` in `host/` (if the host changed)
- [ ] End to end on Windows: `python tests/e2e.py` — backend(s): <!-- cuda / vulkan / cpu -->
- [ ] Not applicable (docs only)

## Checklist

- [ ] Both SDKs changed if behaviour changed (Python and C# stay feature-identical)
- [ ] No new dependencies
- [ ] `CHANGELOG.md` updated if users will notice
- [ ] README "For AI agents" section updated if an SDK function, command or bundle layout changed
