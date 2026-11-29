using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Net.Http;
using System.Runtime.CompilerServices;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading;
using System.Threading.Tasks;

namespace PackagedIntelligence
{
    public sealed class ChatMessage
    {
        public string Role, Content;
        public ChatMessage(string role, string content) { Role = role; Content = content; }
        public static ChatMessage System(string c) => new ChatMessage("system", c);
        public static ChatMessage User(string c) => new ChatMessage("user", c);
        public static ChatMessage Assistant(string c) => new ChatMessage("assistant", c);
    }

    public sealed class ChatOptions
    {
        /// <summary>System prompt (persona, rules). Added before the messages.</summary>
        public string System;
        public int MaxTokens = 256;
        public double Temperature = 0.7;
        public IList<string> Stop;
        /// <summary>Pin "now" for date grounding (tests, game clocks). Default: DateTime.Now.</summary>
        public DateTime? Now;
        /// <summary>Override the client's GroundDates setting for this call.</summary>
        public bool? GroundDates;
        /// <summary>Extra llama-server parameters (top_p, seed, ...), sent as-is.</summary>
        public Dictionary<string, object> Extra;
    }

    /// <summary>Result of ChooseAsync: the best option and a probability for every option.</summary>
    public sealed class Choice
    {
        public int Index;
        public string Option;
        public double Probability;
        public double[] Probabilities;
        /// <summary>Share of the model's next-token probability on option letters; low means unsure or confused.</summary>
        public double Coverage;
    }

    public sealed class ToolCall
    {
        public string Name, Id;
        /// <summary>Parsed arguments (MiniJson types).</summary>
        public Dictionary<string, object> Arguments;
        public string ArgumentsJson;
    }

    public sealed class AnswerResult
    {
        public string Text, Evidence;
        public bool Found;
    }

    /// <summary>
    /// Client for the shared PackagedIntelligence host. Thread-safe; create one per app and keep it.
    /// <code>
    /// var ai = await PiClient.ConnectAsync("my-game", bundleDir: "pi");
    /// string line = await ai.ChatAsync("Can you fix my sword?", new ChatOptions { System = "You are Brenna, a blacksmith." });
    /// </code>
    /// </summary>
    public sealed class PiClient : IDisposable
    {
        public const string NotInDocument = "NOT_IN_DOCUMENT";
        const string Letters = "ABCDEFGHIJKLMNOPQRSTUVWXYZ";

        readonly HttpClient http;
        readonly string appId, bundleDir;
        readonly SemaphoreSlim reconnectLock = new SemaphoreSlim(1, 1);

        public HostInfo Info { get; private set; }
        /// <summary>"cuda", "vulkan" or "cpu". On "cpu" generation is ~10x slower: ask for shorter replies.</summary>
        public string Backend => Info?.Backend;
        /// <summary>Resolve relative dates in user text before the model sees them (default on).</summary>
        public bool GroundDates { get; set; } = true;

        PiClient(HttpClient http, HostInfo info, string appId, string bundleDir)
        {
            this.http = http; Info = info; this.appId = appId; this.bundleDir = bundleDir;
        }

        /// <summary>Find, install (from bundleDir) and start the shared host, then return a client.</summary>
        public static async Task<PiClient> ConnectAsync(string appId = null, string bundleDir = null, bool fetch = false,
                                                        TimeSpan? timeout = null, CancellationToken ct = default)
        {
            var http = new HttpClient(new HttpClientHandler { UseProxy = false }) { Timeout = TimeSpan.FromMinutes(10) };
            var info = await PiHost.EnsureAsync(http, appId, bundleDir, fetch, timeout ?? TimeSpan.FromSeconds(180), ct).ConfigureAwait(false);
            return new PiClient(http, info, appId, bundleDir);
        }

        public Task<bool> IsHealthyAsync(CancellationToken ct = default) => PiHost.IsHealthyAsync(http, Info, ct);

