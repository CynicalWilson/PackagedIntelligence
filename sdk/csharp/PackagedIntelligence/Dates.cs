using System;
using System.Collections.Generic;
using System.Globalization;
using System.Linq;
using System.Text;
using System.Text.RegularExpressions;

namespace PackagedIntelligence
{
    /// <summary>
    /// Date grounding: resolves relative dates ("Friday", "in 3 days", "übermorgen") in code before the
    /// text reaches the model, which often gets them wrong. Same rules as the Python SDK.
    /// Named days get the ISO date appended ("on Friday (2026-12-04)"); offsets are replaced
    /// ("in two hours" -> "at 2026-11-29T16:00") so the model cannot apply them twice; compound phrases are
    /// replaced ("Friday next week" -> "Friday 2026-12-11"); weeks are annotated ("next week (week of 2026-12-07)").
    /// </summary>
    public static class Dates
    {
        static readonly Dictionary<string, DayOfWeek> Weekdays = new Dictionary<string, DayOfWeek>(StringComparer.OrdinalIgnoreCase)
        {
            ["monday"] = DayOfWeek.Monday, ["tuesday"] = DayOfWeek.Tuesday, ["wednesday"] = DayOfWeek.Wednesday,
            ["thursday"] = DayOfWeek.Thursday, ["friday"] = DayOfWeek.Friday, ["saturday"] = DayOfWeek.Saturday,
            ["sunday"] = DayOfWeek.Sunday, ["montag"] = DayOfWeek.Monday, ["dienstag"] = DayOfWeek.Tuesday,
            ["mittwoch"] = DayOfWeek.Wednesday, ["donnerstag"] = DayOfWeek.Thursday, ["freitag"] = DayOfWeek.Friday,
            ["samstag"] = DayOfWeek.Saturday, ["sonnabend"] = DayOfWeek.Saturday, ["sonntag"] = DayOfWeek.Sunday,
        };

        static readonly Dictionary<string, int> Months = new Dictionary<string, int>(StringComparer.OrdinalIgnoreCase)
        {
            ["january"] = 1, ["jan"] = 1, ["february"] = 2, ["feb"] = 2, ["march"] = 3, ["mar"] = 3, ["april"] = 4,
            ["apr"] = 4, ["may"] = 5, ["june"] = 6, ["jun"] = 6, ["july"] = 7, ["jul"] = 7, ["august"] = 8, ["aug"] = 8,
            ["september"] = 9, ["sep"] = 9, ["sept"] = 9, ["october"] = 10, ["oct"] = 10, ["november"] = 11, ["nov"] = 11,
            ["december"] = 12, ["dec"] = 12, ["januar"] = 1, ["jänner"] = 1, ["februar"] = 2, ["märz"] = 3, ["maerz"] = 3,
            ["mai"] = 5, ["juni"] = 6, ["juli"] = 7, ["oktober"] = 10, ["okt"] = 10, ["dezember"] = 12, ["dez"] = 12,
        };

        static readonly Dictionary<string, int> Numbers = new Dictionary<string, int>(StringComparer.OrdinalIgnoreCase)
        {
            ["one"] = 1, ["a"] = 1, ["an"] = 1, ["two"] = 2, ["three"] = 3, ["four"] = 4, ["five"] = 5, ["six"] = 6,
            ["seven"] = 7, ["eight"] = 8, ["nine"] = 9, ["ten"] = 10, ["eins"] = 1, ["eine"] = 1, ["einem"] = 1, ["einer"] = 1,
            ["einen"] = 1, ["zwei"] = 2, ["drei"] = 3, ["vier"] = 4, ["fünf"] = 5, ["sechs"] = 6, ["sieben"] = 7,
            ["acht"] = 8, ["neun"] = 9, ["zehn"] = 10,
        };

        static readonly (string Word, int Days)[] Fixed =
        {
            ("the day after tomorrow", 2), ("day after tomorrow", 2), ("the day before yesterday", -2),
            ("day before yesterday", -2), ("übermorgen", 2), ("uebermorgen", 2), ("vorgestern", -2),
            ("tomorrow", 1), ("yesterday", -1), ("today", 0), ("tonight", 0), ("heute", 0), ("gestern", -1), ("morgen", 1),
        };

        static readonly string Wd = string.Join("|", Weekdays.Keys);
        static readonly string Mo = string.Join("|", Months.Keys.OrderByDescending(k => k.Length));
        static readonly string Num = @"\d+|" + string.Join("|", Numbers.Keys);

