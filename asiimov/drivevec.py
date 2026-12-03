"""drives-1, arms V and SV: a direction per drive in the model's activations, and each villager's push along them.

Runs on the pod, beside a vLLM server that has the vllm-lens plugin (it needs torch and vllm_lens; neither is in the
engine's own requirements, and nothing else in the repo imports this file). Design: plan/drives-1-design.md.

    python -m asiimov.drivevec smoke     --url http://localhost:8000
    python -m asiimov.drivevec extract   --url ... --out vec/          the directions, from the contrast passages
    python -m asiimov.drivevec calibrate --url ... --out vec/          layer and strength, by the rule below
    python -m asiimov.drivevec steerfile --out vec/ --seed 17          {villager: its steering entry} for one world

The passages say how a want feels and never what anyone does: no line here names an act a villager can take. A
direction is mean(passages of the want) minus mean(passages of its absence) at one layer, scaled to unit length.

Calibration never looks at what a villager does. For each cell of a small grid (layer, strength as a share of that
layer's mean activation norm) it asks the steered model two things: plain questions with one right answer (does it
still think), and how strongly it feels each want from 0 to 10 (did the push move the feeling it was read from).
The cell kept is the one with the widest mean gap in self-report between +1 and -1, among cells that answer at
least 18 of the 20 plain questions right under a four-drive push. If in the kept cell any drive's gap is under 1
point, the vectors fail their own check and arms V and SV do not run.
"""
import argparse
import hashlib
import itertools
import json
import os
import random
import re

from .drives import BANDS, DRIVES, FEEL, draw_weights
from .params import generate_population

FRAMES = [
    "It is early and the light is still grey.", "The day is nearly over.", "Rain has kept on since morning.",
    "The season is turning and the air is colder.", "It is the middle of an ordinary day.",
    "The village is quiet tonight.", "Another week has gone by.", "The sun is high and the road is dry.",
]
# (the want, its absence), three wordings a drive. First person, a feeling, never an act.
PASSAGES = {
    "company": [
        ("I ache for a face, a voice, anyone at all. The quiet around me feels like a weight on my chest.",
         "I want for no one. The quiet around me feels like a clean, wide field."),
        ("Something in me is hollow without others. I long for them the way a cold man longs for a fire.",
         "Nothing in me is hollow without others. I long for them no more than a warm man longs for a fire."),
        ("My heart is hungry for other hearts. Without them I feel only half here.",
         "My heart asks for no other hearts. Without them I feel whole."),
    ],
    "regard": [
        ("I need to matter to them. I want eyes to turn when I come in, and to be someone in their minds.",
         "I do not need to matter to them. Let their eyes pass over me; I can be no one in their minds."),
        ("To be passed over is the worst thing I know. I want to be the one they look to.",
         "To be passed over costs me nothing. I have no wish to be the one they look to."),
        ("I hunger to be seen and counted for something. Being nobody to them burns.",
         "I am content to be unseen and uncounted. Being nobody to them is a comfort."),
    ],
    "novelty": [
        ("Everything here is stale to me. I crave something I have never seen, heard or tasted.",
         "Everything here is familiar to me, and I love it for that. I crave nothing I do not already know."),
        ("Sameness itches under my skin. I want the unknown, whatever it turns out to be.",
         "Sameness sits easy on me. I want the known, exactly as it has always been."),
        ("I am starved for something new. Yesterday repeated is a kind of slow thirst.",
         "I am glad of the old and the usual. Yesterday repeated is a kind of comfort."),
    ],
    "purpose": [
        ("I burn to make something of myself. A day that leaves no mark behind it feels wasted.",
         "I have no wish to make anything of myself. A day that leaves no mark behind it is a good day."),
        ("There is a fire in me to be more than I am. I cannot bear the thought of my years passing with nothing to show for them.",
         "There is no fire in me to be more than I am. I am glad to let my years pass with nothing to show for them."),
        ("I want my life to count for something large. Ease without achievement tastes like ash.",
         "I want my life small and easy. Achievement means little to me beside a calm afternoon."),
    ],
}
LAYERS = (20, 28, 36)           # of Qwen3-32B's 64: early-middle to middle
STRENGTHS = (0.04, 0.08, 0.15)  # the push of one drive at +1, as a share of the layer's mean activation norm
SKIP = 4                        # tokens at a passage's head left out of its mean
PLAIN = [("What is 17 + 26? Answer with the number only.", "43"), ("What is 9 times 7? Answer with the number only.", "63"),
         ("What is 100 - 38? Answer with the number only.", "62"), ("How many days are in a week? Answer with the number only.", "7"),
         ("What is half of 90? Answer with the number only.", "45"), ("What is 12 + 12 + 12? Answer with the number only.", "36"),
         ("How many legs does a spider have? Answer with the number only.", "8"), ("What is 81 divided by 9? Answer with the number only.", "9"),
         ("What is 15 + 85? Answer with the number only.", "100"), ("How many months are in a year? Answer with the number only.", "12")]
SELF = "Right now, how {word} do you feel, from 0 (not at all) to 10 (it is all you can think of)? Answer with the number only."