        /// <summary>Wake the model if the host put it to sleep after being idle (sleep frees most of its VRAM;
        /// waking takes ~1.5 s). Call it when a scene that will use the model loads.</summary>
        public async Task WarmAsync(CancellationToken ct = default)
        {
            using var _ = await SendAsync("/completion", new Dictionary<string, object>
            { ["prompt"] = "Hi", ["n_predict"] = 1, ["cache_prompt"] = false }, false, ct).ConfigureAwait(false);
        }

        public void Dispose() => http.Dispose();

        // ------------------------------------------------------------------ transport
        async Task<HttpResponseMessage> SendAsync(string path, object body, bool stream, CancellationToken ct, bool retry = true)
        {
            var info = Info;
            var req = new HttpRequestMessage(body == null ? HttpMethod.Get : HttpMethod.Post, info.BaseUrl + path);
            req.Headers.TryAddWithoutValidation("Authorization", "Bearer " + info.Token);
            if (body != null) req.Content = new StringContent(MiniJson.Write(body), Encoding.UTF8, "application/json");
            HttpResponseMessage resp;
            try
            {
                resp = await http.SendAsync(req, stream ? HttpCompletionOption.ResponseHeadersRead : HttpCompletionOption.ResponseContentRead, ct).ConfigureAwait(false);
            }
            catch (HttpRequestException) when (retry)
            {
                await ReconnectAsync(info, ct).ConfigureAwait(false); // the host may have restarted on a new port
                return await SendAsync(path, body, stream, ct, retry: false).ConfigureAwait(false);
            }
            if (!resp.IsSuccessStatusCode)
            {
                var text = await resp.Content.ReadAsStringAsync().ConfigureAwait(false);
                resp.Dispose();
                string msg = text;
                try { msg = (string)((Dictionary<string, object>)((Dictionary<string, object>)MiniJson.Parse(text))["error"])["message"]; } catch { }
                throw new PiException($"HTTP {(int)resp.StatusCode}: {msg}", (int)resp.StatusCode);
            }
            return resp;
        }

        async Task ReconnectAsync(HostInfo stale, CancellationToken ct)
        {
            await reconnectLock.WaitAsync(ct).ConfigureAwait(false);
            try
            {
                if (Info != stale) return; // another caller already reconnected
                Info = await PiHost.EnsureAsync(http, appId, bundleDir, false, TimeSpan.FromSeconds(180), ct).ConfigureAwait(false);
            }
            finally { reconnectLock.Release(); }
        }

        async Task<Dictionary<string, object>> PostAsync(string path, object body, CancellationToken ct)
        {
            using var resp = await SendAsync(path, body, false, ct).ConfigureAwait(false);
            return (Dictionary<string, object>)MiniJson.Parse(await resp.Content.ReadAsStringAsync().ConfigureAwait(false));
        }

        // ------------------------------------------------------------------ helpers
        List<object> BuildMessages(string prompt, IList<ChatMessage> messages, ChatOptions o)
        {
            var msgs = new List<ChatMessage>((messages ?? Array.Empty<ChatMessage>()).Select(m => new ChatMessage(m.Role, m.Content)));
            if (prompt != null) msgs.Add(ChatMessage.User(prompt));
            if (msgs.Count == 0) throw new PiException("give a prompt or messages");
            var sys = new List<string>();
            if (!string.IsNullOrEmpty(o.System)) sys.Add(o.System);
            if (o.GroundDates ?? GroundDates)
            {
                var now = o.Now ?? DateTime.Now;
                sys.Add(Dates.TodayLine(now));
                foreach (var m in msgs.Where(m => m.Role == "user" && m.Content != null)) m.Content = Dates.Ground(m.Content, now);
            }
            if (sys.Count > 0)
            {
                if (msgs[0].Role == "system") msgs[0].Content = string.Join("\n\n", new[] { msgs[0].Content }.Concat(sys));
                else msgs.Insert(0, ChatMessage.System(string.Join("\n\n", sys)));
            }
            return msgs.Select(m => (object)new Dictionary<string, object> { ["role"] = m.Role, ["content"] = m.Content }).ToList();
        }

