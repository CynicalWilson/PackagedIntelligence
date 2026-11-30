// End-to-end check of the C# SDK: dotnet run --project sdk/csharp/Demo -- <bundle dir>
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Threading.Tasks;
using PackagedIntelligence;

var bundle = args.Length > 0 ? args[0] : "dist/pi";
int fails = 0;
void Check(string name, bool ok, string detail) { Console.WriteLine($"{(ok ? "PASS" : "FAIL")} {name}  [{detail}]"); if (!ok) fails++; }

var sw = Stopwatch.StartNew();
using var ai = await PiClient.ConnectAsync("csharp-demo", bundle);
Check("connect", await ai.IsHealthyAsync(), $"{sw.Elapsed.TotalSeconds:F1}s backend={ai.Backend} device={ai.Info.DeviceName} draft={ai.Info.Draft}");

sw.Restart();
var line = await ai.ChatAsync("Can you fix my sword before nightfall?",
    new ChatOptions { System = "You are Brenna, a gruff blacksmith. Reply in one short sentence.", MaxTokens = 60 });
Check("chat", line.Length > 5, $"{sw.ElapsedMilliseconds} ms: {line}");

var pieces = new List<string>();
await foreach (var p in ai.StreamChatAsync("Count from 1 to 5.", new ChatOptions { MaxTokens = 40, Temperature = 0 })) pieces.Add(p);
Check("stream", pieces.Count > 1, $"{pieces.Count} pieces: {string.Concat(pieces).Trim()}");

sw.Restart();
var inv = await ai.JsonAsync("Invoice from Hoffmann GmbH. Amount due: 1.249,50 EUR.",
    "{\"type\":\"object\",\"properties\":{\"vendor\":{\"type\":\"string\"},\"total\":{\"type\":\"number\"},\"currency\":{\"type\":\"string\",\"enum\":[\"EUR\",\"USD\"]}},\"required\":[\"vendor\",\"total\",\"currency\"]}",
    new ChatOptions { System = "Extract the invoice fields.", Temperature = 0, MaxTokens = 200 });
Check("json", inv["currency"] as string == "EUR" && Math.Abs((double)inv["total"] - 1249.5) < 0.01, $"{sw.ElapsedMilliseconds} ms: {MiniJson.Write(inv)}");

sw.Restart();
var c = await ai.ChooseAsync("The player insulted the guard captain in front of his men. What does the captain do?",
    new[] { "Laughs it off", "Arrests the player", "Offers the player a drink", "Ignores it" });
Check("choose", c.Option == "Arrests the player", $"{sw.ElapsedMilliseconds} ms: {c.Option} p={c.Probability:F2} coverage={c.Coverage}");

var doc = "The Model K2 kettle holds 1.7 litres. The warranty covers two years from the date of purchase.";
var a1 = await ai.AnswerAsync("How long is the warranty?", doc);
var a2 = await ai.AnswerAsync("What colour is the kettle?", doc);
Check("answer", a1.Found && a2.Text == PiClient.NotInDocument, $"{a1.Text} | {a2.Text}");

var tools = "[{\"type\":\"function\",\"function\":{\"name\":\"create_reminder\",\"description\":\"Create a reminder\",\"parameters\":{\"type\":\"object\",\"properties\":{\"text\":{\"type\":\"string\"},\"date\":{\"type\":\"string\",\"description\":\"YYYY-MM-DD\"}},\"required\":[\"text\",\"date\"]}}}]";
var now = new DateTime(2026, 11, 29, 10, 0, 0);
var calls = await ai.CallToolsAsync("Remind me to call the dentist on Friday", tools, new ChatOptions { Now = now, Temperature = 0, MaxTokens = 200 });
Check("tools + dates", calls.Count == 1 && calls[0].Arguments["date"] as string == "2026-12-04", calls.Count > 0 ? calls[0].ArgumentsJson : "none");
Check("dates (C# grounding)", Dates.Ground("in two hours, übermorgen, on Friday", now) == "at 2026-11-29T12:00, übermorgen (2026-12-01), on Friday (2026-12-04)",
      Dates.Ground("in two hours, übermorgen, on Friday", now));
var mon = new DateTime(2026, 11, 30, 9, 0, 0);   // a Monday; same cases as tests/test_dates.py
var compound = new (string In, string Out)[] {
    ("on Friday next week", "on Friday 2026-12-11"), ("Friday of next week", "Friday 2026-12-11"),
    ("next week on Friday", "Friday 2026-12-11"), ("a week from Friday", "Friday 2026-12-11"),
    ("two weeks from today", "Monday 2026-12-14"), ("on Friday this week", "on Friday 2026-12-04"),
    ("next week", "next week (week of 2026-12-07)"), ("next Friday", "next Friday (2026-12-04)"),
    ("Freitag nächste Woche", "Freitag 2026-12-11"), ("nächste Woche am Freitag", "Freitag 2026-12-11"),
    ("eine Woche nach Freitag", "Freitag 2026-12-11"), ("nächste Woche", "nächste Woche (Woche ab 2026-12-07)"),
    ("at the end of the month", "at the end of the month") };
foreach (var (i, o) in compound)
    Check("dates: " + i, Dates.Ground(i, mon) == o, Dates.Ground(i, mon));

Console.WriteLine(fails == 0 ? "ALL PASSED" : $"{fails} FAILED");
return fails == 0 ? 0 : 1;