        const string WkNext = "next|this|coming|nächste|nächsten|kommende|kommenden|diese|dieser";
        const string NowWords = "today|tomorrow|now|heute|morgen";
        static readonly HashSet<string> NextWords = new HashSet<string>(StringComparer.OrdinalIgnoreCase)
            { "next", "coming", "nächste", "nächsten", "kommende", "kommenden" };
        static readonly string[] DayNamesEn = { "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday" };
        static readonly string[] DayNamesDe = { "Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag" };
        static readonly Regex German = new Regex(@"tag|woche|stunde|minute|halben|heute|morgen|nach\b|ab\b|montag|dienstag|mittwoch|donnerstag|freitag|samstag|sonnabend|sonntag", RegexOptions.IgnoreCase);

        static readonly (string Kind, Regex Rx)[] Patterns =
        {
            // Friday next week / Freitag nächste Woche; next week (on) Friday / nächste Woche (am) Freitag; a week from Friday
            ("wd_week", new Regex($@"\b({Wd})\s+(?:of\s+)?({WkNext})\s+(?:week|woche)\b", RegexOptions.IgnoreCase)),
            ("week_wd", new Regex($@"\b({WkNext})\s+(?:week(?:'s)?|woche)\s+(?:on\s+|am\s+)?({Wd})\b", RegexOptions.IgnoreCase)),
            ("wk_from", new Regex($@"\b({Num})\s+(?:weeks?\s+(?:from|after)|wochen?\s+(?:nach|ab))\s+({Wd}|{NowWords})\b", RegexOptions.IgnoreCase)),
            ("rel_time", new Regex($@"\bin\s+(?:({Num})\s+(hours?|minutes?|mins?|stunden?|minuten?)|(half an hour|einer halben stunde))\b", RegexOptions.IgnoreCase)),
            ("rel_in", new Regex($@"\bin\s+({Num})\s+(days?|weeks?|tagen?|wochen?)\b", RegexOptions.IgnoreCase)),
            ("rel_ago", new Regex($@"\b({Num})\s+(days?|weeks?)\s+ago\b", RegexOptions.IgnoreCase)),
            ("rel_vor", new Regex($@"\bvor\s+({Num})\s+(tagen?|wochen?)\b", RegexOptions.IgnoreCase)),
            ("week", new Regex($@"\b({WkNext})\s+(?:week|woche)\b", RegexOptions.IgnoreCase)),
            ("weekday", new Regex($@"\b(?:(next|this|coming|nächsten|nächster|nächste|kommenden|kommender|diesen|dieser|am)\s+)?({Wd})\b", RegexOptions.IgnoreCase)),
            ("md", new Regex($@"\b({Mo})\.?\s+(\d{{1,2}})(?:st|nd|rd|th)?(?:,?\s+(\d{{4}}))?\b", RegexOptions.IgnoreCase)),
            ("dm", new Regex($@"\b(\d{{1,2}})(?:\.|st|nd|rd|th)?\s+(?:of\s+)?({Mo})\.?(?:\s+(\d{{4}}))?\b", RegexOptions.IgnoreCase)),
            ("fixed", new Regex(@"\b(" + string.Join("|", Fixed.Select(f => f.Word)) + @")\b")),
        };

        static readonly HashSet<string> Offsets = new HashSet<string> { "rel_time", "rel_in", "rel_ago", "rel_vor" };
        // Replaced by "Friday 2026-12-11": annotating only the weekday let the model ignore "next week".
        static readonly HashSet<string> Compound = new HashSet<string> { "wd_week", "week_wd", "wk_from" };

        /// <summary>One resolved date in a text.</summary>
        public sealed class Found
        {
            public int Start, End;
            public string Text, Kind;
            public DateTime Value;
            public bool HasTime, IsOffset;
        }

        /// <summary>"Today is Tuesday, 2026-12-01, 14:00."</summary>
        public static string TodayLine(DateTime now) =>
            $"Today is {now.ToString("dddd", CultureInfo.InvariantCulture)}, {now:yyyy-MM-dd}, {now:HH:mm}.";

        public static List<Found> Find(string text, DateTime now)
        {
            var today = now.Date;
            var taken = new List<(int, int)>();
            var outList = new List<Found>();
            foreach (var (kind, rx) in Patterns)
            {
                foreach (Match m in rx.Matches(text))
                {
                    if (taken.Any(t => m.Index < t.Item2 && t.Item1 < m.Index + m.Length)) continue;
                    if (Regex.IsMatch(text.Substring(m.Index + m.Length), @"^\s*\(?\d{4}-\d{2}-\d{2}")) continue;
                    var r = Resolve(kind, m, text, today, now);
                    if (r == null) continue;
                    taken.Add((m.Index, m.Index + m.Length));
                    outList.Add(new Found { Start = m.Index, End = m.Index + m.Length, Text = m.Value, Value = r.Value,
                        HasTime = kind == "rel_time", IsOffset = Offsets.Contains(kind) || Compound.Contains(kind), Kind = kind });
                }
            }
            return outList.OrderBy(f => f.Start).ToList();
        }

