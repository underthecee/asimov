"""Roles: a world may ask each role of its calls (llm.ROLE_KINDS: reading, decide, voice, turn) of a model of its own.

    python -m asiimov.live ... --mind llm --llm-url U --llm-model M --routes routes.json

routes.json names a client for each role it routes; a role it leaves out stays on the world's own client:

    {"reading": {"url": "https://openrouter.ai/api", "model": "qwen/qwen4-35b-a3b", "key_env": "OPENROUTER_API_KEY",
                 "body": {"reasoning": {"enabled": false}}, "verdict": "runs/ablate/x/verdict.json"},
     "voice":   {"url": "...", "model": "...", "unchecked": "why this runs without a bench"}}

A route is earned, not declared. A reading route needs a verdict (python -m asiimov.ablate read) in which the same
model, asked with the same body, the engine's own prompts and thinking as the route sends it, passed every reading
bench. The other roles have no automatic bench yet (their quality needs blind graders, L51), so a route for one must
say why it runs unchecked, the launch must pass --routes-unchecked (research worlds only: never --sandbox, and a world
for joon's play takes one only on joon's word), and runner.jsonl records that. Keys come from the environment and are never written.

Client only, like answer_first and --profile: no world rule reads a route, every mind event records the model that
answered, and replay serves the record. No --routes: every call is asked as before, byte for byte.

A reading route takes only the kinds its verdict cell passed, and never `hear` (no bench): the hearing stays on the
world's own client, or on --hear-url's where that is given. Routed clients share the world client's answer-hold and plan
lane.
"""
import hashlib
import json
import os

from .llm import HEAR_KINDS, ROLE_KINDS, LLMMind

ROLES = tuple(ROLE_KINDS)
FIELDS = {"url", "model", "key_env", "body", "temperature", "verdict", "unchecked"}


def _bad(path: str, why: str):
    raise SystemExit(f"{path}: {why}")


def load(path: str) -> dict:
    """routes.json, checked: unknown roles or fields are refused, never half applied."""
    with open(path) as f:
        spec = json.load(f)
    if not isinstance(spec, dict) or not spec:
        _bad(path, "not an object of routes")
    for role, r in spec.items():
        if role not in ROLES:
            _bad(path, f"unknown role {role!r} (roles: {', '.join(ROLES)})")
        if not isinstance(r, dict) or not isinstance(r.get("url"), str) or not isinstance(r.get("model"), str):
            _bad(path, f"{role}: url and model are needed")
        if set(r) - FIELDS:
            _bad(path, f"{role}: unknown fields {sorted(set(r) - FIELDS)}")
        if "body" in r and not isinstance(r["body"], dict):
            _bad(path, f"{role}: body is an object")
        if "verdict" in r and "unchecked" in r:
            _bad(path, f"{role}: a verdict or a reason to run unchecked, not both")
        if "verdict" not in r and not (isinstance(r.get("unchecked"), str) and r["unchecked"].strip()):
            _bad(path, f"{role}: needs a verdict (python -m asiimov.ablate read) or an `unchecked` reason")
    return spec


def earned(verdict_path: str, role: str, model: str, body: dict | None) -> dict:
    """The verdict cell that earns reading kinds for this model and body, or SystemExit: the kinds whose own bench the
    cell asked in full and passed (Review of #230, F1), never `hear` (no bench). Only a cell asked with the engine's own
    prompts and thinking off counts: a reworded prompt is a proposal for a registered read, not what the engine sends."""
    with open(verdict_path, "rb") as f:
        raw = f.read()
    v = json.loads(raw)
    if not isinstance(v, dict) or v.get("ablate") != 1:
        _bad(verdict_path, "not an ablate verdict")
    for cell in v.get("cells", []):
        if cell.get("model") == model and (cell.get("body") or {}) == (body or {}) and cell.get("prompts") == "main":
            got = (cell.get("roles") or {}).get(role) or {}
            from . import ablate
            # Review of #230 (F3): a kind is earned only on its bench's pinned rows or rows registered for a read
            src = {b: (x or {}).get("source") or {} for b, x in (cell.get("benches") or {}).items()}
            kinds = sorted(k for k in got.get("kinds") or () if k in ROLE_KINDS[role] and k not in HEAR_KINDS
                           and ablate.earns(ablate.KIND_BENCH.get(k, ""), src.get(ablate.KIND_BENCH.get(k, ""), {}).get("sha256")))
            if kinds and cell.get("think") == "off":
                return {"verdict": os.path.basename(verdict_path), "sha256": hashlib.sha256(raw).hexdigest(),
                        "cell": cell.get("cell"), "think": cell.get("think"), "prompts": cell.get("prompts"),
                        "kinds": kinds}
            _bad(verdict_path, f"{model} with body {body or {}} earned no {role} kind: failed {got.get('failed')}")
    _bad(verdict_path, f"no cell asked {model} with body {body or {}} and the engine's prompts")


def apply(mind: LLMMind, path: str, unchecked_ok: bool = False) -> dict:
    """Build each route's client, check it is earned, and set mind.routes. Returns what runner.jsonl records.
    An unchecked route (Steering 2026-12-11 03:01Z) is for research worlds only: refused unless the launch says so
    (unchecked_ok), never in a play world without joon's word, and it counts toward no bar."""
    spec = load(path)
    loose = sorted(role for role, r in spec.items() if "unchecked" in r)
    if loose and not unchecked_ok:
        _bad(path, f"unchecked routes ({', '.join(loose)}) are for research worlds only: launch with --routes-unchecked")
    with open(path, "rb") as f:
        rec = {"name": os.path.basename(path), "sha256": hashlib.sha256(f.read()).hexdigest(), "roles": {}}
    routes = {}
    for role, r in sorted(spec.items()):
        key = os.environ.get(r["key_env"]) if r.get("key_env") else None
        if r.get("key_env") and not key:
            _bad(path, f"{role}: ${r['key_env']} is not set")
        if "verdict" in r:
            if role != "reading":
                _bad(path, f"{role}: no bench earns this role yet; run it `unchecked` with a reason")
            how = earned(r["verdict"], role, r["model"], r.get("body"))
        else:
            how = {"unchecked": r["unchecked"]}
        c = LLMMind(r["url"], r["model"], api_key=key, temperature=r.get("temperature", mind.temperature),
                    top_p=mind.top_p, max_tokens=mind.max_tokens, answer_first=mind.answer_first,
                    answer_hold=mind.answer_hold)
        # Review of #230 (F2): one answer-hold and one plan lane across every client, as the world's own client keeps
        # them. A gate profile's template is not carried: a profile is for its own model only.
        c._hs, c._lane = mind._hs, mind._lane
        c.server = r.get("body")
        kinds = how.get("kinds") or [k for k in ROLE_KINDS[role] if not (role == "reading" and k in HEAR_KINDS)]
        for k in kinds:
            routes[k] = c
        rec["roles"][role] = {"model": r["model"], "kinds": sorted(kinds), **{k: v for k, v in how.items() if k != "kinds"}}
    mind.routes = routes
    return rec