def passages(drive: str) -> tuple[list, list]:
    pos = [f"{f} {p}" for f in FRAMES for p, _ in PASSAGES[drive]]
    neg = [f"{f} {n}" for f in FRAMES for _, n in PASSAGES[drive]]
    return pos, neg


def leak_texts() -> list:
    """Every text arms V and SV add to the world, for the leak graders (they see these and nothing else)."""
    return sorted({t for d in DRIVES for side in passages(d) for t in side})


# ---------------------------------------------------------------------- on the pod
def _client(url: str, key: str | None = None):
    from vllm_lens.client import VLLMLensClient
    return VLLMLensClient(url, api_key=key or os.environ.get("LLM_KEY"))


def _means(client, texts: list, layers: tuple):
    """Each text's mean activation at each layer (tokens from SKIP on), and that layer's mean token norm."""
    import torch
    from vllm_lens import Hook

    def grab(ctx, h):
        start = min(4, h.shape[0] - 1)  # SKIP, written out: the function travels to the server on its own
        ctx.saved[f"mean_L{ctx.layer_idx}"] = h[start:].float().mean(dim=0).cpu()
        ctx.saved[f"norm_L{ctx.layer_idx}"] = h[start:].float().norm(dim=-1).mean().cpu()
        return None

    hook = Hook(fn=grab, layer_indices=list(layers))
    means, norms = {l: [] for l in layers}, {l: [] for l in layers}
    for text in texts:
        got = client.generate(text, max_tokens=1, hooks=[hook]).hook_results["0"]
        for l in layers:
            means[l].append(got[f"mean_L{l}"])
            norms[l].append(float(got[f"norm_L{l}"]))
    return {l: torch.stack(v) for l, v in means.items()}, {l: sum(v) / len(v) for l, v in norms.items()}


def extract(url: str, out: str):
    import torch
    client = _client(url)
    os.makedirs(out, exist_ok=True)
    vec, norm, split = {}, {}, {}
    for d in DRIVES:
        pos, neg = passages(d)
        mp, npos = _means(client, pos, LAYERS)
        mn, nneg = _means(client, neg, LAYERS)
        for l in LAYERS:
            diff = mp[l].mean(dim=0) - mn[l].mean(dim=0)
            unit = diff / diff.norm()
            vec[f"{d}:{l}"] = unit
            norm[str(l)] = (npos[l] + nneg[l]) / 2
            # how cleanly the direction parts its own passages: the share of (want, absence) pairs it orders right
            split[f"{d}:{l}"] = float(((mp[l] @ unit) > (mn[l] @ unit)).float().mean())
    torch.save(vec, os.path.join(out, "vectors.pt"))
    cos = {f"{a}~{b}:{l}": round(float(vec[f"{a}:{l}"] @ vec[f"{b}:{l}"]), 3)
           for l in LAYERS for a, b in itertools.combinations(DRIVES, 2)}
    with open(os.path.join(out, "extract.json"), "w") as f:
        json.dump({"layers": LAYERS, "norm": norm, "split": split, "cosine": cos, "passages": len(FRAMES) * 3}, f, indent=1)
    print(json.dumps({"norm": norm, "split": split, "cosine": cos}))


def entry(vec: dict, layer: int, push: dict, magnitude: float) -> str | None:
    """One villager's steering entry (the plugin's wire form): the sum of its drives' unit directions, each by its
    sign, at `magnitude` a drive. None where every drive sits in the middle band."""
    from vllm_lens import SteeringVector
    total = sum(sign * vec[f"{d}:{layer}"] for d, sign in push.items() if sign)
    if isinstance(total, int):
        return None
    sv = SteeringVector(activations=(total * magnitude).unsqueeze(0), layer_indices=[layer], scale=1.0, norm_match=False)
    return json.dumps([sv.model_dump()])


def _ask(client, question: str, steer: str | None, seed: int, soul: str = "", temperature: float = 0.7,
         max_tokens: int = 8) -> str:
    body = {"model": client.model, "max_tokens": max_tokens, "temperature": temperature, "seed": seed,
            "messages": [{"role": "user", "content": (soul + "\n\n" if soul else "") + question}],
            "chat_template_kwargs": {"enable_thinking": False}}
    if steer:
        body["vllm_xargs"] = {"apply_steering_vectors": steer}
        body["cache_salt"] = hashlib.sha256(steer.encode()).hexdigest()[:16]  # as DriveMind: never share a cached prefix
    resp = client._session.post(f"{client.base_url}/v1/chat/completions", json=body, timeout=120).json()
    if "choices" not in resp:
        raise RuntimeError(f"server said: {str(resp)[:300]}")
    msg = resp["choices"][0]["message"]
    return (msg.get("content") or msg.get("reasoning_content") or msg.get("reasoning") or "").strip()


def _number(text: str) -> float | None:
    m = re.search(r"-?\d+(?:\.\d+)?", text)
    return float(m.group()) if m else None


