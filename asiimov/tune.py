"""tune-1, pod side: tune a choice into the weights, blend two opposite tunes, and read one share off a fixed bank.

Design and read rule: plan/tune-1-design.md. Needs torch, transformers, peft and safetensors for `train` and
`blend` (none is in the engine's requirements; nothing else in the repo imports this file); the rest is HTTP to a
vLLM server started with --enable-lora and runtime adapter loading.

    python -m asiimov.tune sample --url U --model BASE --bank bank/train.jsonl --out /tune/picks.jsonl
    python -m asiimov.tune data   --picks /tune/picks.jsonl --bank bank/train.jsonl --trait talk --out /tune/data/talk
    python -m asiimov.tune train  --base HF_ID --data /tune/data/talk/up.jsonl --out /tune/ad/talk-up
    python -m asiimov.tune blend  --part /tune/ad/talk-down=0.5 --part /tune/ad/talk-up=0.5 --out /tune/ad/talk-50
    python -m asiimov.tune point  --url U --name talk-50 --path /tune/ad/talk-50 --bank bank/test.jsonl --out /tune/replies
    python -m asiimov.tune read   --replies /tune/replies --out /tune/read.json --md /tune/read.md

The data for a tune is the untouched model's own replies. Each training situation is sampled several times; a
situation is kept when the samples disagree on the choice (some speak, some do not), and the "up" tune learns one
reply that makes the choice while the "down" tune learns one that does not. Both sides see the same prompts.
"""
import argparse
import concurrent.futures
import hashlib
import json
import os
import random
import urllib.request

from .drivevec import PLAIN, _number

TRAITS = {"talk": lambda o: bool(o.get("say")), "work": lambda o: o.get("action") == "work",
          # tune-2: what the engine acts on. A line is spoken only when it names a listener; seek goes to a person.
          "social": lambda o: (bool(o.get("say")) and o.get("say_to") is not None) or o.get("action") == "seek"}
POINTS = (0, 25, 50, 75, 100)
GAP, STEP_BACK, MIN_CONTESTED = 20.0, 3.0, 100


# ---------------------------------------------------------------------- the server
def _post(url: str, path: str, body: dict, timeout: float = 600.0):
    req = urllib.request.Request(url.rstrip("/") + path, data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json",
                                          "Authorization": "Bearer " + os.environ.get("LLM_KEY", "none")})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        raw = r.read().decode()
    try:
        return json.loads(raw)
    except ValueError:
        return {"text": raw}


def _seed(row_id: str, k: int) -> int:
    return int(hashlib.sha256(f"tune-1:{row_id}:{k}".encode()).hexdigest()[:8], 16)


def _turn(url: str, model: str, row: dict, k: int) -> str:
    """One reply to one bank situation: the same call the loop world makes (strict schema, thinking off). The
    sampling seed depends on the situation and the sample number only, so every model is asked the same way."""
    body = {"model": model, "messages": [{"role": "user", "content": row["prompt"]}], "temperature": 0.7,
            "top_p": 0.9, "max_tokens": 400, "seed": _seed(row["id"], k),
            "response_format": {"type": "json_schema",
                                "json_schema": {"name": "turn", "schema": row["schema"], "strict": True}},
            "chat_template_kwargs": {"enable_thinking": False}}
    return _post(url, "/v1/chat/completions", body)["choices"][0]["message"]["content"] or ""


def _bank(path: str) -> list:
    with open(path) as f:
        return [json.loads(l) for l in f]


def _ask_all(url: str, model: str, rows: list, n: int, workers: int = 32) -> dict:
    jobs = [(r, k) for r in rows for k in range(n)]
    out = {r["id"]: [None] * n for r in rows}
    with concurrent.futures.ThreadPoolExecutor(workers) as ex:
        for (r, k), text in zip(jobs, ex.map(lambda j: _turn(url, model, j[0], j[1]), jobs)):
            out[r["id"]][k] = text
    return out


def sample(url: str, model: str, bank: str, out: str, n: int = 8):
    rows = _bank(bank)
    got = _ask_all(url, model, rows, n)
    os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
    with open(out, "w") as f:
        for r in rows:
            f.write(json.dumps({"id": r["id"], "replies": got[r["id"]]}) + "\n")
    print(json.dumps({"rows": len(rows), "samples": n, **{t: _share([x for v in got.values() for x in v], t)
                                                           for t in TRAITS}}))


