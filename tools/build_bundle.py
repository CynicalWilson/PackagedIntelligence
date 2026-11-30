"""Assemble the 'pi' bundle that apps ship: pi-host + package.json + runtime + models.

    python tools/build_bundle.py --out dist/pi --backends vulkan,cpu,cuda \
        --model main=path/to/gemma-4-E2B_q4_0-it.gguf --model draft=path/to/mtp-gemma-4-E2B-it.gguf

Runtimes are downloaded from the pinned llama.cpp release into .cache/ if not there yet. Models not given with
--model are downloaded from Hugging Face into .cache/models/ (3.45 GB, once). pi-host is built with Go if
dist/pi-host.exe is missing. So with Go and Python installed, `python tools/build_bundle.py` alone is enough.
--slim leaves the models out (the SDK's connect(fetch=True) downloads them on first run).
--download-backends cuda leaves NVIDIA's CUDA runtime out and lists it in package.json instead: 'pi-host fetch'
then downloads it from the llama.cpp release on PCs with an NVIDIA GPU. --public is --slim plus that; it is what
the project's GitHub releases are built with, so they never redistribute NVIDIA files.
Release archives and model files are pinned by size and sha256 below, so a slim bundle needs no model download.
Standard library only.
"""
import argparse, hashlib, io, json, os, shutil, sys, urllib.request, zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LLAMA_BUILD = "b12844"
RUNTIME_ID = f"llama-{LLAMA_BUILD}"
REL = f"https://github.com/ggml-org/llama.cpp/releases/download/{LLAMA_BUILD}/"
ZIPS = {  # backend -> release assets as (name, size, sha256); cuda also needs NVIDIA's runtime libraries
    "cpu": [(f"llama-{LLAMA_BUILD}-bin-win-cpu-x64.zip", 25414178,
             "8d0c4c09d1cca80013fa850309579181b85df4d43909c933170fdebe36fab6f2")],
    "vulkan": [(f"llama-{LLAMA_BUILD}-bin-win-vulkan-x64.zip", 39399634,
                "d8d16d9d2ab25972aaf0f5d71303b85e834ed3f5065c0bf62a9f546ff3102285")],
    "cuda": [(f"llama-{LLAMA_BUILD}-bin-win-cuda-13.5-x64.zip", 232567297,
              "6d8437a558a667c05e7b7600f7f2fd894881d8356a9142fe8d6394e7d278f5c8"),
             ("cudart-llama-bin-win-cuda-13.5-x64.zip", 426314199,
              "c2bf4cc202bfbaaa7a0b75f5082457c3811326947bb216059b72839d844e9cba")],
}
MODELS = {  # role -> (id, default file name, download url, size, sha256)
    "main": ("gemma-4-e2b-it-qat-q4_0", "gemma-4-E2B_q4_0-it.gguf",
             "https://huggingface.co/google/gemma-4-E2B-it-qat-q4_0-gguf/resolve/main/gemma-4-E2B_q4_0-it.gguf",
             3349516256, "fa401b55b07ee70a54c6dae3903c783a6e65064312529ea57175cb5f8dec6634"),
    "draft": ("gemma-4-e2b-it-mtp", "mtp-gemma-4-E2B-it.gguf",
              "https://huggingface.co/unsloth/gemma-4-E2B-it-GGUF/resolve/main/mtp-gemma-4-E2B-it.gguf",
              97817664, "9eba819938efccfd6044f8af84e3bbfddc639a2bcf32ebc36420e6a649191919"),
}
# llama.cpp release zips carry every tool; the host only needs llama-server and its libraries.
SKIP = {"llama-cli-impl.dll", "llama-bench-impl.dll", "llama-batched-bench-impl.dll", "llama-completion-impl.dll",
        "llama-perplexity-impl.dll", "llama-quantize-impl.dll", "llama-fit-params-impl.dll", "ggml-rpc-server.exe"}
SERVER_DEFAULTS = {"ctx": 32768, "parallel": 4, "sleep_idle_seconds": 300, "min_free_vram_mib": 3500,
                   "draft_n_max": 2, "alias": "gemma-4-e2b"}


def runtime_dir(backend):
    d = ROOT / ".cache" / "runtime" / RUNTIME_ID / backend
    if (d / "llama-server.exe").exists():
        return d
    d.mkdir(parents=True, exist_ok=True)
    for name, size, digest in ZIPS[backend]:
        print(f"downloading {name}", flush=True)
        with urllib.request.urlopen(REL + name, timeout=1200) as r:
            data = r.read()
        if len(data) != size or hashlib.sha256(data).hexdigest() != digest:
            shutil.rmtree(d)
            sys.exit(f"{name}: size or sha256 does not match the pinned value")
        zipfile.ZipFile(io.BytesIO(data)).extractall(d)
    return d