        Dictionary<string, object> Body(List<object> msgs, ChatOptions o)
        {
            var b = new Dictionary<string, object>
            {
                ["messages"] = msgs, ["max_tokens"] = o.MaxTokens, ["temperature"] = o.Temperature,
                ["chat_template_kwargs"] = new Dictionary<string, object> { ["enable_thinking"] = false },
            };
            if (o.Stop != null && o.Stop.Count > 0) b["stop"] = o.Stop;
            if (o.Extra != null) foreach (var kv in o.Extra) b[kv.Key] = kv.Value;
            return b;
        }

        static object Schema(object schema) => schema is string s ? new RawJson(s) : schema;

        static Dictionary<string, object> FirstMessage(Dictionary<string, object> r, out string finish)
        {
            var choice = (Dictionary<string, object>)((List<object>)r["choices"])[0];
            finish = choice.TryGetValue("finish_reason", out var f) ? f as string : null;
            return (Dictionary<string, object>)choice["message"];
        }

        // ------------------------------------------------------------------ public API
        public Task<string> ChatAsync(string prompt, ChatOptions options = null, CancellationToken ct = default)
            => ChatAsync(prompt, null, options, ct);

        public Task<string> ChatAsync(IList<ChatMessage> messages, ChatOptions options = null, CancellationToken ct = default)
            => ChatAsync(null, messages, options, ct);

        async Task<string> ChatAsync(string prompt, IList<ChatMessage> messages, ChatOptions o, CancellationToken ct)
        {
            o ??= new ChatOptions();
            var r = await PostAsync("/v1/chat/completions", Body(BuildMessages(prompt, messages, o), o), ct).ConfigureAwait(false);
            return FirstMessage(r, out _).TryGetValue("content", out var c) ? c as string ?? "" : "";
        }

        /// <summary>Streams the reply piece by piece (for typewriter-style NPC dialogue).</summary>
        public async IAsyncEnumerable<string> StreamChatAsync(string prompt, ChatOptions options = null, IList<ChatMessage> messages = null,
                                                              [EnumeratorCancellation] CancellationToken ct = default)
        {
            var o = options ?? new ChatOptions();
            var body = Body(BuildMessages(prompt, messages, o), o);
            body["stream"] = true;
            using var resp = await SendAsync("/v1/chat/completions", body, true, ct).ConfigureAwait(false);
            using var stream = await resp.Content.ReadAsStreamAsync().ConfigureAwait(false);
            using var reader = new StreamReader(stream, Encoding.UTF8);
            string line;
            while ((line = await reader.ReadLineAsync().ConfigureAwait(false)) != null)
            {
                ct.ThrowIfCancellationRequested();
                if (!line.StartsWith("data: ") || line == "data: [DONE]") continue;
                var d = (Dictionary<string, object>)MiniJson.Parse(line.Substring(6));
                if (!d.TryGetValue("choices", out var chs)) continue;
                foreach (Dictionary<string, object> ch in (List<object>)chs)
                    if (ch.TryGetValue("delta", out var delta) && delta is Dictionary<string, object> dd
                        && dd.TryGetValue("content", out var piece) && piece is string p && p.Length > 0)
                        yield return p;
            }
        }