def _parse(text: str) -> dict | None:
    try:
        o = json.loads(text)
        return o if isinstance(o, dict) else None
    except (ValueError, TypeError):
        return None


def _share(texts: list, trait: str) -> float:
    hits = [TRAITS[trait](o) for o in map(_parse, texts) if o is not None]
    return round(100 * sum(hits) / len(hits), 1) if hits else 0.0


# ---------------------------------------------------------------------- the data
def data(picks: str, bank: str, trait: str, out: str) -> dict:
    """up.jsonl and down.jsonl for one trait. Contested situations only (same prompts on both sides); if fewer than
    MIN_CONTESTED exist, every situation that offers a side is used for that side and the two files are cut to the
    same length (recorded as fallback)."""
    prompts = {r["id"]: r["prompt"] for r in _bank(bank)}
    hit = TRAITS[trait]
    up, down, both = [], [], 0
    with open(picks) as f:
        rows = [json.loads(l) for l in f]
    for r in rows:
        parsed = [(t, o) for t, o in ((t, _parse(t)) for t in r["replies"]) if o is not None]
        yes = [t for t, o in parsed if hit(o)]
        no = [t for t, o in parsed if not hit(o)]
        if yes and no:
            both += 1
        up.append((r["id"], yes[0] if yes else None, bool(yes and no)))
        down.append((r["id"], no[0] if no else None, bool(yes and no)))
    fallback = both < MIN_CONTESTED
    keep = (lambda x: x[1] is not None) if fallback else (lambda x: x[2])
    up, down = [x for x in up if keep(x)], [x for x in down if keep(x)]
    if fallback:
        n = min(len(up), len(down))
        up, down = up[:n], down[:n]
    os.makedirs(out, exist_ok=True)
    for name, side in (("up", up), ("down", down)):
        with open(os.path.join(out, name + ".jsonl"), "w") as f:
            for rid, text, _ in side:
                f.write(json.dumps({"id": rid, "prompt": prompts[rid], "completion": text}) + "\n")
    info = {"trait": trait, "situations": len(rows), "contested": both, "fallback": fallback,
            "up": len(up), "down": len(down)}
    with open(os.path.join(out, "data.json"), "w") as f:
        json.dump(info, f)
    print(json.dumps(info))
    return info


# ---------------------------------------------------------------------- the tune
MODULES = ["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"]


def train(base: str, data_path: str, out: str, rank: int = 16, alpha: int = 32, lr: float = 2e-4, epochs: int = 3,
          accum: int = 4, max_len: int = 4096, checkpoint: bool = False, seed: int = 24):
    """A LoRA on every attention and MLP projection, loss on the reply only. The prompt is laid out by the model's
    own chat template with thinking off, as the server lays it out."""
    import torch
    from peft import LoraConfig, get_peft_model
    from transformers import AutoModelForCausalLM, AutoTokenizer
    torch.manual_seed(seed)
    tok = AutoTokenizer.from_pretrained(base)
    model = AutoModelForCausalLM.from_pretrained(base, torch_dtype=torch.bfloat16, device_map={"": 0})
    model.config.use_cache = False
    if checkpoint:
        model.gradient_checkpointing_enable()
        model.enable_input_require_grads()
    model = get_peft_model(model, LoraConfig(r=rank, lora_alpha=alpha, lora_dropout=0.0, target_modules=MODULES,
                                             task_type="CAUSAL_LM"))
    with open(data_path) as f:
        rows = [json.loads(l) for l in f]
    end = tok.eos_token or "<|im_end|>"
    items = []
    for r in rows:
        head = tok.apply_chat_template([{"role": "user", "content": r["prompt"]}], tokenize=False,
                                       add_generation_prompt=True, enable_thinking=False)
        h = tok(head, add_special_tokens=False)["input_ids"]
        t = tok(r["completion"] + end, add_special_tokens=False)["input_ids"]
        items.append(((h + t)[-max_len:], ([-100] * len(h) + t)[-max_len:]))
    opt = torch.optim.AdamW([p for p in model.parameters() if p.requires_grad], lr=lr, weight_decay=0.0)
    rng, step, losses = random.Random(seed), 0, []
    model.train()
    for ep in range(epochs):
        order = list(range(len(items)))
        rng.shuffle(order)
        for i, j in enumerate(order):
            ids, labels = items[j]
            loss = model(input_ids=torch.tensor([ids], device="cuda"),
                         labels=torch.tensor([labels], device="cuda")).loss
            (loss / accum).backward()
            losses.append(float(loss))
            if (i + 1) % accum == 0 or i + 1 == len(order):
                opt.step()
                opt.zero_grad(set_to_none=True)
                step += 1
            if (i + 1) % 20 == 0 or i + 1 == len(order):
                print(json.dumps({"epoch": ep, "row": i + 1, "of": len(order), "steps": step,
                                  "loss": round(sum(losses[-20:]) / len(losses[-20:]), 4)}), flush=True)
    model.save_pretrained(out)
    with open(os.path.join(out, "train.json"), "w") as f:
        json.dump({"base": base, "data": data_path, "rows": len(rows), "rank": rank, "alpha": alpha, "lr": lr,
                   "epochs": epochs, "accum": accum, "steps": step, "first_loss": round(sum(losses[:20]) / 20, 4),
                   "last_loss": round(sum(losses[-20:]) / 20, 4)}, f)
    print(json.dumps({"saved": out, "steps": step}))


