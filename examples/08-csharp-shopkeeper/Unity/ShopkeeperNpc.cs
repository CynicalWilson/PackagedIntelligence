// Unity version of the shopkeeper. Copy into Assets/ together with ShopkeeperBrain.cs and the SDK's .cs files
// (Assets/Plugins/PackagedIntelligence/), and put the bundle in Assets/StreamingAssets/pi/.
// Not compiled by the console project; written against the same API it tests.
using System.IO;
using System.Threading;
using Examples.Shopkeeper;
using PackagedIntelligence;
using UnityEngine;
using UnityEngine.UI;

public class AIService : MonoBehaviour
{
    public static PiClient Client;     // one client for the whole game

    async void Awake()
    {
        DontDestroyOnLoad(gameObject);
        try
        {
            Client = await PiClient.ConnectAsync("my-game", Path.Combine(Application.streamingAssetsPath, "pi"));
            Debug.Log("AI ready on " + Client.Backend);
        }
        catch (PiException e)
        {
            Debug.LogWarning("AI unavailable, using scripted dialogue: " + e.Message);   // the game stays playable
        }
    }

    void OnApplicationQuit() => Client?.Dispose();
}

public class ShopkeeperNpc : MonoBehaviour
{
    public Text dialogue;
    public InputField playerInput;
    readonly ShopState shop = new ShopState { PlayerGold = 200, Reputation = 10 };
    ShopkeeperBrain brain;
    CancellationTokenSource cts;

    async void OnTriggerEnter(Collider other)
    {
        if (AIService.Client == null || !other.CompareTag("Player")) return;
        brain = new ShopkeeperBrain(AIService.Client);
        await AIService.Client.WarmAsync();   // the model may be asleep after 5 idle minutes; ~1.5 s to wake
    }

    void OnTriggerExit(Collider other) => cts?.Cancel();   // stop talking when the player walks away

    public async void OnPlayerSubmit()
    {
        if (brain == null) { dialogue.text = "Welcome! Have a look around."; return; }   // scripted fallback
        cts?.Cancel();
        cts = new CancellationTokenSource();
        string line = playerInput.text;
        try
        {
            var intent = await brain.UnderstandAsync(line, shop, cts.Token);
            string facts = "Greet the player.";
            if (intent.Intent == "buy" && intent.Item != null)
            {
                int total = ShopkeeperBrain.Total(shop, intent);
                facts = total <= shop.PlayerGold
                    ? $"{intent.Quantity} {intent.Item} cost {total} gold."
                    : $"The player cannot afford {intent.Quantity} {intent.Item} ({total} gold, they have {shop.PlayerGold}).";
            }
            dialogue.text = "";
            // Continuations run on Unity's main thread, so touching UI here is safe.
            await brain.SayAsync(line, facts, piece => dialogue.text += piece, cts.Token);
        }
        catch (System.OperationCanceledException) { }
        catch (PiException e) { Debug.LogWarning(e.Message); dialogue.text = "Hmm? Come again?"; }
    }
}
