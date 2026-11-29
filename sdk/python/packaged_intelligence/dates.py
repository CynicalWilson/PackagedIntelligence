"""Date grounding: rewrite relative dates ("Friday", "in 3 days", "übermorgen") into ISO dates
before the text reaches the model. Gemma 4 E2B often fails to work these out itself, even when
told today's date, so the SDK does it in code.

    >>> ground_dates("Remind me on Friday", now=date(2026, 11, 29))
    'Remind me on Friday (2026-12-04)'
"""
import re
from datetime import date, datetime, timedelta

WEEKDAYS = {
    "monday": 0, "tuesday": 1, "wednesday": 2, "thursday": 3, "friday": 4, "saturday": 5, "sunday": 6,
    "montag": 0, "dienstag": 1, "mittwoch": 2, "donnerstag": 3, "freitag": 4, "samstag": 5, "sonnabend": 5,
    "sonntag": 6,
}
MONTHS = {
    "january": 1, "jan": 1, "february": 2, "feb": 2, "march": 3, "mar": 3, "april": 4, "apr": 4, "may": 5,
    "june": 6, "jun": 6, "july": 7, "jul": 7, "august": 8, "aug": 8, "september": 9, "sep": 9, "sept": 9,
    "october": 10, "oct": 10, "november": 11, "nov": 11, "december": 12, "dec": 12,
    "januar": 1, "jänner": 1, "februar": 2, "märz": 3, "maerz": 3, "mai": 5, "juni": 6, "juli": 7,
    "oktober": 10, "okt": 10, "dezember": 12, "dez": 12,
}
NUMBERS = {
    "one": 1, "a": 1, "an": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8,
    "nine": 9, "ten": 10, "eins": 1, "einem": 1, "einer": 1, "einen": 1, "zwei": 2, "drei": 3, "vier": 4,
    "fünf": 5, "sechs": 6, "sieben": 7, "acht": 8, "neun": 9, "zehn": 10,
}
FIXED = [  # longest first
    (r"the day after tomorrow", 2), (r"day after tomorrow", 2), (r"the day before yesterday", -2),
    (r"day before yesterday", -2), (r"übermorgen", 2), (r"uebermorgen", 2), (r"vorgestern", -2),
    (r"tomorrow", 1), (r"yesterday", -1), (r"today", 0), (r"tonight", 0), (r"heute", 0), (r"gestern", -1),
    (r"morgen", 1),
]
_wd = "|".join(WEEKDAYS)
_mo = "|".join(sorted(MONTHS, key=len, reverse=True))
_num = r"\d+|" + "|".join(NUMBERS)
_unit_en = r"days?|weeks?"
_unit_de = r"tagen?|wochen?"

PATTERNS = [
    # in 2 hours / in 30 minutes / in half an hour / in zwei Stunden (needs a time of day: now must be a datetime)
    ("rel_time", re.compile(rf"\bin\s+(?:({_num})\s+(hours?|minutes?|mins?|stunden?|minuten?)|(half an hour|einer halben stunde))\b", re.I)),
    # in 3 days / in two weeks / in drei Tagen
    ("rel_in", re.compile(rf"\bin\s+({_num})\s+({_unit_en}|{_unit_de})\b", re.I)),
    # 3 days ago / vor 2 Tagen
    ("rel_ago", re.compile(rf"\b({_num})\s+({_unit_en})\s+ago\b", re.I)),
    ("rel_vor", re.compile(rf"\bvor\s+({_num})\s+({_unit_de})\b", re.I)),
    # next/this/coming Friday, nächsten Freitag, kommenden Montag, Friday
    ("weekday", re.compile(rf"\b(?:(next|this|coming|nächsten|nächster|nächste|kommenden|kommender|diesen|dieser|am)\s+)?({_wd})\b", re.I)),
    # December 5(th), 2026 / Dec 5
    ("md", re.compile(rf"\b({_mo})\.?\s+(\d{{1,2}})(?:st|nd|rd|th)?(?:,?\s+(\d{{4}}))?\b", re.I)),
    # 5 December 2026 / 5. Dezember / 5th of December
    ("dm", re.compile(rf"\b(\d{{1,2}})(?:\.|st|nd|rd|th)?\s+(?:of\s+)?({_mo})\.?(?:\s+(\d{{4}}))?\b", re.I)),
    # today, tomorrow, übermorgen ... (German "Morgen" as a noun = morning, so lower-case only)
    ("fixed", re.compile(r"\b(" + "|".join(p for p, _ in FIXED) + r")\b")),
]


def _n(tok):
    tok = tok.lower()
    return int(tok) if tok.isdigit() else NUMBERS.get(tok, 1)


