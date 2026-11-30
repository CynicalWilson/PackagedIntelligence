# Contributing to PackagedIntelligence

Thanks for helping. This project ships a small local LLM inside apps and games, so the bar is: it must work on a
stranger's PC with nothing installed, and it must never break the app that embeds it.

## Ways to help

- **Try it and report.** Run `pi-host doctor --bundle pi` and open a bug or a hardware report. Results from GPUs
  and laptops other than an RTX 4090 are especially welcome.
- **Pick up an issue** labelled `good first issue` or `help wanted`.
- **Add a recipe** in `examples/`: one runnable file that checks its own result, plus a README with goal, calls,
  pattern and pitfalls.
- **Port it.** Linux and macOS support, and engine samples (Unreal, Godot), are on the roadmap.

For anything bigger than a bug fix, open an issue first so we can agree on the approach before you write code.

## Ground rules

- **No dependencies.** Go standard library, Python standard library, C# BCL only.
- **Keep the SDKs feature-identical.** A change to `dates.py` goes into `Dates.cs` too, with a test in
  `tests/test_dates.py` and a check in `sdk/csharp/Demo/Program.cs`.
- **Handle model weaknesses in code, not prompts** (dates, arithmetic, formats). See `docs/prompting-gemma.md`.
- **Use `127.0.0.1`, never `localhost`** (IPv6 stall on Windows).
- Keep the README's "For AI agents" section in sync when an SDK function, a command or the bundle layout changes.
- Add a line to `CHANGELOG.md` under "Unreleased" for anything a user would notice.

## Building and testing

Details in [docs/building.md](docs/building.md).

| What | Command | Needs |
| --- | --- | --- |
| Unit tests | `python -m unittest discover tests` | Python 3.9+ |
| pi-host | `cd host && go build ./... && go vet ./...` | Go 1.22+ (any OS) |
| C# SDK | `dotnet build sdk/csharp/PackagedIntelligence` | .NET 8 SDK |
| End to end | `python tests/e2e.py` (+ `--keep --backend vulkan\|cpu`) | Windows x64 and a built bundle |
| Recipes | `python examples/run_all.py` | Windows x64 and a built bundle |

CI runs the first three on every pull request; it has no GPU. If your change touches the host, backends or
SDK behaviour, run the end-to-end test on Windows and say in the PR which backend(s) you tested.

## Pull requests

- One topic per PR, with a short description of what and why.
- Tests for new behaviour where they can run without a GPU.
- By contributing you agree that your contribution is licensed under the project's licence (see `LICENSE`).

## Using AI coding agents

Welcome. Point your agent at `AGENTS.md`. You are responsible for what it submits: run the tests and read the diff
before opening the PR.

## Conduct and contact

Everyone taking part follows the [Code of Conduct](CODE_OF_CONDUCT.md). For anything that does not fit an issue or
a discussion (conduct reports, security, licensing, partnerships), write to [cynicalwilson13@gmail.com](mailto:cynicalwilson13@gmail.com).
