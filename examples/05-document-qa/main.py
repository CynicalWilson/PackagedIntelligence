"""Document Q&A: answer() replies only from the document and says exactly NOT_IN_DOCUMENT otherwise."""
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
try:
    import packaged_intelligence as pi
except ImportError:  # running from a clone without pip install
    sys.path.insert(0, str(ROOT / "sdk" / "python"))
    import packaged_intelligence as pi

# The bundle: PI_BUNDLE, else the one build_bundle.py writes to dist\pi in this repo.
BUNDLE = os.environ.get("PI_BUNDLE") or str(ROOT / "dist" / "pi")

MANUAL = """KettleOne K2 - User manual
Capacity: 1.7 litres. Power: 2200 W. Boils 1 litre in about 3 minutes.
Cleaning: descale every 4 weeks with a mixture of water and citric acid. Do not put the kettle in a dishwasher.
Safety: the kettle switches off automatically when it is empty or when the lid is open.
Warranty: two years from the date of purchase. Keep the receipt. The warranty does not cover limescale damage.
Support: support@kettleone.example, Monday to Friday, 9:00-17:00."""


def ask(ai, question):
    a = ai.answer(question, MANUAL, detailed=True)   # detailed=True also returns the supporting quote
    return a


def main():
    ai = pi.connect(app_id="pi-examples", bundle_dir=BUNDLE)
    cases = [("How long is the warranty?", True),
             ("Can I wash it in the dishwasher?", True),
             ("How often should I descale it?", True),
             ("What colours is the kettle available in?", False),   # not in the manual
             ("How many watts does the toaster use?", False)]       # trick: similar fact, wrong product
    for q, should_find in cases:
        a = ask(ai, q)
        print(f"Q: {q}\nA: {a.text}\n   evidence: {a.evidence!r}\n")
        assert a.found == should_find, (q, a)
        if not a.found:
            assert a.text == pi.NOT_IN_DOCUMENT
    print("OK")


if __name__ == "__main__":
    main()