        public static string Ground(string text, DateTime now)
        {
            var sb = new StringBuilder();
            int last = 0;
            foreach (var f in Find(text, now))
            {
                string iso = f.HasTime ? f.Value.ToString("yyyy-MM-dd'T'HH:mm", CultureInfo.InvariantCulture)
                                       : f.Value.ToString("yyyy-MM-dd", CultureInfo.InvariantCulture);
                bool german = German.IsMatch(f.Text);
                if (Compound.Contains(f.Kind))
                {
                    int dow = ((int)f.Value.DayOfWeek + 6) % 7;
                    sb.Append(text, last, f.Start - last).Append((german ? DayNamesDe : DayNamesEn)[dow]).Append(' ').Append(iso);
                }
                else if (f.Kind == "week")
                {
                    sb.Append(text, last, f.End - last).Append(german ? " (Woche ab " : " (week of ").Append(iso).Append(')');
                }
                else if (f.IsOffset)
                {
                    string prep = f.HasTime ? (german ? "um " : "at ") : (german ? "am " : "on ");
                    sb.Append(text, last, f.Start - last).Append(prep).Append(iso);
                }
                else
                {
                    sb.Append(text, last, f.End - last).Append(" (").Append(iso).Append(')');
                }
                last = f.End;
            }
            sb.Append(text, last, text.Length - last);
            return sb.ToString();
        }

        static int N(string tok) => int.TryParse(tok, out var n) ? n : (Numbers.TryGetValue(tok, out var w) ? w : 1);

        static DateTime? MonthDay(DateTime today, int month, int day, string year)
        {
            try
            {
                if (!string.IsNullOrEmpty(year)) return new DateTime(int.Parse(year), month, day);
                var d = new DateTime(today.Year, month, day);
                return d >= today.AddDays(-30) ? d : new DateTime(today.Year + 1, month, day);
            }
            catch (ArgumentOutOfRangeException) { return null; }
        }

        static DateTime WeekMonday(DateTime today, string modifier)
        {
            var monday = today.AddDays(-(((int)today.DayOfWeek + 6) % 7));
            return NextWords.Contains(modifier) ? monday.AddDays(7) : monday;
        }

        static DateTime Upcoming(DateTime today, DayOfWeek wd)
        {
            int ahead = ((int)wd - (int)today.DayOfWeek + 7) % 7;
            return today.AddDays(ahead == 0 ? 7 : ahead);
        }

        static int MondayIndex(DayOfWeek d) => ((int)d + 6) % 7;

        static DateTime? Resolve(string kind, Match m, string text, DateTime today, DateTime now)
        {
            switch (kind)
            {
                case "wd_week":
                    return WeekMonday(today, m.Groups[2].Value).AddDays(MondayIndex(Weekdays[m.Groups[1].Value]));
                case "week_wd":
                    return WeekMonday(today, m.Groups[1].Value).AddDays(MondayIndex(Weekdays[m.Groups[2].Value]));
                case "week":
                    return WeekMonday(today, m.Groups[1].Value);
                case "wk_from":
                {
                    string b = m.Groups[2].Value.ToLowerInvariant();
                    DateTime start = Weekdays.TryGetValue(b, out var wd) ? Upcoming(today, wd)
                                   : today.AddDays(b == "tomorrow" || b == "morgen" ? 1 : 0);
                    return start.AddDays(7 * N(m.Groups[1].Value));
                }
                case "rel_time":
                    int minutes = m.Groups[3].Success ? 30
                        : N(m.Groups[1].Value) * (m.Groups[2].Value.StartsWith("h", StringComparison.OrdinalIgnoreCase)
                                                  || m.Groups[2].Value.StartsWith("stunde", StringComparison.OrdinalIgnoreCase) ? 60 : 1);
                    return now.AddMinutes(minutes);
                case "rel_in":
                case "rel_ago":
                case "rel_vor":
                    int n = N(m.Groups[1].Value);
                    string unit = m.Groups[2].Value.ToLowerInvariant();
                    int days = n * (unit.StartsWith("week") || unit.StartsWith("woche") ? 7 : 1);
                    return kind == "rel_in" ? today.AddDays(days) : today.AddDays(-days);
                case "weekday":
                    return Upcoming(today, Weekdays[m.Groups[2].Value]);
                case "md":
                    return MonthDay(today, Months[m.Groups[1].Value], int.Parse(m.Groups[2].Value), m.Groups[3].Value);
                case "dm":
                    return MonthDay(today, Months[m.Groups[2].Value], int.Parse(m.Groups[1].Value), m.Groups[3].Value);
                case "fixed":
                    string word = m.Groups[1].Value;
                    if (word == "morgen" && Regex.IsMatch(text.Substring(0, m.Index), @"(heute|gestern|morgen)\s*$", RegexOptions.IgnoreCase))
                        return null;
                    return today.AddDays(Fixed.First(f => f.Word == word).Days);
            }
            return null;
        }
    }
}
