// Console runner for ShopkeeperBrain: what a Unity scene would do, without Unity. Exit code 0 = all checks passed.
using System;
using System.IO;
using System.Threading.Tasks;
using Examples.Shopkeeper;
using PackagedIntelligence;

static class Program
{
    static async Task<int> Main(string[] args)
    {
        string bundle = args.Length > 0 ? args[0]
            : Environment.GetEnvironmentVariable("PI_BUNDLE")
              ?? Path.GetFullPath(Path.Combine(AppContext.BaseDirectory, "..", "..", "..", "..", "..", "dist", "pi"));
        using var ai = await PiClient.ConnectAsync("pi-examples", bundle);
        Console.WriteLine($"backend: {ai.Backend}");
        await ai.WarmAsync();

        var brain = new ShopkeeperBrain(ai);
        var shop = new ShopState { PlayerGold = 200, Reputation = 40, Mood = "cheerful" };
        int failures = 0;
        void Check(bool ok, string what) { if (!ok) { failures++; Console.WriteLine("FAIL: " + what); } }

        // 1. Understand the player.
        string line = "I'd like three health potions, please.";
        var intent = await brain.UnderstandAsync(line, shop);
        Console.WriteLine($"intent: {intent.Intent} {intent.Quantity} x {intent.Item}");
        Check(intent.Intent == "buy" && intent.Item == "health potion" && intent.Quantity == 3, "intent");

        // 2. Decide on haggling (game state in, decision out).
        var (reaction, choice) = await brain.DecideHaggleAsync(shop, 10);
        Console.WriteLine($"haggle 10%: {reaction} (p={choice?.Probability:F2}, coverage={choice?.Coverage:F2})");
        var thief = new ShopState { Reputation = -90, Mood = "irritable" };
        var (reaction2, choice2) = await brain.DecideHaggleAsync(thief, 70);
        Console.WriteLine($"thief asks 70%: {reaction2} ({(choice2 == null ? "rule" : "model")})");
        Check(choice != null, "a 10% request from a regular should reach the model");
        Check(reaction2 == "Refuse politely", "thief should be refused");

        // 3. Game logic computes the price; the model only says it.
        int discount = reaction.StartsWith("Accept") ? 10 : reaction.StartsWith("Offer half") ? 5 : 0;
        int total = ShopkeeperBrain.Total(shop, intent, discount);
        Console.Write("Odo: ");
        string said = await brain.SayAsync(line, "The player buys three health potions. The sale is confirmed.", Console.Write);
        Console.WriteLine();
        // Given "68 gold" as a fact, the model said "six gold" in one run and "sixty-eight" in another.
        // So prices never go through the model: the UI shows them, and the line must not mention gold amounts.
        Console.WriteLine($"[UI] {intent.Quantity} x {intent.Item} = {total} gold");
        Check(!System.Text.RegularExpressions.Regex.IsMatch(said, @"\b(\d+|[a-z-]+ty|[a-z]+teen|six|seven|eight|nine|ten|eleven|twelve|hundred)\s+gold", System.Text.RegularExpressions.RegexOptions.IgnoreCase),
              "the line should not state a gold amount");

        Console.WriteLine(failures == 0 ? "OK" : $"{failures} check(s) failed");
        return failures == 0 ? 0 : 1;
    }
}