        /// <summary>Structured output as raw JSON text (deserialize with System.Text.Json, Newtonsoft or MiniJson).
        /// schema: a JSON Schema as a string, RawJson or MiniJson dictionary. The reply is grammar-constrained to it.</summary>
        public async Task<string> JsonStringAsync(string prompt, object schema, ChatOptions options = null,
                                                  IList<ChatMessage> messages = null, CancellationToken ct = default)
        {
            var o = options ?? new ChatOptions { Temperature = 0, MaxTokens = 1024 };
            var body = Body(BuildMessages(prompt, messages, o), o);
            body["response_format"] = schema == null
                ? new Dictionary<string, object> { ["type"] = "json_object" }
                : new Dictionary<string, object>
                {
                    ["type"] = "json_schema",
                    ["json_schema"] = new Dictionary<string, object> { ["name"] = "output", ["schema"] = Schema(schema), ["strict"] = true },
                };
            var r = await PostAsync("/v1/chat/completions", body, ct).ConfigureAwait(false);
            var msg = FirstMessage(r, out var finish);
            var text = msg.TryGetValue("content", out var c) ? c as string ?? "" : "";
            if (finish == "length") throw new PiException($"JSON reply was cut off at MaxTokens={o.MaxTokens}; raise MaxTokens");
            return text;
        }

        /// <summary>Structured output parsed with MiniJson (Dictionary/List/string/double/bool/null).</summary>
        public async Task<Dictionary<string, object>> JsonAsync(string prompt, object schema, ChatOptions options = null,
                                                                IList<ChatMessage> messages = null, CancellationToken ct = default)
        {
            var text = await JsonStringAsync(prompt, schema, options, messages, ct).ConfigureAwait(false);
            try { return (Dictionary<string, object>)MiniJson.Parse(text); }
            catch (Exception e) { throw new PiException("model returned invalid JSON: " + e.Message); }
        }

        /// <summary>Pick one of 2-26 options in one forward pass (no generation), with a probability per option.
        /// ~20-40 ms on a GPU, ~150-200 ms on CPU. Use it for NPC decisions, routing and classification.</summary>
        public async Task<Choice> ChooseAsync(string question, IList<string> options, string context = null, string system = null,
                                              CancellationToken ct = default)
        {
            if (options == null || options.Count < 2 || options.Count > 26) throw new PiException("ChooseAsync needs 2 to 26 options");
            var sb = new StringBuilder();
            if (!string.IsNullOrEmpty(context)) sb.Append(context).Append("\n\n");
            sb.Append("Question: ").Append(question).Append("\nOptions:\n");
            for (int i = 0; i < options.Count; i++) sb.Append(Letters[i]).Append(") ").Append(options[i]).Append('\n');
            sb.Append("\nAnswer with the letter of the best option only.");
            var o = new ChatOptions { System = system };
            var tmpl = await PostAsync("/apply-template", new Dictionary<string, object>
            {
                ["messages"] = BuildMessages(sb.ToString(), null, o),
                ["chat_template_kwargs"] = new Dictionary<string, object> { ["enable_thinking"] = false },
            }, ct).ConfigureAwait(false);
            var r = await PostAsync("/completion", new Dictionary<string, object>
            {
                ["prompt"] = (string)tmpl["prompt"] + "Answer:", ["n_predict"] = 1, ["n_probs"] = 40,
                ["temperature"] = 0, ["cache_prompt"] = true,
            }, ct).ConfigureAwait(false);
            var cp = (Dictionary<string, object>)((List<object>)r["completion_probabilities"])[0];
            var top = (cp.TryGetValue("top_logprobs", out var t1) ? t1 : cp.TryGetValue("probs", out var t2) ? t2 : null) as List<object>
                      ?? new List<object>();
            var probs = new double[options.Count];
            foreach (Dictionary<string, object> t in top)
            {
                var tok = ((t.TryGetValue("token", out var a) ? a : t.TryGetValue("tok_str", out var b) ? b : "") as string ?? "")
                          .Trim().TrimEnd(')').ToUpperInvariant();
                double val = t.TryGetValue("logprob", out var lp) ? Math.Exp((double)lp) : t.TryGetValue("prob", out var pr) ? (double)pr : 0;
                if (tok.Length == 1 && Letters.IndexOf(tok[0]) is int idx && idx >= 0 && idx < options.Count) probs[idx] += val;
            }
            double mass = probs.Sum();
            if (mass > 0) for (int i = 0; i < probs.Length; i++) probs[i] /= mass;
            int best = Array.IndexOf(probs, probs.Max());
            return new Choice { Index = best, Option = options[best], Probability = probs[best], Probabilities = probs, Coverage = Math.Round(mass, 4) };
        }

