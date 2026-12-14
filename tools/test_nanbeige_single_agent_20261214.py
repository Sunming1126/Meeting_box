"""Run one frozen, synthetic meeting through the box's CPU llama-server."""

import json
import os
from pathlib import Path
import signal
import subprocess
import threading
import time
from urllib.request import Request, urlopen


ROOT = Path(__file__).resolve().parent
MODEL = ROOT / "Nanbeige4.3-3B-Q4_K_M.gguf"
URL = "http://127.0.0.1:18944"
MEMORY_KEYS = {"MemAvailable", "SwapFree"}


def status(path, keys):
    with open(path, encoding="ascii") as stream:
        return {
            key: int(value.split()[0])
            for line in stream
            for key, _, value in [line.partition(":")]
            if key in keys
        }


def main():
    request = json.loads((ROOT / "frozen-request.json").read_text(encoding="utf-8-sig"))
    request.pop("enable_thinking")
    request.update(
        model="nanbeige4.3-3b-q4_k_m",
        chat_template_kwargs={"enable_thinking": False, "preserve_thinking": False},
        stream_options={"include_usage": True},
        cache_prompt=False,
        seed=20261214,
        top_k=20,
        top_p=0.9,
        min_p=0.0,
        repeat_penalty=1.05,
    )
    (ROOT / "request.json").write_text(json.dumps(request, ensure_ascii=False, indent=2))
    binary = os.environ["NANBEIGE_LLAMA_SERVER"]
    command = [
        "nice", "-n", "5", "taskset", "-c", "4-7", binary,
        "-m", str(MODEL), "--host", "127.0.0.1", "--port", "18944",
        "--alias", request["model"], "-ngl", "0", "-c", "4096",
        "-t", "4", "-tb", "4", "-b", "192", "-ub", "96", "-np", "1",
        "-fa", "on", "-ctk", "q8_0", "-ctv", "q8_0", "--jinja",
    ]
    before = status("/proc/meminfo", MEMORY_KEYS)
    if before["MemAvailable"] < 3000 * 1024:
        raise RuntimeError(f"Insufficient available memory for the isolated test: {before}")
    samples = []
    emergency_stop = threading.Event()
    with (ROOT / "server.log").open("w", encoding="utf-8") as log:
        server = subprocess.Popen(command, cwd=ROOT, stdout=log, stderr=subprocess.STDOUT)

        def sample():
            low = 0
            while not emergency_stop.wait(0.5):
                if server.poll() is not None:
                    return
                system = status("/proc/meminfo", MEMORY_KEYS)
                try:
                    process = status(f"/proc/{server.pid}/status", {"VmHWM", "VmRSS"})
                except FileNotFoundError:
                    return
                samples.append({"time": time.monotonic(), **system, **process})
                low = low + 1 if system["MemAvailable"] < 400 * 1024 else 0
                if low >= 6 or before["SwapFree"] - system["SwapFree"] > 256 * 1024:
                    emergency_stop.set()
                    server.terminate()
                    return

        monitor = threading.Thread(target=sample, daemon=True)
        monitor.start()
        try:
            for _ in range(240):
                if server.poll() is not None:
                    raise RuntimeError(f"llama-server exited during startup: {server.returncode}")
                try:
                    with urlopen(URL + "/props", timeout=2) as response:
                        props = json.load(response)
                    break
                except OSError:
                    time.sleep(0.5)
            else:
                raise TimeoutError("llama-server startup timed out")
            (ROOT / "props.json").write_text(json.dumps(props, ensure_ascii=False, indent=2))
            http = Request(
                URL + "/v1/chat/completions",
                json.dumps(request, ensure_ascii=False).encode(),
                {"Content-Type": "application/json"},
            )
            started = time.monotonic()
            first = None
            finish = None
            usage = None
            timings = None
            answer = []
            reasoning = []
            with urlopen(http, timeout=600) as response, (ROOT / "events.sse").open("wb") as events:
                for line in response:
                    events.write(line)
                    events.flush()
                    if not line.startswith(b"data: ") or line.strip() == b"data: [DONE]":
                        continue
                    event = json.loads(line[6:])
                    usage = event.get("usage") or usage
                    timings = event.get("timings") or timings
                    for choice in event.get("choices", []):
                        delta = choice.get("delta", {})
                        if delta.get("content"):
                            if first is None:
                                first = time.monotonic() - started
                            answer.append(delta["content"])
                        if delta.get("reasoning_content"):
                            reasoning.append(delta["reasoning_content"])
                        finish = choice.get("finish_reason") or finish
            elapsed = time.monotonic() - started
            content = "".join(answer)
            (ROOT / "answer.md").write_text(content, encoding="utf-8")
            result = {
                "context": 4096, "max_context_model": 524288, "kv_type": "q8_0",
                "command": command, "first_content_seconds": first, "elapsed_seconds": elapsed,
                "finish_reason": finish, "usage": usage, "timings": timings,
                "reasoning_chars": sum(map(len, reasoning)), "output_chars": len(content),
                "brief_health": {"memory_before_kib": before},
            }
            if not content or not finish:
                raise RuntimeError("Inference stream ended without a completed answer")
            (ROOT / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=2))
            print(json.dumps(result), flush=True)
        finally:
            guarded = emergency_stop.is_set()
            emergency_stop.set()
            monitor.join(timeout=3)
            if server.poll() is None:
                server.send_signal(signal.SIGTERM)
                try:
                    server.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    server.kill()
                    server.wait()
            (ROOT / "memory.json").write_text(json.dumps({
                "guarded": guarded, "before_kib": before, "samples": samples,
            }))
            if guarded:
                print("MEMORY_GUARD_STOP", flush=True)


if __name__ == "__main__":
    main()
