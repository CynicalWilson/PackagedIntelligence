"""Invoice extraction: json() pulls the fields, code checks the arithmetic and normalises the numbers."""
import datetime as dt
from decimal import Decimal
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

SCHEMA = {
    "type": "object",
    "properties": {
        "vendor": {"type": "string"},
        "invoice_number": {"type": "string"},
        "invoice_date_as_written": {"type": "string"},  # copied; code converts it (see parse_date)
        "currency": {"type": "string", "enum": ["EUR", "USD", "GBP", "CHF"]},
        "lines": {"type": "array", "items": {"type": "object", "properties": {
            "description": {"type": "string"}, "quantity": {"type": "number"}, "unit_price": {"type": "number"}},
            "required": ["description", "quantity", "unit_price"]}},
        "total": {"type": "number"},
    },
    "required": ["vendor", "invoice_number", "invoice_date_as_written", "currency", "lines", "total"],
}

INVOICE = """Hoffmann Werkzeuge GmbH, Industriestr. 4, 70565 Stuttgart
RECHNUNG Nr. RE-2026-0417          Datum: 12.11.2026
Pos  Beschreibung              Menge   Einzelpreis
1    Akkuschrauber 18V           2      129,90 EUR
2    Bitsatz 32-tlg.             5       14,50 EUR
3    Versandpauschale            1        6,90 EUR
Gesamtbetrag: 339,20 EUR   Zahlbar innerhalb 14 Tagen."""


def parse_date(written):
    """Convert the date in code. Asking the model to reformat it gives scrambled digits (see README)."""
    for fmt in ("%d.%m.%Y", "%Y-%m-%d", "%d/%m/%Y", "%m/%d/%Y", "%d. %B %Y", "%B %d, %Y"):
        try:
            return dt.datetime.strptime(written.strip(), fmt).date().isoformat()
        except ValueError:
            pass
    return None   # unknown format: flag for review


def extract(ai, text):
    data = ai.json(text, SCHEMA, system="Extract the invoice. Numbers as plain numbers (1249.5, not 1.249,50). "
                                        "Copy values exactly; do not calculate anything.", today=False)
    data["invoice_date"] = parse_date(data["invoice_date_as_written"])
    # The model reads; code calculates. Never ask the model to add up the lines.
    computed = sum(Decimal(str(l["quantity"])) * Decimal(str(l["unit_price"])) for l in data["lines"])
    data["lines_sum"] = float(computed)
    problems = []
    if abs(computed - Decimal(str(data["total"]))) >= Decimal("0.01"):
        problems.append("lines do not add up to the total")
    if data["invoice_date"] is None:
        problems.append("date not understood")
    if data["invoice_number"] not in text:
        problems.append("invoice number not found in the text")
    data["check"] = "ok" if not problems else "REVIEW: " + "; ".join(problems)
    return data


def main():
    ai = pi.connect(app_id="pi-examples", bundle_dir=BUNDLE)
    d = extract(ai, INVOICE)
    for k, v in d.items():
        print(f"{k:15} {v}")
    assert d["vendor"].startswith("Hoffmann") and d["currency"] == "EUR"
    assert d["invoice_date"] == "2026-11-12", d["invoice_date"]
    assert d["check"] == "ok", d
    print("OK")


if __name__ == "__main__":
    main()
