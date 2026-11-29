using System;
using System.Collections;
using System.Collections.Generic;
using System.Globalization;
using System.Text;

namespace PackagedIntelligence
{
    /// <summary>
    /// Tiny dependency-free JSON reader/writer so the SDK works in Unity and any .NET without packages.
    /// Parse returns Dictionary&lt;string, object&gt;, List&lt;object&gt;, string, double, bool or null.
    /// Write accepts those plus any IDictionary/IEnumerable, numbers and anonymous-free POCO-less values.
    /// </summary>
    public static class MiniJson
    {
        public static object Parse(string json)
        {
            if (json == null) throw new ArgumentNullException(nameof(json));
            var p = new Parser(json);
            p.Ws();
            var v = p.Value();
            p.Ws();
            if (p.I != json.Length) throw new FormatException("Unexpected trailing characters in JSON at " + p.I);
            return v;
        }

        public static string Write(object value)
        {
            var sb = new StringBuilder();
            WriteValue(sb, value);
            return sb.ToString();
        }

        static void WriteValue(StringBuilder sb, object v)
        {
            switch (v)
            {
                case null: sb.Append("null"); return;
                case string s: WriteString(sb, s); return;
                case bool b: sb.Append(b ? "true" : "false"); return;
                case double d: sb.Append(d.ToString("R", CultureInfo.InvariantCulture)); return;
                case float f: sb.Append(f.ToString("R", CultureInfo.InvariantCulture)); return;
                case int or long or short or byte or uint or ulong or decimal:
                    sb.Append(Convert.ToString(v, CultureInfo.InvariantCulture)); return;
                case RawJson r: sb.Append(r.Json); return;
                case IDictionary dict:
                    sb.Append('{');
                    bool first = true;
                    foreach (DictionaryEntry e in dict)
                    {
                        if (!first) sb.Append(',');
                        first = false;
                        WriteString(sb, Convert.ToString(e.Key, CultureInfo.InvariantCulture));
                        sb.Append(':');
                        WriteValue(sb, e.Value);
                    }
                    sb.Append('}');
                    return;
                case IEnumerable list:
                    sb.Append('[');
                    bool f1 = true;
                    foreach (var item in list)
                    {
                        if (!f1) sb.Append(',');
                        f1 = false;
                        WriteValue(sb, item);
                    }
                    sb.Append(']');
                    return;
                default:
                    WriteString(sb, Convert.ToString(v, CultureInfo.InvariantCulture)); return;
            }
        }

        static void WriteString(StringBuilder sb, string s)
        {
            sb.Append('"');
            foreach (var c in s)
            {
                switch (c)
                {
                    case '"': sb.Append("\\\""); break;
                    case '\\': sb.Append("\\\\"); break;
                    case '\n': sb.Append("\\n"); break;
                    case '\r': sb.Append("\\r"); break;
                    case '\t': sb.Append("\\t"); break;
                    case '\b': sb.Append("\\b"); break;
                    case '\f': sb.Append("\\f"); break;
                    default:
                        if (c < 0x20) sb.Append("\\u").Append(((int)c).ToString("x4"));
                        else sb.Append(c);
                        break;
                }
            }
            sb.Append('"');
        }

        sealed class Parser
        {
            readonly string s;
            public int I;
            public Parser(string s) { this.s = s; }

            public void Ws() { while (I < s.Length && char.IsWhiteSpace(s[I])) I++; }

            public object Value()
            {
                if (I >= s.Length) throw new FormatException("Unexpected end of JSON");
                char c = s[I];
                if (c == '{') return Obj();
                if (c == '[') return Arr();
                if (c == '"') return Str();
                if (c == 't') { Expect("true"); return true; }
                if (c == 'f') { Expect("false"); return false; }
                if (c == 'n') { Expect("null"); return null; }
                return Num();
            }

            void Expect(string word)
            {
                if (string.CompareOrdinal(s, I, word, 0, word.Length) != 0) throw new FormatException("Invalid JSON at " + I);
                I += word.Length;
            }

            Dictionary<string, object> Obj()
            {
                var d = new Dictionary<string, object>();
                I++; Ws();
                if (I < s.Length && s[I] == '}') { I++; return d; }
                while (true)
                {
                    Ws();
                    var k = Str();
                    Ws();
                    if (I >= s.Length || s[I] != ':') throw new FormatException("Expected ':' at " + I);
                    I++; Ws();
                    d[k] = Value();
                    Ws();
                    if (I < s.Length && s[I] == ',') { I++; continue; }
                    if (I < s.Length && s[I] == '}') { I++; return d; }
                    throw new FormatException("Expected ',' or '}' at " + I);
                }
            }

            List<object> Arr()
            {
                var l = new List<object>();
                I++; Ws();
                if (I < s.Length && s[I] == ']') { I++; return l; }
                while (true)
                {
                    Ws();
                    l.Add(Value());
                    Ws();
                    if (I < s.Length && s[I] == ',') { I++; continue; }
                    if (I < s.Length && s[I] == ']') { I++; return l; }
                    throw new FormatException("Expected ',' or ']' at " + I);
                }
            }

            string Str()
            {
                if (s[I] != '"') throw new FormatException("Expected string at " + I);
                I++;
                var sb = new StringBuilder();
                while (I < s.Length)
                {
                    char c = s[I++];
                    if (c == '"') return sb.ToString();
                    if (c != '\\') { sb.Append(c); continue; }
                    char e = s[I++];
                    switch (e)
                    {
                        case 'n': sb.Append('\n'); break;
                        case 'r': sb.Append('\r'); break;
                        case 't': sb.Append('\t'); break;
                        case 'b': sb.Append('\b'); break;
                        case 'f': sb.Append('\f'); break;
                        case 'u':
                            sb.Append((char)Convert.ToInt32(s.Substring(I, 4), 16));
                            I += 4;
                            break;
                        default: sb.Append(e); break;
                    }
                }
                throw new FormatException("Unterminated string");
            }

            object Num()
            {
                int start = I;
                while (I < s.Length && "+-0123456789.eE".IndexOf(s[I]) >= 0) I++;
                if (start == I) throw new FormatException("Invalid JSON at " + I);
                return double.Parse(s.Substring(start, I - start), NumberStyles.Float, CultureInfo.InvariantCulture);
            }
        }
    }

    /// <summary>A JSON fragment written verbatim by MiniJson.Write (e.g. a schema you already have as text).</summary>
    public sealed class RawJson
    {
        public string Json { get; }
        public RawJson(string json) { Json = json; }
    }
}
