# Notes for Claude working in this repo

PackagedIntelligence ships Gemma 4 E2B inside apps: `pi-host` (Go, `host/`) supervises a pinned llama-server;
SDKs in `sdk/python` and `sdk/csharp`; docs in `docs/`. Read `docs/concepts.md` first.

- Keep both SDKs feature-identical. A change to one (especially `dates.py` / `Dates.cs`) goes into the other,
  with a test in `tests/test_dates.py` and a check in `sdk/csharp/Demo/Program.cs`.
- No dependencies: Go stdlib only, Python stdlib only, C# BCL only (MiniJson instead of a JSON package).
- Use `127.0.0.1`, never `localhost` (IPv6 stall on Windows).
- Model weaknesses are handled in code, not prompts: dates (grounding), exact formats (schemas), trick questions
  (`answer()` evidence check), arithmetic (do it in code). See `docs/prompting-gemma.md`.
- Tests: `python -m unittest discover tests`, then `python tests/e2e.py --bundle dist/pi` on Windows (+ `--keep
  --backend vulkan|cpu`), and `dotnet run --project sdk/csharp/Demo -- dist/pi`.
- When building an app on this package, start from `docs/quickstart-*.md` and prefer `choose()`/`json()` over
  free-text parsing.
