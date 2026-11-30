# Instructions for AI agents

PackagedIntelligence ships Google's Gemma 4 E2B inside Windows apps and games: a shared local host (`pi-host`)
plus Python and C# SDKs, with an HTTP API for every other language.

## Integrating it into another project

Read **[README.md → For AI agents](README.md#for-ai-agents)** and follow its steps in order:

1. check the target runs on Windows x64;
2. get the `pi` bundle (release download or `python tools\build_bundle.py`);
3. add the SDK for the project's stack and place the bundle;
4. connect once at startup and keep working if that fails;
5. pick the right function per task (`chat`, `json`, `choose`, `answer`, `call_tools`, `warm`), and read the
   closest recipes in [examples/](examples/README.md) before planning;
6. follow the model rules: formats from schemas, dates and arithmetic in code, documents through `answer()`,
   commands through `choose()` plus code;
7. run the verify script, then wire the bundle into the installer and uninstaller.

The short version of the model rules: **let the model do language; let code do arithmetic, dates and formats.**

## Changing this repository

- Read `docs/concepts.md` first. pi-host is in `host/` (Go), SDKs in `sdk/python` and `sdk/csharp`, docs in `docs/`.
- Keep both SDKs feature-identical. A change to `dates.py` goes into `Dates.cs` too, with a test in
  `tests/test_dates.py` and a check in `sdk/csharp/Demo/Program.cs`.
- No dependencies: Go standard library, Python standard library, C# BCL only (`MiniJson` instead of a JSON package).
- Use `127.0.0.1`, never `localhost` (IPv6 stall on Windows).
- Tests: `python -m unittest discover tests`; on Windows `python tests\e2e.py` (add `--keep --backend vulkan|cpu`
  for the other backends) and `dotnet run --project sdk\csharp\Demo -- dist\pi`.
- New recipes go in `examples/` (one runnable file that checks its own result, plus a README with goal, calls,
  pattern, pitfalls); run `python examples\run_all.py` before pushing.
- Keep the README's "For AI agents" section in sync when an SDK function, a command or the bundle layout changes.