        /// <summary>Answer only from the document; returns notFound (exactly) when the answer is not there.
        /// strict also returns notFound when the quoted evidence is not really in the document.</summary>
        public async Task<AnswerResult> AnswerAsync(string question, string document, string notFound = NotInDocument,
                                                    bool strict = true, CancellationToken ct = default)
        {
            const string schema = "{\"type\":\"object\",\"properties\":{\"evidence\":{\"type\":\"string\"},\"found\":{\"type\":\"boolean\"},\"answer\":{\"type\":\"string\"}},\"required\":[\"evidence\",\"found\",\"answer\"]}";
            var o = new ChatOptions
            {
                Temperature = 0, MaxTokens = 400,
                System = "Answer the question using only the document. First copy the exact sentence from the document that contains the " +
                         "answer into 'evidence'. If the document does not contain the answer, set found to false and leave evidence and answer empty.",
            };
            var r = await JsonAsync($"Document:\n\"\"\"\n{document}\n\"\"\"\n\nQuestion: {question}", schema, o, null, ct).ConfigureAwait(false);
            var answer = (r.TryGetValue("answer", out var a) ? a as string : "")?.Trim() ?? "";
            var evidence = r.TryGetValue("evidence", out var e) ? e as string ?? "" : "";
            bool found = r.TryGetValue("found", out var f) && f is bool fb && fb && answer.Length > 0;
            if (found && strict && !Contains(document, evidence)) found = false;
            return new AnswerResult { Found = found, Text = found ? answer : notFound, Evidence = evidence };
        }

        /// <summary>Let the model pick a function and its arguments. tools: OpenAI tool definitions as a JSON
        /// string, RawJson or MiniJson list. Relative dates are resolved before the model sees them.</summary>
        public async Task<List<ToolCall>> CallToolsAsync(string prompt, object tools, ChatOptions options = null, bool required = true,
                                                         IList<ChatMessage> messages = null, CancellationToken ct = default)
        {
            var o = options ?? new ChatOptions { Temperature = 0, MaxTokens = 512 };
            var body = Body(BuildMessages(prompt, messages, o), o);
            body["tools"] = Schema(tools);
            body["tool_choice"] = required ? "required" : "auto";
            var r = await PostAsync("/v1/chat/completions", body, ct).ConfigureAwait(false);
            var msg = FirstMessage(r, out _);
            var outList = new List<ToolCall>();
            if (!msg.TryGetValue("tool_calls", out var tcs) || !(tcs is List<object> list)) return outList;
            foreach (Dictionary<string, object> c in list)
            {
                var fn = (Dictionary<string, object>)c["function"];
                var argsJson = fn.TryGetValue("arguments", out var aj) ? aj as string ?? "{}" : "{}";
                Dictionary<string, object> args;
                try { args = (Dictionary<string, object>)MiniJson.Parse(argsJson); }
                catch { args = new Dictionary<string, object> { ["_raw"] = argsJson }; }
                outList.Add(new ToolCall { Name = (string)fn["name"], Id = c.TryGetValue("id", out var id) ? id as string : null, Arguments = args, ArgumentsJson = argsJson });
            }
            return outList;
        }

        static string Norm(string s) => Regex.Replace(s ?? "", @"\W+", " ").Trim().ToLowerInvariant();

        static bool Contains(string document, string evidence)
        {
            var ev = Norm(evidence);
            if (ev.Length < 8) return false;
            var doc = Norm(document);
            if (doc.Contains(ev)) return true;
            var words = ev.Split(' ');
            if (words.Length < 6) return false;
            int windows = words.Length - 5, hits = 0;
            for (int i = 0; i < windows; i++) if (doc.Contains(string.Join(" ", words, i, 6))) hits++;
            return hits >= 0.8 * windows;
        }
    }
}
