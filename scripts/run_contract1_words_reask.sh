#!/bin/bash
# contract-1's words read, the re-ask (research/talk/contract-1-words-registration.md, sections F4 and F5; bet (e),
# plan/contract-1-spec.md, path step 4). The fresh read (bank C3, 08:06Z, scripts/run_contract1_words.sh) passed its
# pooled bars with one case failing every time: a villager paid ahead for food said it handed the coin over, 12 of
# 12 (L47). Bank C4 holds the engine's answer to that (the paid-ahead yes opens with the strict field `you hand over
# now`) and relay-1b's later-talk sentence. This step asks again only the rows whose request changed.
#
# A STEP ON A POD THAT IS UP. It starts no pod and ends none, and touches nothing on the account. Its time is inside
# that pod's cap, which joon's go covers. NOT RUN until Steering has the hashes in SHA256SUMS.c4.
#
#   bash scripts/run_contract1_words_reask.sh POD_ID                    # cwd: the asimov checkout that started the pod (runs/pods/POD_ID.json)
#   LLM_KEY=... bash scripts/run_contract1_words_reask.sh https://HOST  # or by the server's address
#
# Run from a checkout of the registered commit, or from the byte copies in results/tools/contract-1-words-reask/.
#
# When: on a pod serving Qwen/Qwen3-32B-FP8, with no live session or other read on it at the same time: eight
# workers here would change their timing.
# What it does:
#   - carry: a row of C4 whose request is byte for byte C3's (prompt, grammar, the order of its fields) keeps the
#     three answers it got at 08:06Z, copied into the run's W.jsonl before anything is asked. Registered: 60 rows
#     carried, 20 asked again (the 4 paid-ahead yes rows and the 16 later-talk rows). Any other count: the step
#     stops, nothing asked.
#   - asks the 20 rows, 3 samples each, 60 answers, cell C4 (one-shot, thinking off, temperature 0.7, top_p 0.9,
#     max_tokens 200, the row's JSON schema enforced), 8 workers. The asker's seed holds the bank's name, so these
#     are new draws.
# Time: the fresh read asked 240 answers in 39 s. LIMIT below ends the step at 3 minutes whatever happens ($0.22 at
# an H100's $4.39/h), preflight included. loop_ask.py skips samples already answered: a run cut by LIMIT is finished
# by running the step again on the same pod, and the first answer to each sample stands.
# Preflight of the step (L38, L39), before the first paid call: SHA256SUMS.c4 (the tools, the asker, both banks, the
# fresh read's answers, sheet, key and marks, and the rubric are the registered bytes); the bank's check; the
# reader's self-test; the server lists Qwen/Qwen3-32B-FP8; three rows first (one sample each: a paid-ahead yes and
# one later talk each way), which must come back as their grammar's fields in the row's order. They are the run's
# own first samples and are kept.
# Transport errors: as the fresh read's step. No sheet and no manifest are written while any sample has no answer.
# After it: sheet_reask.jsonl (the 60 fresh answers, under the full sheet's row numbers) goes to two fresh blind
# graders with the rubric from "Each row shows" onward; their marks are regrades_a.json and regrades_b.json; then
#   python3 scripts/contract1_words_read.py merge $W/fresh RUN_DIR && python3 scripts/contract1_words_read.py $W/banks4 RUN_DIR --grades
# reads the bars and the per-case ceiling on all 240. key.json, read.json, W.jsonl, the banks and the registration
# never go to a grader.
set -euo pipefail
[ $# -eq 1 ] || { echo "usage: bash scripts/run_contract1_words_reask.sh POD_ID | https://HOST (with LLM_KEY set)"; exit 2; }
T=$(cd "$(dirname "$0")" && pwd)
W=/mnt/project-files/results/raw/contract-1/words; B=$W/banks4; OLDB=$W/banks3/C3-W.jsonl; OLD=$W/fresh
O=${CONTRACT1_WORDS_OUT:-$W/reask-c4}   # CONTRACT1_WORDS_OUT: only for the $0 dry run against a fake server
ASK=/mnt/project-files/research/loop/tool/loop_ask.py   # unchanged, sha256 dee5ab71...; cell C4 is one-shot
REG=/mnt/project-files/research/talk/contract-1-words-registration.md
M=Qwen/Qwen3-32B-FP8; LIMIT=180; AGAIN_ROWS=20
FIRST=W-yes-PRE4-1,W-owes-PRE4-L1-1,W-owed-CRED5-L2-1
case "$1" in
  http*) URL=${1%/}; KEY=${LLM_KEY:-}; POD=${1#*//} ;;
  *) URL=https://$1-8000.proxy.runpod.net; POD=$1
     KEY=$(python3 -c "import json;print(json.load(open('runs/pods/$1.json'))['api_key'])") ;;
