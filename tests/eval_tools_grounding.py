"""Does SDK date grounding fix Gemma's tool-call dates? Runs the benchmark's tools set (32 items)
twice through the SDK: grounding off (today's date only in the system prompt, as in the benchmark)
and grounding on (SDK rewrites relative dates/times). Needs the bench folder for the data and scorer.

    python tests/eval_tools_grounding.py --bench C:/Users/max_w/bundled-llm-bench/gemma
"""
import argparse, json, os, re, sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "sdk" / "python"))
ap = argparse.ArgumentParser()
ap.add_argument("--bench", required=True)
ap.add_argument("--bundle", default=str(ROOT / "dist" / "pi"))
ap.add_argument("--home", default=str(ROOT / ".test-home"))
a = ap.parse_args()
os.environ.setdefault("PI_HOME", a.home)
sys.path.insert(0, a.bench)
from scoring import value_eq  # noqa: E402
import packaged_intelligence as pi  # noqa: E402

E = Path(a.bench) / "evals"
tools = json.loads((E / "tools_schema.json").read_text(encoding="utf-8"))
items = [json.loads(l) for l in (E / "tools.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
ai = pi.connect(app_id="eval", bundle_dir=a.bundle)
SYS = "You are the assistant built into a desktop app. Use a tool when the user's request needs one; otherwise answer normally."


def _norm(x):
    return re.sub(r"\s+", " ", str(x)).strip().lower()


def arg_ok(exp, got):  # same rule as the benchmark's run_evals.arg_ok
    if isinstance(exp, list):
        return any(_norm(a) in _norm(json.dumps(got, ensure_ascii=False) if not isinstance(got, str) else got) for a in exp)
    if isinstance(exp, str) and re.match(r"^\d{4}-\d{2}-\d{2}", exp):
        g = re.sub(r"[T ]", "T", str(got or ""))[:len(exp)].replace(" ", "T")
        return g.startswith(exp[:16]) or (len(exp) == 10 and str(got or "").startswith(exp))
    return value_eq(exp, got)


def now_of(ctx):
    m = re.search(r"(\d{4}-\d{2}-\d{2}).*?(\d{1,2}:\d{2})", ctx or "")
    return datetime.fromisoformat(f"{m.group(1)}T{int(m.group(2).split(':')[0]):02d}:{m.group(2).split(':')[1]}") if m else None


out = {}
for mode in ("off", "on"):
    ai.ground_dates = mode == "on"
    rows = []
    for it in items:
        system = SYS if mode == "on" else SYS + " " + it.get("context", "")
        calls = ai.call_tools(it["request"], tools, system=system, today=now_of(it.get("context")) if mode == "on" else False,
                              required=False, max_tokens=300)
        got = {"name": calls[0].name, "arguments": calls[0].arguments} if calls else None
        exp = it["expected"]
        if exp is None:
            ok = name_ok = got is None
        else:
            name_ok = bool(got) and got["name"] == exp["name"]
            ok = name_ok and all(arg_ok(v, got["arguments"].get(k)) for k, v in exp["arguments"].items())
        rows.append({"id": it["id"], "ok": ok, "name_ok": name_ok, "got": got, "expected": exp})
    out[mode] = {"function_and_args": sum(r["ok"] for r in rows) / len(rows), "function": sum(r["name_ok"] for r in rows) / len(rows),
                 "misses": [r for r in rows if not r["ok"]]}
    print(mode, round(out[mode]["function_and_args"], 3), round(out[mode]["function"], 3), flush=True)
(ROOT / ".cache").mkdir(exist_ok=True)
(ROOT / ".cache" / "eval_tools_grounding.json").write_text(json.dumps(out, indent=1, ensure_ascii=False), encoding="utf-8")
