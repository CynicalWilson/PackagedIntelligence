# Quickstart: C# and Unity

The C# SDK has no dependencies. It targets `netstandard2.1` (Unity 2021.2 and newer) and `net8.0`.

## .NET apps

Reference the project or copy the four `.cs` files (`Dates.cs`, `MiniJson.cs`, `PiClient.cs`, `PiHost.cs`) from `sdk/csharp/PackagedIntelligence/` into your solution:

```xml
<ProjectReference Include="path\to\sdk\csharp\PackagedIntelligence\PackagedIntelligence.csproj" />
```

Copy the `pi` bundle into your output folder (for example with a `<Content Include="pi\**" CopyToOutputDirectory="PreserveNewest" />`
item). The SDK looks for `<app folder>\pi` automatically.

If the bundle is not inside the project folder (for example one shared `pi` next to the solution), add
`LinkBase` so the files keep their `pi\` prefix in the output:

```xml
<Content Include="..\pi\**" LinkBase="pi\" CopyToOutputDirectory="PreserveNewest" />
```

```csharp
using PackagedIntelligence;

using var ai = await PiClient.ConnectAsync("my-app");          // bundle found at <app>\pi
Console.WriteLine(ai.Backend);                                  // cuda, vulkan or cpu

string line = await ai.ChatAsync("Can you fix my sword before nightfall?",
    new ChatOptions { System = "You are Brenna, a gruff blacksmith. Reply in one short sentence.", MaxTokens = 60 });

await foreach (var piece in ai.StreamChatAsync("Tell me about the old mine."))
    Console.Write(piece);

var invoice = await ai.JsonAsync("Invoice from Hoffmann GmbH. Amount due: 1.249,50 EUR.",
    @"{""type"":""object"",""properties"":{""vendor"":{""type"":""string""},""total"":{""type"":""number""}},""required"":[""vendor"",""total""]}",
    new ChatOptions { System = "Extract the invoice fields.", Temperature = 0 });
double total = (double)invoice["total"];

var c = await ai.ChooseAsync("The player insulted the guard captain. What does he do?",
    new[] { "Laughs it off", "Arrests the player", "Ignores it" });
// c.Option, c.Probability, c.Probabilities

var a = await ai.AnswerAsync("How long is the warranty?", manualText);
if (!a.Found) ShowNoAnswer();      // a.Text == PiClient.NotInDocument
```

`JsonAsync` returns MiniJson values (`Dictionary<string, object>`, `List<object>`, `string`, `double`, `bool`,
`null`). If you prefer typed objects, call `JsonStringAsync` and deserialize with System.Text.Json or Newtonsoft.

Create **one** `PiClient` per app and keep it; it is thread-safe and reuses its HTTP connection.

## Unity

1. Copy `sdk/csharp/PackagedIntelligence/*.cs` (not the .csproj) into `Assets/Plugins/PackagedIntelligence/`.
2. Put the bundle in `Assets/StreamingAssets/pi/`. Unity copies StreamingAssets next to the player as-is.
3. Connect once, early (for example from a bootstrap scene), and keep the client:

```csharp
using System.IO;
using PackagedIntelligence;
using UnityEngine;

public class AI : MonoBehaviour
{
    public static PiClient Client;

    async void Awake()
    {
        DontDestroyOnLoad(gameObject);
        try
        {
            Client = await PiClient.ConnectAsync("my-game", Path.Combine(Application.streamingAssetsPath, "pi"));
            Debug.Log($"AI ready on {Client.Backend}");
        }
        catch (PiException e)
        {
            Debug.LogWarning("AI unavailable: " + e.Message);   // keep the game playable without it
        }
    }

    void OnApplicationQuit() => Client?.Dispose();
}
```

Using it from gameplay code:

```csharp
async void OnTalk(NPC npc, string playerLine)
{
    await AI.Client.WarmAsync();                       // no-op if awake; ~1.5 s if the model was asleep
    var opts = new ChatOptions { System = npc.Persona, MaxTokens = AI.Client.Backend == "cpu" ? 40 : 80 };
    await foreach (var piece in AI.Client.StreamChatAsync(playerLine, opts))
        npc.Dialogue.Append(piece);                    // continuations run on the main thread in Unity
}
```

Notes for Unity:

- `async`/`await` continuations return to Unity's main thread, so you can touch GameObjects after `await`.
- Use IL2CPP or Mono; both work with `HttpClient` and `Process` on Windows standalone builds. The editor works too.
- Pin a game clock for date grounding with `new ChatOptions { Now = inGameDate }` if your world has its own calendar,
  or set `Client.GroundDates = false`.
- This path is built for Unity but has not yet been run in a Unity project. Please report what you find.

## Next

- [Using Gemma well](prompting-gemma.md)
- [C# reference](reference-csharp.md)
- [Shipping your app](shipping.md)
