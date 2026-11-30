"""Four bounded API checks. Tool calls are inspected as data."""
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import urllib.request

server, model, threads, batch_threads, output = sys.argv[1:]
target = Path(output)
target.mkdir(parents=True, exist_ok=True)
if (target/"quality.json").exists():
    raise SystemExit(0)
port = 19475
opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
base = f"http://127.0.0.1:{port}"
command = [server, "-m", model, "-ngl", "0", "-t", threads, "-tb", batch_threads, "-c", "4096",
           "-np", "1", "--no-warmup", "--no-webui", "--no-cache-prompt", "--reasoning", "off", "--host",
           "127.0.0.1", "--port", str(port)]
if Path(server).name == "kinetic":
    command = [server, "serve", model, "--device", "cpu", "-t", threads,
               "-c", "4096", "--host", "127.0.0.1", "--port", str(port),
               "--no-prompt-cache", "--off", "rad1"]
with (target/"server.txt").open("w") as log:
    process = subprocess.Popen(command, stdout=log, stderr=subprocess.STDOUT,
                               env={**os.environ, "XDG_CACHE_HOME": str((target / "cache").resolve()), "LD_LIBRARY_PATH": str(Path(server).parent)})
    try:
        deadline = time.monotonic() + 30
        while True:
            if process.poll() is not None or time.monotonic() > deadline:
                raise RuntimeError("Quality server did not become healthy")
            try:
                with opener.open(base+"/health", timeout=1):
                    break
            except OSError:
                time.sleep(.1)
        def ask(prompt, **kwargs):
            payload = dict(messages=[dict(role="user", content=prompt)], max_tokens=48,
                           temperature=0, seed=42, **kwargs)
            request = urllib.request.Request(base+"/v1/chat/completions",
                      json.dumps(payload).encode(), {"Content-Type":"application/json"})
            with opener.open(request, timeout=40) as response:
                return json.load(response)["choices"][0]["message"]
        cases = {}
        checks = [
            ("conversation", "What is 2 + 3? Answer in one sentence.", {},
             lambda r: "5" in r.get("content", "") or "five" in r.get("content", "").lower()),
            ("instruction", "Reply with exactly this word: READY", {},
             lambda r: r.get("content", "").strip() == "READY"),
            ("json", 'Return {"status":"ready"} as JSON.', {"response_format":{"type":"json_object"}},
             lambda r: json.loads(r["content"]) == {"status":"ready"}),
            ("tool", "Use lookup_city to look up Rabat. Do not answer directly.",
             {"tools":[{"type":"function","function":{"name":"lookup_city",
               "description":"Look up a city", "parameters":{"type":"object",
               "properties":{"city":{"type":"string"}},"required":["city"]}}}],
              "tool_choice":"required"},
             lambda r: r["tool_calls"][0]["function"]["name"]=="lookup_city" and
                       json.loads(r["tool_calls"][0]["function"]["arguments"])=={"city":"Rabat"}),
        ]
        for name, prompt, params, check in checks:
            try:
                reply = ask(prompt, **params)
                cases[name] = dict(passed=False, response=reply)
                cases[name]["passed"] = bool(check(reply))
            except (ValueError, OSError, KeyError, IndexError, TypeError) as error:
                cases.setdefault(name, dict(passed=False))["error"] = str(error)
        (target/"quality.json").write_text(json.dumps(cases, indent=2)+"\n")
        print({k:v["passed"] for k,v in cases.items()}, flush=True)
    finally:
        process.terminate()
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()
