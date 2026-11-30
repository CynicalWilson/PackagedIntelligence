// Plain C# with no Unity or console dependencies: the same file works in a Unity project and in Program.cs.
using System;
using System.Collections.Generic;
using System.Text;
using System.Threading;
using System.Threading.Tasks;
using PackagedIntelligence;

namespace Examples.Shopkeeper
{
    public sealed class ShopState
    {
        public int PlayerGold;
        public int Reputation;          // -100 .. 100
        public string Mood = "neutral";
        public Dictionary<string, int> Prices = new Dictionary<string, int>
        {
            ["health potion"] = 25, ["iron sword"] = 120, ["rope"] = 5, ["lantern"] = 18,
        };
    }

    public sealed class PurchaseIntent
    {
        public string Intent;           // buy, sell, haggle, small_talk, leave
        public string Item;             // one of the shop's items, or null
        public int Quantity;
    }

    /// <summary>
    /// The three calls a shop NPC needs: JsonAsync to understand the player, ChooseAsync to decide,
    /// StreamChatAsync to speak. Game rules (prices, gold) stay in code.
    /// </summary>
    public sealed class ShopkeeperBrain
    {
        public const string Persona =
            "You are Odo, a cheerful but shrewd shopkeeper in a fantasy town. Reply in one or two short sentences. " +
            "Never mention prices, amounts of gold or other numbers: the shop window shows them. " +
            "The game tells you the facts to react to.";

        static readonly string[] HaggleReactions = { "Accept the discount", "Offer half the discount", "Refuse politely" };

        readonly PiClient ai;
        public ShopkeeperBrain(PiClient ai) { this.ai = ai; }

        public async Task<PurchaseIntent> UnderstandAsync(string playerLine, ShopState shop, CancellationToken ct = default)
        {
            // The schema lists the shop's real items, so the model cannot invent one.
            var items = new StringBuilder();
            foreach (var k in shop.Prices.Keys) items.Append(items.Length > 0 ? "," : "").Append('"').Append(k).Append('"');
            string schema = "{\"type\":\"object\",\"properties\":{" +
                "\"intent\":{\"type\":\"string\",\"enum\":[\"buy\",\"sell\",\"haggle\",\"small_talk\",\"leave\"]}," +
                "\"item\":{\"type\":[\"string\",\"null\"],\"enum\":[" + items + ",null]}," +
                "\"quantity\":{\"type\":\"integer\",\"minimum\":1,\"maximum\":20}}," +
                "\"required\":[\"intent\",\"item\",\"quantity\"]}";
            var r = await ai.JsonAsync(playerLine, schema, new ChatOptions
            {
                System = "Classify what the player says to a shopkeeper. quantity is 1 unless the player says a number.",
                Temperature = 0, GroundDates = false, MaxTokens = 80,
            }, ct: ct);
            return new PurchaseIntent
            {
                Intent = (string)r["intent"],
                Item = r["item"] as string,
                Quantity = Convert.ToInt32(r["quantity"]),
            };
        }

        public async Task<(string reaction, Choice choice)> DecideHaggleAsync(ShopState shop, int discountPct, CancellationToken ct = default)
        {
            // Design rules decide the extremes; the model only judges the grey zone. Left alone it offered a
            // known thief half of a 70% discount.
            if (discountPct > 50 || shop.Reputation <= -50) return ("Refuse politely", null);
            string context = $"Shopkeeper mood: {shop.Mood}. Player reputation: {shop.Reputation} (from -100 to 100). " +
                             $"The player asks for {discountPct}% off.";
            var c = await ai.ChooseAsync("What does the shopkeeper do?", HaggleReactions, context, ct: ct);
            if (c.Coverage < 0.5) return ("Refuse politely", c);   // unsure: fall back to a safe rule
            return (c.Option, c);
        }

        /// <summary>Speak a line about facts the game already decided. Streams pieces to onPiece.</summary>
        public async Task<string> SayAsync(string playerLine, string facts, Action<string> onPiece, CancellationToken ct = default)
        {
            var opts = new ChatOptions
            {
                System = Persona + "\nFacts to mention: " + facts,
                MaxTokens = ai.Backend == "cpu" ? 40 : 70, Temperature = 0.8, GroundDates = false,
            };
            var sb = new StringBuilder();
            await foreach (var piece in ai.StreamChatAsync(playerLine, opts, ct: ct))
            {
                sb.Append(piece);
                onPiece?.Invoke(piece);
            }
            return sb.ToString().Trim();
        }

        /// <summary>Price maths in code, never in the model.</summary>
        public static int Total(ShopState shop, PurchaseIntent p, int discountPct = 0)
            => (int)Math.Round(shop.Prices[p.Item] * p.Quantity * (100 - discountPct) / 100.0);
    }
}