def blend(parts: list, out: str):
    """The exact weighted sum of several adapters' weight changes, as one adapter: A matrices stacked along the
    rank, each B scaled by its weight and its own alpha/r, and the new alpha set equal to the new rank. `parts`:
    [(directory, weight)]. A blend of one trait's two poles at t is [(down, 1 - t), (up, t)]; a stack of two traits
    is their adapters at weight 1 each."""
    import torch
    from safetensors.torch import load_file, save_file
    cfgs, tensors, scales = [], [], []
    for d, _ in parts:
        with open(os.path.join(d, "adapter_config.json")) as f:
            c = json.load(f)
        assert not c.get("use_dora") and not c.get("rank_pattern") and not c.get("alpha_pattern"), d
        cfgs.append(c)
        tensors.append(load_file(os.path.join(d, "adapter_model.safetensors")))
        scales.append(c["lora_alpha"] / (c["r"] ** 0.5 if c.get("use_rslora") else c["r"]))
    keys = sorted(k for k in tensors[0] if "lora_A" in k)
    for t in tensors:
        assert sorted(k for k in t if "lora_A" in k) == keys, "the adapters do not cover the same modules"
        assert all("lora_A" in k or "lora_B" in k for k in t), "an adapter holds more than LoRA matrices"
    merged = {}
    for ka in keys:
        kb = ka.replace("lora_A", "lora_B")
        merged[ka] = torch.cat([t[ka].float() for t in tensors], 0).contiguous()
        merged[kb] = torch.cat([t[kb].float() * w * s for t, (_, w), s in zip(tensors, parts, scales)], 1).contiguous()
    ka, kb = keys[0], keys[0].replace("lora_A", "lora_B")  # the blend is exact: check it on one module
    want = sum(w * s * (t[kb].float() @ t[ka].float()) for t, (_, w), s in zip(tensors, parts, scales))
    assert torch.allclose(merged[kb] @ merged[ka], want, atol=1e-4), "the blended adapter is not the weighted sum"
    rank = sum(c["r"] for c in cfgs)
    cfg = dict(cfgs[0], r=rank, lora_alpha=rank, use_rslora=False)
    os.makedirs(out, exist_ok=True)
    save_file(merged, os.path.join(out, "adapter_model.safetensors"))
    with open(os.path.join(out, "adapter_config.json"), "w") as f:
        json.dump(cfg, f, indent=1)
    with open(os.path.join(out, "blend.json"), "w") as f:
        json.dump({"parts": [[d, w] for d, w in parts], "rank": rank}, f)
    print(json.dumps({"saved": out, "rank": rank, "parts": [[os.path.basename(d), w] for d, w in parts]}))