def _upcoming(today, weekday, explicit_next=False):
    """Nearest future occurrence of weekday (never today). 'next Friday' means the coming Friday."""
    ahead = (weekday - today.weekday()) % 7
    return today + timedelta(days=ahead or 7)


def _month_day(today, month, day, year):
    try:
        if year:
            return date(int(year), month, day)
        d = date(today.year, month, day)
        return d if d >= today - timedelta(days=30) else date(today.year + 1, month, day)
    except ValueError:
        return None


def resolve(match_kind, m, today, now_dt=None):
    if match_kind == "rel_time":
        if now_dt is None:
            return None
        if m.group(3):
            minutes = 30
        else:
            n, unit = _n(m.group(1)), m.group(2).lower()
            minutes = n * 60 if unit.startswith(("hour", "stunde")) else n
        return now_dt + timedelta(minutes=minutes)
    if match_kind == "rel_in":
        n, unit = _n(m.group(1)), m.group(2).lower()
        return today + timedelta(days=n * (7 if unit.startswith(("week", "woche")) else 1))
    if match_kind in ("rel_ago", "rel_vor"):
        n, unit = _n(m.group(1)), m.group(2).lower()
        return today - timedelta(days=n * (7 if unit.startswith(("week", "woche")) else 1))
    if match_kind == "weekday":
        return _upcoming(today, WEEKDAYS[m.group(2).lower()], bool(m.group(1)))
    if match_kind == "md":
        return _month_day(today, MONTHS[m.group(1).lower()], int(m.group(2)), m.group(3))
    if match_kind == "dm":
        return _month_day(today, MONTHS[m.group(2).lower()], int(m.group(1)), m.group(3))
    if match_kind == "fixed":
        word = m.group(1)
        if word == "morgen" and re.search(r"(heute|gestern|morgen)\s*$", m.string[: m.start()], re.I):
            return None  # "heute morgen" = this morning
        return today + timedelta(days=dict(FIXED)[word] if word in dict(FIXED) else 0)
    return None


def find_dates(text, now=None):
    """Return [(start, end, matched_text, date_or_datetime, is_offset)] for every relative date in text."""
    today = _today(now)
    now_dt = datetime.now() if now is None else (now if isinstance(now, datetime) else None)
    taken, out = [], []
    for kind, rx in PATTERNS:
        for m in rx.finditer(text):
            if any(m.start() < e and s < m.end() for s, e in taken):
                continue
            if _followed_by_iso(text, m.end()):
                continue
            d = resolve(kind, m, today, now_dt)
            if d:
                taken.append((m.start(), m.end()))
                out.append((m.start(), m.end(), m.group(0), d, kind in OFFSETS))
    return sorted(out)


# Offsets ("in 2 hours", "3 days ago") are replaced by the absolute value: the model otherwise tends to
# apply the offset a second time to the annotated date. Named days ("Friday", "tomorrow") keep their word.
OFFSETS = {"rel_time", "rel_in", "rel_ago", "rel_vor"}


def _followed_by_iso(text, end):
    return re.match(r"\s*\(?\d{4}-\d{2}-\d{2}", text[end:]) is not None


def ground_dates(text, now=None):
    """Resolve relative dates in text.

    Named days get the ISO date appended: 'on Friday' -> 'on Friday (2026-12-04)'.
    Offsets are replaced: 'in 3 days' -> 'on 2026-12-02', 'in two hours' -> 'at 2026-11-29T16:00'."""
    parts, last = [], 0
    for s, e, _, d, offset in find_dates(text, now):
        iso = d.strftime('%Y-%m-%dT%H:%M') if isinstance(d, datetime) else d.isoformat()
        if offset:
            parts.append(text[last:s])
            german = re.search(r"(?i)tag|woche|stunde|minute|halben", text[s:e]) is not None
            prep = ("um " if german else "at ") if isinstance(d, datetime) else ("am " if german else "on ")
            parts.append(prep + iso)
        else:
            parts.append(text[last:e])
            parts.append(f" ({iso})")
        last = e
    parts.append(text[last:])
    return "".join(parts)


def today_line(now=None):
    """'Today is Tuesday, 2026-12-01, 14:00.' (the time is included when now is a datetime or None)."""
    dt = datetime.now() if now is None else now
    if isinstance(dt, datetime):
        return f"Today is {dt.strftime('%A')}, {dt.date().isoformat()}, {dt.strftime('%H:%M')}."
    return f"Today is {dt.strftime('%A')}, {dt.isoformat()}."


def _today(now):
    if now is None:
        return date.today()
    if isinstance(now, datetime):
        return now.date()
    return now
