"""Unit tests for date grounding (no host needed): python -m unittest discover tests"""
import sys, unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "sdk" / "python"))
from packaged_intelligence.dates import ground_dates  # noqa: E402

NOW = date(2026, 11, 29)  # a Sunday


class Dates(unittest.TestCase):
    def check(self, text, expected):
        self.assertEqual(ground_dates(text, NOW), expected)

    def test_weekday(self):
        self.check("on Friday", "on Friday (2026-12-04)")
        self.check("next Monday", "next Monday (2026-11-30)")
        self.check("Sunday", "Sunday (2026-12-06)")  # never today

    def test_relative(self):
        self.check("tomorrow", "tomorrow (2026-11-30)")
        self.check("the day after tomorrow", "the day after tomorrow (2026-12-01)")
        self.check("in 3 days", "on 2026-12-02")
        self.check("in two weeks", "on 2026-12-13")
        self.check("2 days ago", "on 2026-11-27")

    def test_time_offsets(self):
        from datetime import datetime
        self.assertEqual(ground_dates("nudge me in two hours", datetime(2026, 9, 7, 18, 40)), "nudge me at 2026-09-07T20:40")
        self.assertEqual(ground_dates("in half an hour", datetime(2026, 9, 7, 18, 40)), "at 2026-09-07T19:10")
        self.assertEqual(ground_dates("in 2 hours", NOW), "in 2 hours")  # no time of day known

    def test_german(self):
        self.check("übermorgen", "übermorgen (2026-12-01)")
        self.check("am Freitag", "am Freitag (2026-12-04)")
        self.check("in drei Tagen", "am 2026-12-02")
        self.check("vor 2 Tagen", "am 2026-11-27")
        self.check("heute Morgen", "heute (2026-11-29) Morgen")  # Morgen = morning

    def test_compound_weeks(self):
        mon = date(2026, 11, 30)  # a Monday
        g = lambda t: ground_dates(t, mon)
        self.assertEqual(g("on Friday next week"), "on Friday 2026-12-11")
        self.assertEqual(g("Friday of next week"), "Friday 2026-12-11")
        self.assertEqual(g("next week on Friday"), "Friday 2026-12-11")
        self.assertEqual(g("a week from Friday"), "Friday 2026-12-11")
        self.assertEqual(g("two weeks from today"), "Monday 2026-12-14")
        self.assertEqual(g("on Friday this week"), "on Friday 2026-12-04")
        self.assertEqual(g("next week"), "next week (week of 2026-12-07)")
        self.assertEqual(g("next Friday"), "next Friday (2026-12-04)")  # the coming Friday, documented
        self.assertEqual(g("Freitag nächste Woche"), "Freitag 2026-12-11")
        self.assertEqual(g("nächste Woche am Freitag"), "Freitag 2026-12-11")
        self.assertEqual(g("eine Woche nach Freitag"), "Freitag 2026-12-11")
        self.assertEqual(g("nächste Woche"), "nächste Woche (Woche ab 2026-12-07)")
        self.assertEqual(g("at the end of the month"), "at the end of the month")  # not grounded
        self.assertEqual(ground_dates("tomorrow", date(1847, 3, 14)), "tomorrow (1847-03-15)")  # game calendars

    def test_month_day(self):
        self.check("Dec 5", "Dec 5 (2026-12-05)")
        self.check("12 January", "12 January (2027-01-12)")
        self.check("5. Dezember", "5. Dezember (2026-12-05)")

    def test_idempotent(self):
        self.check("on Friday (2026-12-04)", "on Friday (2026-12-04)")

    def test_no_dates(self):
        self.check("Fix my sword", "Fix my sword")


if __name__ == "__main__":
    unittest.main()
