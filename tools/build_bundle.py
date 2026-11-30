"""Assemble the 'pi' bundle that apps ship: pi-host + package.json + runtime + models.

    python tools/build_bundle.py --out dist/pi --backends vulkan,cpu,cuda \
        --model main=path/to/gemma-4-E2B_q4_0-it.gguf --model draft=path/to/mtp-gemma-4-E2B-it.gguf

Runtimes are downloaded from the pinned llama.cpp release into .cache/ if not there yet. Models not given with
--model are downloaded from Hugging Face into .cache/models/ (3.45 GB, once). pi-host is built with Go if
dist/pi-host.exe is missing. So with Go and Python installed, `python tools/build_bundle.py` alone is enough.
--slim leaves the models out (the SDK's connect(fetch=True) downloads them on first run).
Standard library only.
"""
import argparse, hashlib, io, json, os, shutil, sys, urllib.request, zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LLAMA_BUILD = "b12844"
RUNTIME_ID = f"llama-{LLAMA_BUILD}"
REL = f"https://github.com/ggml-org/llama.cpp/releases/download/{LLAMA_BUILD}/"
ZIPS = {  # backend -> release assets (cuda also needs NVIDIA's runtime libraries)
    "cpu": [f"llama-{LLAMA_BUILD}-bin-win-cpu-x64.zip"],
    "vulkan": [f"llama-{LLAMA_BUILD}-bin-win-vulkan-x64.zip"],
    "cuda": [f"llama-{LLAMA_BUILD}-bin-win-cuda-13.5-x64.zip", "cudart-llama-bin-win-cuda-13.5-x64.zip"],
}
MODELS = {  # role -> (id, default file name, download url)
    "main": ("gemma-4-e2b-it-qat-q4_0", "gemma-4-E2B_q4_0-it.gguf",
             "https://huggingface.co/google/gemma-4-E2B-it-qat-q4_0-gguf/resolve/main/gemma-4-E2B_q4_0-it.gguf"),
    "draft": ("gemma-4-e2b-it-mtp", "mtp-gemma-4-E2B-it.gguf",
              "https://huggingface.co/unsloth/gemma-4-E2B-it-GGUF/resolve/main/mtp-gemma-4-E2B-it.gguf"),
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
    for name in ZIPS[backend]:
        print(f"downloading {name}", flush=True)
        with urllib.request.urlopen(REL + name, timeout=1200) as r:
            zipfile.ZipFile(io.BytesIO(r.read())).extractall(d)
    return d


def model_file(role):
    """Download a model into .cache/models once and return its path."""
    _, fname, url = MODELS[role]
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
    ap.add_argument("--version", default="0.1.2", help="package version (newer bundles update the shared store)")
    ap.add_argument("--backends", default="vulkan,cpu,cuda", help="comma list of cuda, vulkan, cpu")
    ap.add_argument("--model", action="append", default=[], help="role=path, role is main or draft")
    ap.add_argument("--pi-host", default=str(ROOT / "dist" / "pi-host.exe"))
    ap.add_argument("--slim", action="store_true", help="leave model files out; they are downloaded on first run")
    a = ap.parse_args()

    out = Path(a.out)
    if out.exists():
        shutil.rmtree(out)
    (out / "models").mkdir(parents=True)
    backends = [b.strip() for b in a.backends.split(",") if b.strip()]

    for b in backends:
        src = runtime_dir(b)
        dst = out / "runtime" / RUNTIME_ID / b
        dst.mkdir(parents=True)
        for f in src.iterdir():
            if f.is_file() and f.name not in SKIP and (f.suffix == ".dll" or f.name == "llama-server.exe"):
                shutil.copy2(f, dst / f.name)
        print(f"runtime {b}: {sum(f.stat().st_size for f in dst.iterdir()) / 1e6:.0f} MB", flush=True)

    paths = dict(m.split("=", 1) for m in a.model)
    models = []
    for role, (mid, fname, url) in MODELS.items():
        p = Path(paths[role]) if role in paths else model_file(role)
        print(f"hashing {p.name}", flush=True)
        models.append({"id": mid, "role": role, "file": fname, "size": p.stat().st_size, "sha256": sha256(p), "url": url})
        if not a.slim:
            shutil.copyfile(p, out / "models" / fname)

    host = Path(a.pi_host)
    if not host.exists():
        build_host(host)
    shutil.copy2(host, out / "pi-host.exe")

    pkg = {"package_version": a.version, "api": 1, "runtime": {"id": RUNTIME_ID, "backends": backends},
           "models": models, "server": SERVER_DEFAULTS}
    (out / "package.json").write_text(json.dumps(pkg, indent=2), encoding="utf-8")
    for f in ("NOTICE.md",):
        if (ROOT / f).exists():
            shutil.copy2(ROOT / f, out / f)
    total = sum(f.stat().st_size for f in out.rglob("*") if f.is_file())
    print(f"bundle ready: {out} ({total / 1e9:.2f} GB)")


if __name__ == "__main__":
    main()