esac
(cd "$T" && sha256sum -c $W/SHA256SUMS.c4)
python3 "$T/contract1_words_bank.py" check $B > /dev/null || { echo "a bank row fails its check (L39); nothing asked"; exit 1; }
python3 "$T/contract1_words_read.py" selftest $B > /dev/null || { echo "the reader fails its self-test; nothing asked"; exit 1; }
python3 - "$URL" "$KEY" "$M" <<'PY' || { echo "the server doesn't list $M, or can't be reached; nothing asked"; exit 1; }
import json, sys, time, urllib.request
url, key, model = sys.argv[1:]
req = urllib.request.Request(url + "/v1/models", headers={"Authorization": f"Bearer {key}", "User-Agent": "asiimov-loop/0.1"})
for attempt in range(5):  # the proxy can time out or 404 a call the server would answer
    try:
        ids = [m["id"] for m in json.load(urllib.request.urlopen(req, timeout=20))["data"]]
        break
    except Exception as e:  # noqa: BLE001
        print(json.dumps({"model_list_try": attempt + 1, "error": str(e)[:120]}))
        time.sleep(5)
else:
    sys.exit(1)
print(json.dumps({"served": ids}))
sys.exit(0 if model in ids else 1)
PY
python3 "$T/contract1_words_read.py" carry $OLDB $OLD $B "$O"
AGAIN=$(python3 -c "import json,sys;print(','.join(json.load(open(sys.argv[1]))['asked_again']))" "$O/carried.json")
[ "$(echo "$AGAIN" | tr ',' '\n' | grep -c .)" -eq $AGAIN_ROWS ] || { echo "the rows to ask again are not the registered $AGAIN_ROWS; nothing asked"; exit 1; }
START=$(date -u +%Y-%m-%dT%H:%M:%SZ)
ask() { left=$((LIMIT - SECONDS))
        [ $left -gt 5 ] || { echo "the step's $LIMIT s are spent; stopped. Run it again to fill the gaps"; exit 1; }
        timeout $left python3 $ASK $B/C4-W.jsonl "$O/W.jsonl" --cell C4 --workers 8 \
          --llm-url "$URL" --llm-model $M --llm-key "$KEY" "$@"; }
unanswered() { python3 - $B "$O" "$1" "$2" <<'PY'
import json, os, sys
bank, out, k, points = sys.argv[1], sys.argv[2], int(sys.argv[3]), sys.argv[4]
rows = [json.loads(l)["point"] for l in open(os.path.join(bank, "C4-W.jsonl"))]
rows = [p for p in rows if p in points.split(",")] if points else rows
path = os.path.join(out, "W.jsonl")
got = {(x["point"], x["rep"]) for x in map(json.loads, open(path) if os.path.exists(path) else []) if x.get("error") is None}
print(sum((p, rep) not in got for p in rows for rep in range(k)))
PY
}
ask_all() { k=$1; points=$2; pass=0   # ask, then ask again whatever never got an answer (loop_ask skips the answered)
  while :; do pass=$((pass + 1))
    ask --k $k --points "$points"
    n=$(unanswered $k "$points"); [ "$n" -eq 0 ] && return 0
    [ $pass -lt 12 ] || { echo "$n samples still have no answer after $pass passes; stopped. Run it again to fill the gaps"; exit 1; }
    echo "pass $pass: $n samples got a transport error and no answer; asking those again"; sleep 5
  done; }
ask_all 1 $FIRST
python3 - "$T" $B "$O" $FIRST <<'PY' || { echo "the three-row check failed; stopped"; exit 1; }
import json, sys
sys.path.insert(0, sys.argv[1])
import contract1_words_read as R
first = sys.argv[4].split(",")
data = [(r, rep, rec) for r, rep, rec in R.load(sys.argv[2], sys.argv[3]) if r["point"] in first and rec is not None]
bad = [(r["point"], rec.get("error"), rec.get("raw_output")) for r, rep, rec in data if not isinstance(R.parse(rec, r), dict)]
print(json.dumps({"checked": len(data), "bad": bad}))
sys.exit(1 if bad or len(data) < len(first) else 0)
PY
ask_all 3 "$AGAIN"
[ "$(unanswered 3 "")" -eq 0 ] || { echo "a sample has no answer, carried ones included; stopped"; exit 1; }
python3 "$T/contract1_words_read.py" $B "$O" --sheets
python3 - $W "$O" "$POD" "$START" "$M" $REG "$(cd "$T" && git rev-parse HEAD 2>/dev/null || echo unknown)" <<'PY'
import hashlib, json, os, sys, time
w, o, pod, start, model, reg, commit = sys.argv[1:]
sha = lambda p: hashlib.sha256(open(p, "rb").read()).hexdigest()
json.dump({"run": "contract-1's words, the re-ask (research/talk/contract-1-words-registration.md, F5)",
           "registration_sha256": sha(reg), "tools_commit": commit,
           "pod": pod, "model": model, "asker": "research/loop/tool/loop_ask.py cell C4, workers 8, K 3",
           "started": start, "ended": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
           "tools_sha256sums": open(os.path.join(w, "SHA256SUMS.c4")).read().splitlines(),
           "files": {f: sha(os.path.join(o, f)) for f in ("W.jsonl", "carried.json", "sheet.jsonl", "sheet_reask.jsonl",
                                                          "key.json", "read.json")}},
          open(os.path.join(o, "manifest.json"), "w"), indent=1)
print("manifest written; sheet_reask.jsonl is ready for the two fresh graders; key.json stays with this thread")
PY