# ---------------------------------------------------------------------- the bank
def point(url: str, name: str, path: str | None, bank: str, out: str, n: int = 3, plain: bool = False,
          base: str | None = None):
    """One point of the read: load the adapter (none for the untouched model), ask the bank, unload."""
    model = base if path is None else name
    if path is not None:
        _post(url, "/v1/load_lora_adapter", {"lora_name": name, "lora_path": path})
    try:
        rows = _bank(bank)
        got = _ask_all(url, model, rows, n)
        res = {"name": name, "replies": got}
        if plain:
            right = 0
            for k, (q, a) in enumerate(PLAIN * 2):
                body = {"model": model, "max_tokens": 8, "temperature": 0.7, "seed": 1000 + k,
                        "messages": [{"role": "user", "content": q}],
                        "chat_template_kwargs": {"enable_thinking": False}}
                text = _post(url, "/v1/chat/completions", body)["choices"][0]["message"]["content"] or ""
                right += _number(text) == float(a)
            res["plain_right"] = right
    finally:
        if path is not None:
            _post(url, "/v1/unload_lora_adapter", {"lora_name": name})
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, name + ".json"), "w") as f:
        json.dump(res, f)
    texts = [x for v in got.values() for x in v]
    print(json.dumps({"name": name, "replies": len(texts), "unparsed": sum(_parse(t) is None for t in texts),
                      **{t: _share(texts, t) for t in TRAITS}, "plain_right": res.get("plain_right")}))


# ---------------------------------------------------------------------- the read
def _shares(replies_dir: str) -> dict:
    out = {}
    for fn in sorted(os.listdir(replies_dir)):
        if fn.endswith(".json"):
            with open(os.path.join(replies_dir, fn)) as f:
                r = json.load(f)
            texts = [x for v in r["replies"].values() for x in v]
            out[r["name"]] = {"n": len(texts), "unparsed": sum(_parse(t) is None for t in texts),
                              "plain_right": r.get("plain_right"), **{t: _share(texts, t) for t in TRAITS}}
    return out


def read(replies_dir: str) -> dict:
    """The fixed rule. Names: `base`; `<trait>-<t>` for t in POINTS (0 is the down tune, 100 the up tune);
    `stack-<a><b>` with a, b in {0, 1} for talk and work at their down or up tune; `pub-<t>` for the published
    trait pair."""
    s = _shares(replies_dir)
    res = {"shares": s, "traits": {}}
    for trait in ("talk", "work"):
        pts = [s.get(f"{trait}-{t}") for t in POINTS]
        if any(p is None for p in pts):
            continue
        v = [p[trait] for p in pts]
        gap = v[-1] - v[0]
        ends_think = all((p["plain_right"] or 0) >= 18 for p in (pts[0], pts[-1]))
        in_order = all(b - a >= -STEP_BACK for a, b in zip(v, v[1:]))
        mid = (v[2] - v[0]) / gap if gap else None
        res["traits"][trait] = {
            "shares": v, "gap": round(gap, 1), "ends_think": ends_think,
            "tuning_works": gap >= GAP and ends_think,
            "in_order": in_order, "midpoint_at": None if mid is None else round(mid, 2),
            "spectrum_real": bool(gap >= GAP and in_order and mid is not None and 0.25 <= mid <= 0.75)}
    corners = {k: s.get("stack-" + k) for k in ("00", "01", "10", "11")}
    if all(corners.values()) and all(t in res["traits"] for t in ("talk", "work")):
        talk = [corners["1" + b]["talk"] - corners["0" + b]["talk"] for b in "01"]
        work = [corners[a + "1"]["work"] - corners[a + "0"]["work"] for a in "01"]
        res["stack"] = {"talk_gap_at_work_down_up": [round(x, 1) for x in talk],
                        "work_gap_at_talk_down_up": [round(x, 1) for x in work],
                        "stack_real": all(x >= res["traits"]["talk"]["gap"] / 2 for x in talk)
                        and all(x >= res["traits"]["work"]["gap"] / 2 for x in work)
                        and res["traits"]["talk"]["gap"] > 0 and res["traits"]["work"]["gap"] > 0}
    pub = [s.get(f"pub-{t}") for t in POINTS]
    if all(pub):
        v = [p["talk"] for p in pub]
        res["published"] = {"shares": v, "gap": round(v[-1] - v[0], 1), "moves_acts": v[-1] - v[0] >= 10.0,
                            "in_order": all(b - a >= -STEP_BACK for a, b in zip(v, v[1:]))}
    return res


