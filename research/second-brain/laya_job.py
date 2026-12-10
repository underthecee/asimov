"""The pod job: fine-tune Laya on train.jsonl, score eval.jsonl row by row, time it on CPU. Stops early and says why.
Usage (on the pod): python laya_job.py TRAIN EVAL OUT [--epochs 3] [--smoke]
Writes OUT/report.json, OUT/preds.jsonl (id, expected, choice, probabilities), OUT/zero_shot.json.
"""
import argparse, json, os, sys, time

ap = argparse.ArgumentParser()
ap.add_argument("train"); ap.add_argument("eval"); ap.add_argument("out")
ap.add_argument("--epochs", type=int, default=3); ap.add_argument("--smoke", action="store_true")
ap.add_argument("--base", default="convaiinnovations/laya"); ap.add_argument("--max-len", type=int, default=768)
ap.add_argument("--head-max-len", type=int, default=256)
a = ap.parse_args()
os.makedirs(a.out, exist_ok=True)
T0 = time.time()
def say(**k):
    print(json.dumps({"t": round(time.time() - T0), **k}), flush=True)

import torch, laya
from laya.train import TrainConfig, finetune, dry_run
say(step="versions", torch=torch.__version__, laya=getattr(laya, "__version__", "?"), cuda=torch.cuda.is_available(),
    gpu=torch.cuda.get_device_name(0) if torch.cuda.is_available() else None)

rows = [json.loads(l) for l in open(a.eval)]
train = a.train
if a.smoke:  # 64 rows, 1 epoch, 40 eval rows: proves every step before the real run
    train = os.path.join(a.out, "smoke-train.jsonl")
    with open(train, "w") as f:
        for i, l in enumerate(open(a.train)):
            if i < 64: f.write(l)
    rows = rows[:40]
cfg = TrainConfig(epochs=1 if a.smoke else a.epochs, micro_batch=8, grad_accum=2, max_len=a.max_len,
                  head_max_len=a.head_max_len, log_every=25)
d = dry_run(train, a.base, cfg)
say(step="dry_run", **{k: d[k] for k in ("rows_read", "valid_items", "train_items", "calibration_items", "optimizer_updates", "skipped")})
if d["valid_items"] < 0.98 * d["rows_read"]:
    say(step="abort", why="more than 2% of rows could not become items"); sys.exit(2)

def score(agent, rows, path=None):
    """Accuracy per question id (a dict), and the number of rows; every answer written to `path`."""
    ok, n = {}, 0; f = open(path, "w") if path else None
    for r in rows:
        res = agent.predict(r["state"], r["questions"], max_len=a.max_len, head_max_len=a.head_max_len)
        n += 1; line = {"id": r.get("id"), "expected": r["expected"], "answers": {}}
        for qid, want in r["expected"].items():
            ans = res["answers"][qid]
            ok[qid] = ok.get(qid, 0) + (ans.get("choice") == want)
            line["answers"][qid] = {"choice": ans.get("choice"), "probabilities": ans.get("probabilities"), "confidence": ans.get("confidence")}
        if f: f.write(json.dumps(line) + "\n")
    if f: f.close()
    return {q: v / max(n, 1) for q, v in ok.items()}, n

dev = "cuda" if torch.cuda.is_available() else "cpu"
base = laya.load(a.base, device=dev, vegaml=False)
t = time.time(); acc0, n0 = score(base, rows[:300])
json.dump({"accuracy": acc0, "n": n0}, open(os.path.join(a.out, "zero_shot.json"), "w"))
say(step="zero_shot", accuracy=acc0, n=n0, s=round(time.time() - t, 1))
del base; torch.cuda.empty_cache() if dev == "cuda" else None

t = time.time(); ck = os.path.join(a.out, "ckpt")
summary = finetune(train, a.base, ck, cfg, device="auto")
say(step="finetuned", s=round(time.time() - t, 1), epoch_loss=summary.get("epoch_loss"), temperature=summary.get("temperature"),
    train_items=summary.get("train_items"))
agent = laya.load(ck, device=dev, vegaml=False)
t = time.time(); acc, n = score(agent, rows, os.path.join(a.out, "preds.jsonl"))
gpu_ms = (time.time() - t) / max(n, 1) * 1e3
say(step="eval", accuracy=acc, n=n, ms_per_decision_gpu=round(gpu_ms, 1))
del agent
torch.set_num_threads(4)
cpu = laya.load(ck, device="cpu", vegaml=False)
score(cpu, rows[:3]); t = time.time(); _, nc = score(cpu, rows[3:33]); cpu_ms = (time.time() - t) / max(nc, 1) * 1e3
say(step="cpu", ms_per_decision_cpu_4_threads=round(cpu_ms, 1), n=nc)
json.dump({"zero_shot": {"accuracy": acc0, "n": n0}, "finetuned": {"accuracy": acc, "n": n}, "ms_gpu": gpu_ms, "ms_cpu_4_threads": cpu_ms,
           "config": {"epochs": cfg.epochs, "micro_batch": cfg.micro_batch, "grad_accum": cfg.grad_accum, "max_len": a.max_len,
                      "head_max_len": a.head_max_len, "loss": cfg.loss, "base": a.base},
           "summary": {k: summary.get(k) for k in ("train_items", "calibration_items", "skipped", "epoch_loss", "temperature")},
           "seconds": round(time.time() - T0)}, open(os.path.join(a.out, "report.json"), "w"), indent=1, default=str)
import shutil; shutil.rmtree(ck, ignore_errors=True)  # the checkpoint is 800 MB; the numbers are what comes back
say(step="done")
