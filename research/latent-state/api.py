"""One place every paid call goes through: the hosted model, the spend kept in a file, and a hard cap.

Spend is what the server says each call cost (usage.cost), summed in SPEND (a JSON file) across every tool of this
read. A call is refused once the sum reaches CAP_USD. --fake in a tool means no call leaves the machine.
"""
import hashlib
import json
import os
import threading
import time
import urllib.error
import urllib.request

URL = "https://openrouter.ai/api/v1/chat/completions"
MIND = "qwen/qwen3-32b"
GRADER = "anthropic/claude-haiku-5.5"
CAP_USD = float(os.environ.get("LATENT_CAP_USD", "0.95"))
SPEND = os.environ.get("LATENT_SPEND", "/home/user/out/latent-state/spend.json")
_lock = threading.Lock()


def h(text: str) -> int:
    return int(hashlib.sha256(text.encode()).hexdigest()[:8], 16)


def spent() -> dict:
    try:
        return json.load(open(SPEND))
    except (OSError, ValueError):
        return {"usd": 0.0, "calls": 0, "by": {}}


def _add(label: str, cost: float, pt: int, ct: int) -> None:
    with _lock:
        s = spent()
        s["usd"] = round(s["usd"] + cost, 6)
        s["calls"] += 1
        b = s["by"].setdefault(label, {"usd": 0.0, "calls": 0, "pt": 0, "ct": 0})
        b["usd"], b["calls"], b["pt"], b["ct"] = round(b["usd"] + cost, 6), b["calls"] + 1, b["pt"] + pt, b["ct"] + ct
        json.dump(s, open(SPEND, "w"))


class OverCap(RuntimeError):
    pass


def chat(label: str, model: str, messages: list, *, temperature: float, max_tokens: int, seed: int | None = None,
         schema: dict | None = None, name: str = "reply", top_p: float | None = None, pin: bool = True) -> dict:
    """One chat completion. Returns {text, pt, ct, cost, s, finish, provider} or {error}."""
    if spent()["usd"] >= CAP_USD:
        raise OverCap(f"spend {spent()['usd']} reached the cap {CAP_USD}")
    body = {"model": model, "messages": messages, "temperature": temperature, "max_tokens": max_tokens,
            "usage": {"include": True}, "reasoning": {"enabled": False}}
    if top_p is not None:
        body["top_p"] = top_p
    if seed is not None:
        body["seed"] = seed
    if schema is not None:
        body["response_format"] = {"type": "json_schema", "json_schema": {"name": name, "schema": schema, "strict": True}}
    if pin and model == MIND:  # as the play world asked it: one provider, no fallback
        body["provider"] = {"only": ["deepinfra"], "allow_fallbacks": False}
    req = urllib.request.Request(URL, json.dumps(body).encode(), {
        "Content-Type": "application/json", "Authorization": "Bearer " + os.environ["OPENROUTER_API_KEY"]})
    err = None
    for attempt in range(4):
        t0 = time.monotonic()
        try:
            with urllib.request.urlopen(req, timeout=120) as r:
                out = json.load(r)
            if not out.get("choices"):
                raise ValueError("no choices: " + json.dumps(out)[:200])
            u = out.get("usage") or {}
            cost = float(u.get("cost") or 0)
            _add(label, cost, u.get("prompt_tokens") or 0, u.get("completion_tokens") or 0)
            c = out["choices"][0]
            return {"text": (c["message"].get("content") or "").strip(), "pt": u.get("prompt_tokens"),
                    "ct": u.get("completion_tokens"), "cost": cost, "s": round(time.monotonic() - t0, 2),
                    "finish": c.get("finish_reason"), "provider": out.get("provider")}
        except urllib.error.HTTPError as e:
            err = f"HTTP {e.code}: {e.read()[:300]!r}"
            if 400 <= e.code < 500 and e.code not in (408, 429):
                break
        except Exception as e:  # noqa: BLE001
            err = f"{type(e).__name__}: {str(e)[:200]}"
        time.sleep(2 ** attempt)
    return {"error": err}
