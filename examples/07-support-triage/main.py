"""Support triage: choose() routes each message, json() pulls details, threads use the 4 parallel slots."""
from concurrent.futures import ThreadPoolExecutor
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

QUEUES = ["Billing", "Technical problem", "Account and login", "Feature request", "Spam"]
DETAILS = {"type": "object", "properties": {
    "urgency": {"type": "string", "enum": ["low", "normal", "high"]},
    "order_id": {"type": ["string", "null"], "description": "an order or invoice number if one is mentioned"},
    "summary": {"type": "string", "maxLength": 120}},
    "required": ["urgency", "order_id", "summary"]}

MESSAGES = [
    ("I was charged twice for order #A-77812, please refund one of them.", "Billing"),
    ("The app crashes every time I open the settings page on Android 15.", "Technical problem"),
    ("I can't log in, the password reset email never arrives.", "Account and login"),
    ("Would be great if you added a dark mode to the dashboard.", "Feature request"),
    ("CHEAP WATCHES!!! Click here to win a free iPhone now", "Spam"),
    ("Our whole team is locked out since this morning and we have a client demo in an hour!", "Account and login"),
]


def triage(ai, text):
    c = ai.choose("Which queue should this support message go to?", QUEUES, context=f"Message: {text}")
    queue = c.option if c.probability >= 0.6 else "Needs a human"   # low confidence: do not guess
    details = None if queue == "Spam" else ai.json(text, DETAILS, system="Extract support ticket details. "
                                                   "order_id is null unless the message contains one.",
                                                   today=False, max_tokens=200)
    # A nullable field is not enough: the model still invents ids ("TICKET-20240521-001", "N/A").
    # Keep an extracted id only if it really appears in the message.
    if details and details["order_id"] and details["order_id"].lstrip("#") not in text:
        details["order_id"] = None
    return queue, c.probability, details


def main():
    ai = pi.connect(app_id="pi-examples", bundle_dir=BUNDLE)
    with ThreadPoolExecutor(max_workers=4) as pool:        # the host serves 4 requests at once
        results = list(pool.map(lambda m: triage(ai, m[0]), MESSAGES))
    correct = 0
    for (text, want), (queue, p, details) in zip(MESSAGES, results):
        correct += queue == want
        print(f"[{queue} {p:.2f}] {text[:60]}\n    {details}")
    print(f"{correct}/{len(MESSAGES)} routed as expected")
    assert correct >= len(MESSAGES) - 1
    assert results[0][2]["order_id"] and "77812" in results[0][2]["order_id"]
    assert all(r[2] is None or r[2]["order_id"] is None for r in results[1:]), "only message 1 has an order id"
    assert results[5][2]["urgency"] == "high"
    print("OK")


if __name__ == "__main__":
    main()