def model_file(role):
    """Download a model into .cache/models once and return its path."""
    _, fname, url, _, _ = MODELS[role]
    d = ROOT / ".cache" / "models"
    d.mkdir(parents=True, exist_ok=True)
    p = d / fname
    if p.exists():
        return p
    print(f"downloading {fname} from {url}", flush=True)
    part = p.with_suffix(".part")
    with urllib.request.urlopen(url, timeout=1200) as r, open(part, "wb") as f:
        shutil.copyfileobj(r, f, 1 << 22)
    part.replace(p)
    return p


def build_host(dst):
    """Cross-compile pi-host for Windows x64 (needs Go 1.22+)."""
    go = shutil.which("go")
    if not go:
        sys.exit(f"pi-host not found at {dst} and Go is not installed; install Go 1.22+ or pass --pi-host")
    print("building pi-host", flush=True)
    env = dict(os.environ, GOOS="windows", GOARCH="amd64", CGO_ENABLED="0")
    import subprocess
    subprocess.run([go, "build", "-trimpath", "-ldflags", "-s -w", "-o", str(dst), "."], cwd=ROOT / "host",
                   env=env, check=True)


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 22), b""):
            h.update(chunk)
    return h.hexdigest()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(ROOT / "dist" / "pi"))
    ap.add_argument("--version", default="0.1.3", help="package version (newer bundles update the shared store)")
    ap.add_argument("--backends", default="vulkan,cpu,cuda", help="comma list of cuda, vulkan, cpu")
    ap.add_argument("--model", action="append", default=[], help="role=path, role is main or draft")
    ap.add_argument("--pi-host", default=str(ROOT / "dist" / "pi-host.exe"))
    ap.add_argument("--slim", action="store_true", help="leave model files out; they are downloaded on first run")
    ap.add_argument("--download-backends", default="",
                    help="comma list of backends left out of the bundle and downloaded by 'pi-host fetch' (cuda)")
    ap.add_argument("--public", action="store_true",
                    help="bundle for public release: --slim --download-backends cuda (no NVIDIA files inside)")
    a = ap.parse_args()
    if a.public:
        a.slim = True
        a.download_backends = a.download_backends or "cuda"
    downloads = [b.strip() for b in a.download_backends.split(",") if b.strip()]

    out = Path(a.out)
    if out.exists():
        shutil.rmtree(out)
    (out / "models").mkdir(parents=True)
    backends = [b.strip() for b in a.backends.split(",") if b.strip()]
    for b in downloads:
        if b not in backends:
            backends.append(b)

    for b in backends:
        if b in downloads:
            print(f"runtime {b}: not bundled, 'pi-host fetch' downloads it", flush=True)
            continue
        src = runtime_dir(b)
        dst = out / "runtime" / RUNTIME_ID / b
        dst.mkdir(parents=True)
        for f in src.iterdir():
            if f.is_file() and f.name not in SKIP and (f.suffix == ".dll" or f.name == "llama-server.exe"
                                                       or f.name.upper().startswith("LICENSE")):
                shutil.copy2(f, dst / f.name)
        print(f"runtime {b}: {sum(f.stat().st_size for f in dst.iterdir()) / 1e6:.0f} MB", flush=True)

    paths = dict(m.split("=", 1) for m in a.model)
    models = []
    for role, (mid, fname, url, size, digest) in MODELS.items():
        if a.slim and role not in paths:
            # pinned: no need to download 3.45 GB just to hash it
            models.append({"id": mid, "role": role, "file": fname, "size": size, "sha256": digest, "url": url})
            continue
        p = Path(paths[role]) if role in paths else model_file(role)
        print(f"hashing {p.name}", flush=True)
        h = sha256(p)
        if h != digest:
            print(f"warning: {p.name} differs from the pinned {fname}; the bundle uses this file's hash", flush=True)
        models.append({"id": mid, "role": role, "file": fname, "size": p.stat().st_size, "sha256": h, "url": url})
        if not a.slim:
            shutil.copyfile(p, out / "models" / fname)

    host = Path(a.pi_host)
    if not host.exists():
        build_host(host)
    shutil.copy2(host, out / "pi-host.exe")

    runtime = {"id": RUNTIME_ID, "backends": backends}
    if downloads:
        runtime["downloads"] = {b: [{"url": REL + n, "size": sz, "sha256": h} for n, sz, h in ZIPS[b]]
                                for b in downloads}
    pkg = {"package_version": a.version, "api": 1, "runtime": runtime, "models": models, "server": SERVER_DEFAULTS}
    (out / "package.json").write_text(json.dumps(pkg, indent=2), encoding="utf-8")
    for f in ("NOTICE.md",):
        if (ROOT / f).exists():
            shutil.copy2(ROOT / f, out / f)
    if (ROOT / "LICENSES").is_dir():
        shutil.copytree(ROOT / "LICENSES", out / "LICENSES")
    total = sum(f.stat().st_size for f in out.rglob("*") if f.is_file())
    print(f"bundle ready: {out} ({total / 1e9:.2f} GB)")


if __name__ == "__main__":
    main()
