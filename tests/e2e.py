"""End-to-end test against a real bundle on this PC.

    python tests/e2e.py --bundle dist/pi [--home .test-home] [--backend auto|cuda|vulkan|cpu]

Installs the bundle into a throwaway PI_HOME, starts the host through the SDK and checks every SDK
feature, concurrency, crash recovery and stop. Prints a JSON summary at the end.
"""
import argparse, json, os, shutil, subprocess, sys, threading, time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "sdk" / "python"))

ap = argparse.ArgumentParser()
ap.add_argument("--bundle", default=str(ROOT / "dist" / "pi"))
ap.add_argument("--home", default=str(ROOT / ".test-home"))
ap.add_argument("--backend", default="auto")
ap.add_argument("--keep", action="store_true", help="reuse the existing test home (skip the fresh install)")
a = ap.parse_args()
os.environ["PI_HOME"] = a.home
os.environ["PI_BACKEND"] = a.backend

import packaged_intelligence as pi  # noqa: E402

results, fails = {}, []


def check(name, cond, detail=""):
    results[name] = {"ok": bool(cond), "detail": detail}
    print(("PASS " if cond else "FAIL ") + name + (f"  [{detail}]" if detail else ""), flush=True)
    if not cond:
        fails.append(name)


exe = Path(a.bundle) / "pi-host.exe"
subprocess.run([str(exe), "stop"], capture_output=True)
if not a.keep and Path(a.home).exists():
    shutil.rmtree(a.home)

t0 = time.time()
ai = pi.connect(app_id="e2e-test", bundle_dir=a.bundle)
check("connect (fresh install + start)", ai.health(), f"{time.time() - t0:.1f}s, backend={ai.backend}, draft={ai.info.get('draft')}, device={ai.info.get('device_name')}")

t0 = time.time()
ai2 = pi.connect(app_id="e2e-test-2", bundle_dir=a.bundle)
check("second app reuses the same host", ai2.info["port"] == ai.info["port"], f"{time.time() - t0:.2f}s")

t0 = time.perf_counter()
txt = ai.chat("Can you fix my sword before nightfall?", system="You are Brenna, a gruff blacksmith. Reply in one short sentence.", max_tokens=60)
check("chat", len(txt) > 5, f"{time.perf_counter() - t0:.3f}s: {txt!r}")

pieces = list(ai.chat("Count from 1 to 5.", stream=True, max_tokens=40, temperature=0))
check("chat stream", len(pieces) > 1 and "3" in "".join(pieces), f"{len(pieces)} pieces")

schema = {"type": "object", "properties": {"vendor": {"type": "string"}, "total": {"type": "number"},
          "currency": {"type": "string", "enum": ["EUR", "USD", "GBP"]}}, "required": ["vendor", "total", "currency"]}
t0 = time.perf_counter()
j = ai.json("Invoice from Hoffmann GmbH. Amount due: 1.249,50 EUR. Payable within 14 days.", schema,
            system="Extract the invoice fields.")
check("json with schema", j.get("vendor", "").startswith("Hoffmann") and abs(j.get("total", 0) - 1249.5) < 0.01 and j.get("currency") == "EUR",
      f"{time.perf_counter() - t0:.3f}s: {j}")

t0 = time.perf_counter()
c = ai.choose("The player just insulted the guard captain in front of his men. What does the captain do?",
              ["Laughs it off", "Arrests the player", "Offers the player a drink", "Ignores it"])
check("choose", c.option == "Arrests the player" and c.coverage > 0.5, f"{(time.perf_counter() - t0) * 1000:.0f} ms: {c.option} p={c.probability:.2f} coverage={c.coverage}")

doc = ("The Model K2 kettle holds 1.7 litres. It switches off automatically when the water boils. "
       "The warranty covers two years from the date of purchase. Descale it every month in hard-water areas.")
a1 = ai.answer("How long is the warranty?", doc)
a2 = ai.answer("What colour is the kettle?", doc)
a3 = ai.answer("How many litres does the Model K3 hold?", doc, detailed=True)
check("answer (found)", "two years" in a1.lower() or "2 years" in a1.lower(), a1)
check("answer (not in document -> exact sentinel)", a2 == pi.NOT_IN_DOCUMENT, a2)
check("answer (trick question)", True, f"{a3.text!r} found={a3.found} evidence={a3.evidence!r} (informational)")

tools = [{"type": "function", "function": {"name": "create_reminder", "description": "Create a reminder",
          "parameters": {"type": "object", "properties": {"text": {"type": "string"}, "date": {"type": "string", "description": "YYYY-MM-DD"}},
                         "required": ["text", "date"]}}},
         {"type": "function", "function": {"name": "send_email", "description": "Send an email",
          "parameters": {"type": "object", "properties": {"to": {"type": "string"}, "body": {"type": "string"}}, "required": ["to", "body"]}}}]
from datetime import date, timedelta  # noqa: E402
fri = date.today() + timedelta(days=((4 - date.today().weekday()) % 7) or 7)
calls = ai.call_tools("Remind me to call the dentist on Friday", tools)
check("call_tools with date grounding", calls and calls[0].name == "create_reminder" and calls[0].arguments.get("date") == fri.isoformat(),
      str([(x.name, x.arguments) for x in calls]))

# concurrency: 4 parallel requests from two clients
errs, times = [], []
def worker(cl, i):
    try:
        t = time.perf_counter(); cl.chat(f"Give me one fun fact about the number {i}.", max_tokens=60); times.append(time.perf_counter() - t)
    except Exception as e:
        errs.append(repr(e))
ths = [threading.Thread(target=worker, args=(ai if i % 2 else ai2, i)) for i in range(6)]
t0 = time.perf_counter(); [t.start() for t in ths]; [t.join() for t in ths]
check("6 concurrent requests from 2 apps", not errs, f"wall {time.perf_counter() - t0:.2f}s, max {max(times or [0]):.2f}s {errs[:1]}")

# crash recovery: kill llama-server, the host restarts it on a new port, the client reconnects
old_port = ai.info["port"]
subprocess.run(["taskkill", "/F", "/PID", str(ai.info["server_pid"])], capture_output=True)
time.sleep(1)
t0 = time.time()
try:
    txt = ai.chat("Say OK.", max_tokens=5)
    check("recovers after the model server crashes", bool(txt), f"{time.time() - t0:.1f}s, port {old_port} -> {ai.info['port']}")
except Exception as e:
    check("recovers after the model server crashes", False, repr(e))

st = json.loads(subprocess.run([str(Path(a.home) / "bin" / "pi-host.exe"), "status"], capture_output=True, text=True).stdout or "{}")
check("pi-host status", st.get("healthy") is True, st.get("host", {}).get("backend", ""))
subprocess.run([str(Path(a.home) / "bin" / "pi-host.exe"), "stop"], capture_output=True)
time.sleep(1)
check("pi-host stop", not ai.health())

print(json.dumps({"backend": ai.backend, "failed": fails, "results": results}, indent=1, ensure_ascii=False))
sys.exit(1 if fails else 0)