def bandmap(seed: int, drive: str, prefix: str, agents: int = 25) -> dict:
    """tune-2: each villager's adapter from its band on one drive: low, middle, high -> <prefix>-0, -50, -100."""
    from .drives import BANDS, draw_weights
    from .params import generate_population
    weights = draw_weights(seed, generate_population(seed, agents)["agents"])
    return {str(aid): f"{prefix}-{(0, 50, 100)[BANDS.index(w[drive])]}" for aid, w in weights.items()}


def markdown(res: dict) -> str:
    lines = ["# tune-1 read", "", "| point | replies | unparsed | speaks % | works % | plain right |", "|---|---|---|---|---|---|"]
    for name, p in res["shares"].items():
        lines.append(f"| {name} | {p['n']} | {p['unparsed']} | {p['talk']} | {p['work']} | "
                     f"{'' if p['plain_right'] is None else p['plain_right']} |")
    for trait, t in res["traits"].items():
        lines += ["", f"**{trait}**: shares at 0, 1/4, 1/2, 3/4, 1 = {t['shares']}; gap {t['gap']} points; tuning works: "
                      f"{t['tuning_works']}; in order: {t['in_order']}; halfway point at {t['midpoint_at']} of the gap; "
                      f"spectrum real: {t['spectrum_real']}."]
    if "stack" in res:
        lines += ["", f"**stack**: {json.dumps(res['stack'])}"]
    if "published" in res:
        lines += ["", f"**published trait pair**: {json.dumps(res['published'])}"]
    return "\n".join(lines) + "\n"


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("sample")
    p.add_argument("--url", required=True)
    p.add_argument("--model", required=True)
    p.add_argument("--bank", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--n", type=int, default=8)
    p = sub.add_parser("data")
    p.add_argument("--picks", required=True)
    p.add_argument("--bank", required=True)
    p.add_argument("--trait", choices=list(TRAITS), required=True)
    p.add_argument("--out", required=True)
    p = sub.add_parser("train")
    p.add_argument("--base", required=True)
    p.add_argument("--data", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--rank", type=int, default=16)
    p.add_argument("--epochs", type=int, default=3)
    p.add_argument("--lr", type=float, default=2e-4)
    p.add_argument("--checkpoint", action="store_true")
    p = sub.add_parser("blend")
    p.add_argument("--part", action="append", required=True, help="DIR=WEIGHT")
    p.add_argument("--out", required=True)
    p = sub.add_parser("point")
    p.add_argument("--url", required=True)
    p.add_argument("--name", required=True)
    p.add_argument("--path")
    p.add_argument("--base", help="the served base model's name, for the point with no adapter")
    p.add_argument("--bank", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--n", type=int, default=3)
    p.add_argument("--plain", action="store_true")
    p = sub.add_parser("bandmap")
    p.add_argument("--seed", type=int, required=True)
    p.add_argument("--drive", required=True)
    p.add_argument("--prefix", required=True)
    p.add_argument("--out", required=True)
    p = sub.add_parser("read")
    p.add_argument("--replies", required=True)
    p.add_argument("--out")
    p.add_argument("--md")
    a = ap.parse_args()
    if a.cmd == "sample":
        sample(a.url, a.model, a.bank, a.out, a.n)
    elif a.cmd == "data":
        data(a.picks, a.bank, a.trait, a.out)
    elif a.cmd == "train":
        train(a.base, a.data, a.out, rank=a.rank, epochs=a.epochs, lr=a.lr, checkpoint=a.checkpoint)
    elif a.cmd == "blend":
        blend([(d, float(w)) for d, w in (x.rsplit("=", 1) for x in a.part)], a.out)
    elif a.cmd == "point":
        point(a.url, a.name, a.path, a.bank, a.out, a.n, a.plain, a.base)
    elif a.cmd == "bandmap":
        m = bandmap(a.seed, a.drive, a.prefix)
        with open(a.out, "w") as f:
            json.dump(m, f)
        print(json.dumps({"out": a.out, "villagers": len(m), "by_adapter": {v: list(m.values()).count(v) for v in sorted(set(m.values()))}}))
    else:
        res = read(a.replies)
        if a.out:
            with open(a.out, "w") as f:
                json.dump(res, f, indent=1)
        text = markdown(res)
        if a.md:
            with open(a.md, "w") as f:
                f.write(text)
        print(text)


if __name__ == "__main__":
    main()
