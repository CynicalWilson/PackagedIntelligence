using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Net.Http;
using System.Runtime.InteropServices;
using System.Threading;
using System.Threading.Tasks;

namespace PackagedIntelligence
{
    /// <summary>Connection details written by the running host (host.json).</summary>
    public sealed class HostInfo
    {
        public string BaseUrl, Token, Backend, Device, DeviceName, Model, PackageVersion;
        public int Port, Pid, ServerPid, Ctx, Parallel, Api;
        public bool Draft;

        internal static HostInfo From(Dictionary<string, object> d)
        {
            string S(string k) => d.TryGetValue(k, out var v) ? v as string : null;
            int I(string k) => d.TryGetValue(k, out var v) && v is double x ? (int)x : 0;
            return new HostInfo
            {
                BaseUrl = S("base_url"), Token = S("token"), Backend = S("backend"), Device = S("device"),
                DeviceName = S("device_name"), Model = S("model"), PackageVersion = S("package_version"),
                Port = I("port"), Pid = I("pid"), ServerPid = I("server_pid"), Ctx = I("ctx"), Parallel = I("parallel"),
                Api = I("api"), Draft = d.TryGetValue("draft", out var dr) && dr is bool b && b,
            };
        }
    }

    /// <summary>Finds, installs and starts the shared host by calling pi-host.</summary>
    public static class PiHost
    {
        static readonly string Exe = RuntimeInformation.IsOSPlatform(OSPlatform.Windows) ? "pi-host.exe" : "pi-host";

        /// <summary>The shared store: PI_HOME, else %LOCALAPPDATA%\PackagedIntelligence.</summary>
        public static string Home
        {
            get
            {
                var h = Environment.GetEnvironmentVariable("PI_HOME");
                if (!string.IsNullOrEmpty(h)) return h;
                return Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "PackagedIntelligence");
            }
        }

        public static HostInfo ReadHostFile()
        {
            try { return HostInfo.From((Dictionary<string, object>)MiniJson.Parse(File.ReadAllText(Path.Combine(Home, "host.json")))); }
            catch { return null; }
        }

        public static async Task<bool> IsHealthyAsync(HttpClient http, HostInfo h, CancellationToken ct = default)
        {
            if (h == null) return false;
            try
            {
                using var req = new HttpRequestMessage(HttpMethod.Get, h.BaseUrl + "/health");
                req.Headers.TryAddWithoutValidation("Authorization", "Bearer " + h.Token);
                using var cts = CancellationTokenSource.CreateLinkedTokenSource(ct);
                cts.CancelAfter(TimeSpan.FromSeconds(2));
                using var resp = await http.SendAsync(req, cts.Token).ConfigureAwait(false);
                return resp.IsSuccessStatusCode;
            }
            catch { return false; }
        }

        // Windows command-line quoting (CommandLineToArgvW rules).
        static string Quote(string a)
        {
            if (a.Length > 0 && a.IndexOfAny(new[] { ' ', '\t', '"' }) < 0) return a;
            var sb = new System.Text.StringBuilder("\"");
            int bs = 0;
            foreach (var c in a)
            {
                if (c == '\\') { bs++; continue; }
                if (c == '"') { sb.Append('\\', bs * 2 + 1).Append('"'); bs = 0; continue; }
                sb.Append('\\', bs).Append(c); bs = 0;
            }
            return sb.Append('\\', bs * 2).Append('"').ToString();
        }

        /// <summary>PI_BUNDLE, else a "pi" folder next to the app's executable, if present.</summary>
        public static string DefaultBundleDir()
        {
            var env = Environment.GetEnvironmentVariable("PI_BUNDLE");
            if (!string.IsNullOrEmpty(env)) return env;
            var dir = Path.Combine(AppContext.BaseDirectory, "pi");
            return File.Exists(Path.Combine(dir, "package.json")) ? dir : null;
        }

        /// <summary>Install from bundleDir if needed, start the host if needed, and return its connection info.</summary>
        public static async Task<HostInfo> EnsureAsync(HttpClient http, string appId, string bundleDir, bool fetch,
                                                       TimeSpan timeout, CancellationToken ct = default)
        {
            bundleDir ??= DefaultBundleDir();
            if (bundleDir == null)
            {
                var info = ReadHostFile();
                if (await IsHealthyAsync(http, info, ct).ConfigureAwait(false)) return info;
            }
            string exe = null;
            if (bundleDir != null && File.Exists(Path.Combine(bundleDir, Exe))) exe = Path.Combine(bundleDir, Exe);
            else if (File.Exists(Path.Combine(Home, "bin", Exe))) exe = Path.Combine(Home, "bin", Exe);
            if (exe == null)
                throw new PiException("pi-host not found. Ship the 'pi' bundle with your app and pass bundleDir, " +
                                      "or install PackagedIntelligence once with 'pi-host install --bundle <dir>'.");

            var psi = new ProcessStartInfo(exe)
            {
                UseShellExecute = false, CreateNoWindow = true,
                RedirectStandardOutput = true, RedirectStandardError = true,
            };
            var args = new List<string>();
            void Arg(string a) => args.Add(a);
            Arg("ensure"); Arg("--timeout"); Arg(((int)timeout.TotalSeconds).ToString());
            if (bundleDir != null) { Arg("--bundle"); Arg(Path.GetFullPath(bundleDir)); }
            if (!string.IsNullOrEmpty(appId)) { Arg("--app"); Arg(appId); }
            if (fetch) Arg("--fetch");
            psi.Arguments = string.Join(" ", args.ConvertAll(Quote));

            using var p = Process.Start(psi) ?? throw new PiException("could not start pi-host");
            var stdout = p.StandardOutput.ReadToEndAsync();
            var stderr = p.StandardError.ReadToEndAsync();
            using (ct.Register(() => { try { p.Kill(); } catch { } }))
                await Task.Run(() => p.WaitForExit(), ct).ConfigureAwait(false);
            if (p.ExitCode != 0)
            {
                var err = (await stderr.ConfigureAwait(false)).Trim();
                throw new PiException(string.IsNullOrEmpty(err) ? "pi-host exited with " + p.ExitCode : err);
            }
            return HostInfo.From((Dictionary<string, object>)MiniJson.Parse(await stdout.ConfigureAwait(false)));
        }
    }

    public class PiException : Exception
    {
        public int Status { get; }
        public PiException(string message, int status = 0) : base(message) { Status = status; }
    }
}
