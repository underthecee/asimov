"""Start the Laya fine-tune pod: a PyTorch image with the job agent and the TTL switch, no model server.
Reuses scripts/runpod_pod.py (API call, TTL, job agent, pod record), so list / down and scripts/podjob.py work on it.

    PYTHONPATH=scripts python3 research/second-brain/laya_pod.py --cap 0.95

The TTL is set from an upper price for the card so TTL x price stays under --cap; a pod placed above that price is
terminated at once. The job itself is research/second-brain/laya_job.py, shipped with scripts/podjob.py.
"""
import argparse, json, os, secrets, sys, time

import runpod_pod as rp

IMAGE = "pytorch/pytorch:2.14.1-cuda12.6-cudnn9-runtime"
CARDS = {"NVIDIA GeForce RTX 4090": 0.90, "NVIDIA RTX A5000": 0.45, "NVIDIA RTX A6000": 0.80, "NVIDIA A40": 0.60,
         "NVIDIA L4": 0.60}  # upper $/h


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cap", type=float, required=True, help="dollars: TTL x price stays under this")
    ap.add_argument("--max-ttl", type=float, default=1.5)
    ap.add_argument("--name", default="laya-ft")
    a = ap.parse_args()
    key = secrets.token_urlsafe(24)
    pod, tried = None, []
    for gpu, price in CARDS.items():
        ttl = min(a.max_ttl, int(a.cap / price * 20) / 20)  # hours, rounded down to 3 minutes
        expires = int(time.time() + ttl * 3600)
        cmd = rp.ttl_cmd(expires) + rp.agent_cmd(key, "none") + "sleep infinity"
        body = {"name": f"{rp.NAME_PREFIX}{a.name}", "image": IMAGE, "cloud": "SECURE", "disk": 30,
                "ports": [f"{rp.AGENT_PORT}/http"], "entrypoint": ["bash", "-c"], "cmd": [cmd],
                "env": {"HF_HUB_ENABLE_HF_TRANSFER": "0", "USE_TF": "0"},
                "gpu": {"id": gpu, "count": 1, "minCudaVersion": "12.6"}}
        try:
            pod = rp.call("POST", "/pods", body)
            break
        except rp.RunPodError as e:
            if e.code in (401, 403):
                raise
            tried.append(f"{gpu}: {str(e)[:200]}")
            print(tried[-1], file=sys.stderr)
    if pod is None:
        sys.exit("no GPU type could be placed:\n" + "\n".join(tried))
    cost = pod.get("cost")
    os.makedirs(rp.POD_DIR, exist_ok=True)
    rec = {"id": pod["id"], "model": "none", "api_key": key, "created": time.time(),
           "url": f"https://{pod['id']}-8000.proxy.runpod.net",
           "jobs_url": f"https://{pod['id']}-{rp.AGENT_PORT}.proxy.runpod.net", "cost_per_hr": cost,
           "gpu": (pod.get("gpu") or {}).get("id") or gpu, "expires": expires, "ttl_hours": ttl, "image": IMAGE}
    with open(os.path.join(rp.POD_DIR, f"{pod['id']}.json"), "w") as f:
        json.dump(rec, f, indent=2)
    print(json.dumps({k: v for k, v in rec.items() if k != "api_key"}, indent=2))
    if cost is not None and float(cost) * ttl > a.cap:
        rp.call("DELETE", f"/pods/{pod['id']}")
        sys.exit(f"placed at ${cost}/h, which with a TTL of {ttl} h passes the cap of ${a.cap}: terminated at once")


if __name__ == "__main__":
    main()
