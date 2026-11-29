"""Quick Vulkan vs CUDA check for the package runtime choice: QAT Q4_0 + MTP, 4090."""
import json, subprocess, time, requests
B = r"C:\Users\max_w\bundled-llm-bench"
C = r"F:\DevEnv\PackagedIntelligence\.cache"
M = B + r"\gemma\models\gemma-4-E2B_q4_0-it-qat.gguf"
MTP = B + r"\gemma\models\mtp-gemma-4-E2B-it.gguf"
URL = "http://127.0.0.1:8099"
FL = ["-ngl", "99", "-fa", "on", "--jinja", "--reasoning-budget", "0", "--swa-full", "--ctx-checkpoints", "64",
      "--checkpoint-min-step", "16", "--fit", "off", "-c", "32768", "--port", "8099"]
SPEC = ["--spec-type", "draft-mtp", "--spec-draft-model", MTP, "--spec-draft-n-max", "2"]
VK = C + r"\vulkan\llama-server.exe"
RUNS = [("cuda", B + r"\bin\cuda\llama-server.exe", []), ("cuda+mtp", B + r"\bin\cuda\llama-server.exe", SPEC),
        ("vulkan", VK, ["-dev", "Vulkan1"]), ("vulkan+mtp", VK, ["-dev", "Vulkan1", "-devd", "Vulkan1"] + SPEC),
        ("cpu", B + r"\bin\cpu\llama-server.exe", ["-ngl", "0", "-t", "8"]), ("cpu+mtp", B + r"\bin\cpu\llama-server.exe", ["-ngl", "0", "-t", "8"] + SPEC)]
def vram():
    return int(subprocess.run(["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"], capture_output=True, text=True).stdout.split()[0])
out = []
for tag, exe, extra in RUNS:
    v0 = vram(); t0 = time.time()
    p = subprocess.Popen([exe, "-m", M, *FL, *extra], stdout=open(rf"{C}\{tag}.log", "w"), stderr=subprocess.STDOUT)
    ok = False
    while time.time() - t0 < 180 and p.poll() is None:
        try:
            if requests.get(URL + "/health", timeout=1).status_code == 200: ok = True; break
        except Exception: pass
        time.sleep(0.3)
    load = time.time() - t0
    if not ok:
        out.append({"setting": tag, "error": "no start"}); print(out[-1], flush=True); p.kill(); continue
    tps = []
    for i in range(2 if tag.startswith("cpu") else 3):
        r = requests.post(URL + "/v1/chat/completions", json={"messages": [{"role": "user", "content": "Write a detailed 400-word guide on organising photo folders on a laptop."}],
                          "max_tokens": 300 if tag.startswith("cpu") else 500, "temperature": 0, "cache_prompt": False}).json()
        tps.append(r["timings"]["predicted_per_second"])
    t1 = time.perf_counter()
    r = requests.post(URL + "/v1/chat/completions", json={"messages": [{"role": "system", "content": "You are Brenna, a gruff blacksmith in a fantasy village. Reply in one or two short sentences."}, {"role": "user", "content": "Can you fix my sword before nightfall?"}], "max_tokens": 60, "temperature": 0.7}).json()
    npc = time.perf_counter() - t1
    out.append({"setting": tag, "load_s": round(load, 1), "gen_tps": round(sum(tps) / len(tps), 1), "npc_line_s": round(npc, 3), "vram_gb": round((vram() - v0) / 1024, 2)})
    print(out[-1], flush=True)
    p.terminate(); p.wait(30); time.sleep(2)
json.dump(out, open(rf"{C}\vk_vs_cuda.json", "w"), indent=1)
