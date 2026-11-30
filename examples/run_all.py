"""Run every example and print a pass/fail table. Exit code 0 when all pass."""
import shutil
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
PY = sorted(p for p in HERE.glob("[0-9][0-9]-*/main.py"))
CS = sorted(p for p in HERE.glob("[0-9][0-9]-*/*.csproj"))


def run(name, cmd):
    t = time.perf_counter()
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    ok = r.returncode == 0 and r.stdout.rstrip().endswith("OK")
    if not ok:
        print(f"--- {name} output ---\n{r.stdout[-3000:]}\n{r.stderr[-3000:]}")
    return name, ok, time.perf_counter() - t


def main():
    results = [run(p.parent.name, [sys.executable, str(p)]) for p in PY]
    if CS and shutil.which("dotnet"):
        results += [run(p.parent.name, ["dotnet", "run", "--project", str(p)]) for p in CS]
    elif CS:
        print("dotnet not found: skipping C# examples")
    for name, ok, secs in results:
        print(f"{'PASS' if ok else 'FAIL'}  {name:28} {secs:6.1f} s")
    sys.exit(0 if all(ok for _, ok, _ in results) else 1)


if __name__ == "__main__":
    main()