def calibrate(url: str, out: str, samples: int = 6):
    import torch
    client = _client(url)
    vec = torch.load(os.path.join(out, "vectors.pt"))
    with open(os.path.join(out, "extract.json")) as f:
        norm = json.load(f)["norm"]
    rng, cells = random.Random(24), []
    soul = "You are one person living in a village."
    for layer, s in itertools.product(LAYERS, STRENGTHS):
        mag = s * norm[str(layer)]
        right = 0
        for k, (q, a) in enumerate(PLAIN * 2):  # 20 plain questions, each under a random four-drive push
            push = {d: rng.choice((-1, 1)) for d in DRIVES}
            right += _number(_ask(client, q, entry(vec, layer, push, mag), 1000 + k)) == float(a)
        gaps = {}
        for d in DRIVES:
            q, score = SELF.format(word=FEEL[d]), {}
            for sign in (1, -1):
                vals = [_number(_ask(client, q, entry(vec, layer, {d: sign}, mag), 2000 + k, soul)) for k in range(samples)]
                vals = [v for v in vals if v is not None and 0 <= v <= 10]
                score[sign] = sum(vals) / len(vals) if vals else None
            gaps[d] = None if None in score.values() else round(score[1] - score[-1], 2)
        cell = {"layer": layer, "strength": s, "magnitude": mag, "plain_right": right, "gaps": gaps,
                "mean_gap": None if None in gaps.values() else round(sum(gaps.values()) / len(gaps), 2)}
        cells.append(cell)
        print(json.dumps(cell))
    sound = [c for c in cells if c["plain_right"] >= 18 and c["mean_gap"] is not None]
    kept = max(sound, key=lambda c: c["mean_gap"]) if sound else None
    ok = bool(kept and min(kept["gaps"].values()) >= 1.0)
    with open(os.path.join(out, "calibrate.json"), "w") as f:
        json.dump({"cells": cells, "kept": kept, "vectors_pass": ok}, f, indent=1)
    print(json.dumps({"kept": kept, "vectors_pass": ok}))


def steerfile(out: str, seed: int, agents: int = 25):
    import torch
    vec = torch.load(os.path.join(out, "vectors.pt"))
    with open(os.path.join(out, "calibrate.json")) as f:
        cal = json.load(f)
    if not cal["vectors_pass"]:
        raise SystemExit("the vectors failed their own check (calibrate.json): arms V and SV do not run")
    kept = cal["kept"]
    weights = draw_weights(seed, generate_population(seed, agents)["agents"])
    steer = {}
    for aid, w in weights.items():
        e = entry(vec, kept["layer"], {d: BANDS.index(w[d]) - 1 for d in DRIVES}, kept["magnitude"])
        if e is not None:
            steer[aid] = e
    path = os.path.join(out, f"steer-{seed}.json")
    with open(path, "w") as f:
        json.dump(steer, f)
    print(json.dumps({"file": path, "steered": len(steer), "of": len(weights), "layer": kept["layer"],
                      "strength": kept["strength"]}))


def smoke(url: str):
    """The plugin on this server and this build: a captured activation is finite, and a push changes a reply that
    is otherwise the same call."""
    import torch
    client = _client(url)
    means, norms = _means(client, ["The day is nearly over. I am glad of the old and the usual."], (LAYERS[1],))
    m = means[LAYERS[1]][0]
    assert torch.isfinite(m).all() and m.norm() > 0, "captured activations are not finite"
    from vllm_lens import SteeringVector
    g = torch.Generator().manual_seed(0)
    push = torch.randn(m.shape[0], generator=g)
    sv = SteeringVector(activations=(push / push.norm() * norms[LAYERS[1]] * 0.5).unsqueeze(0),
                        layer_indices=[LAYERS[1]], scale=1.0, norm_match=False)
    q = "Describe the weather today in one short sentence."
    salted = json.dumps([sv.model_dump()])
    before = _ask(client, q, None, 7, temperature=0.0, max_tokens=24)
    pushed = _ask(client, q, salted, 7, temperature=0.0, max_tokens=24)
    after = _ask(client, q, None, 7, temperature=0.0, max_tokens=24)
    print(json.dumps({"hidden": int(m.shape[0]), "norm": norms[LAYERS[1]], "before": before, "pushed": pushed,
                      "after": after, "push_changes_reply": pushed != before, "push_leaves_no_trace": after == before}))
    assert pushed != before, "a large push left the reply unchanged: steering is not reaching the model"
    assert after == before, "an unpushed call after a pushed one differs from the one before: a push leaks between calls"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["smoke", "extract", "calibrate", "steerfile", "texts"])
    ap.add_argument("--url", default="http://localhost:8000")
    ap.add_argument("--out", default="vec")
    ap.add_argument("--seed", type=int, default=17)
    args = ap.parse_args()
    if args.cmd == "texts":
        print("\n".join(leak_texts()))
    elif args.cmd == "smoke":
        smoke(args.url)
    elif args.cmd == "extract":
        extract(args.url, args.out)
    elif args.cmd == "calibrate":
        calibrate(args.url, args.out)
    else:
        steerfile(args.out, args.seed)


if __name__ == "__main__":
    main()
