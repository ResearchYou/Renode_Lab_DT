#!/usr/bin/env python3
"""Probe the FEP DeepSeek endpoint: token expiry, ready workers, queue wait, speed.

Run before adding workers or a persona round. A first-token wait above about 15 s
means the engine is saturated: more streams add waiting, not work.

The owner token is read from its file in this process and never printed.
"""
import base64
import json
import os
import time
import urllib.request

BASE = os.environ.get("FEP_BASE", "http://127.0.0.1:19132")
TOKEN_FILE = os.path.expanduser("~/.local/state/fep-deepseek0731/owner.token")
MODEL = "deepseek-ai/DeepSeek-V4.1-Flash"


def main() -> int:
    tok = open(TOKEN_FILE).read().strip()
    for part in tok.split(".")[1:]:
        try:
            claims = json.loads(base64.urlsafe_b64decode(part + "=" * (-len(part) % 4)))
            print("token exp", time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(claims["exp"])))
            break
        except Exception:
            continue
    else:
        print("token exp unreadable")

    auth = {"Authorization": "Bearer " + tok}
    try:
        health = urllib.request.urlopen(urllib.request.Request(BASE + "/health", headers=auth), timeout=15)
        print("health", health.read().decode(errors="replace")[:200])
    except Exception as exc:
        print("health error", type(exc).__name__, str(exc)[:120])

    body = {
        "model": MODEL,
        "max_tokens": 300,
        "stream": True,
        "messages": [{"role": "user", "content": "Count from 1 to 80, numbers separated by spaces."}],
    }
    req = urllib.request.Request(
        BASE + "/v1/chat/completions",
        data=json.dumps(body).encode(),
        headers={**auth, "Content-Type": "application/json"},
    )
    start = time.time()
    first = None
    chunks = 0
    try:
        with urllib.request.urlopen(req, timeout=300) as resp:
            for line in resp:
                if not line.startswith(b"data: ") or b"[DONE]" in line:
                    continue
                delta = (json.loads(line[6:]).get("choices") or [{}])[0].get("delta", {})
                if delta.get("content") or delta.get("reasoning_content") or delta.get("reasoning"):
                    chunks += 1
                    if first is None:
                        first = time.time() - start
    except Exception as exc:
        print("probe error", type(exc).__name__, str(exc)[:160])
        return 1
    total = time.time() - start
    if first is None:
        print(f"probe: no content in {total:.1f} s")
        return 1
    rate = chunks / max(total - first, 0.01)
    print(f"probe: first token after {first:.1f} s, total {total:.1f} s, {chunks} chunks, {rate:.1f} chunks/s after the first")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
