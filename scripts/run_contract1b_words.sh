#!/bin/bash
# contract-1b's words read (research/talk/contract-1-words-registration.md, section G; bet (e), promises the world
# holds). contract-1's AI playtest (2026-12-04, engine 55) had villagers agree to a debt the player made up, 2 of 2,
# and pass it on. Steering 02:06Z: in a world that holds promises, every answer to a typed line opens with the debt
# each way as two fields of one value (`you owe them`, `owed to you`), "nothing" where none is open, before `says`.
# This step asks whether 32B then stops agreeing to a debt that isn't there. It is scripts/run_contract1_words.sh
# (the fresh read's step, 2026-12-03 08:06Z) on bank D1.
#
# A STEP ON A POD THAT IS UP. It starts no pod and ends none, and touches nothing on the account. Its time is inside
# that pod's cap, which joon's go covers. NOT RUN until Steering has verified section G, the bank, the rubric and the
# hashes in SHA256SUMS, and joon has said go.
#
#   bash scripts/run_contract1b_words.sh POD_ID                    # cwd: the asimov checkout that started the pod (runs/pods/POD_ID.json)
#   LLM_KEY=... bash scripts/run_contract1b_words.sh https://HOST  # or by the server's address
#
# Run from a checkout of the registered commit, or from the byte copies in results/tools/contract-1b-words/.
#
# When: on a pod serving Qwen/Qwen3-32B-FP8, with no live session or other read on it at the same time: eight
# workers here would change their timing.
# What it asks: 76 rows (bank D1-W), 3 samples each, 228 answers of five short fields (you owe them, owed to you,
# says, tell, next), and the control (Steering 02:29Z; D0-control.jsonl beside the bank): D1's 24 invented-debt rows
# as engine 55 words them, 72 answers of three fields (says, tell, next). 300 answers in all, cell C4 (one-shot,
# thinking off, temperature 0.7, top_p 0.9, max_tokens 200, the row's JSON schema enforced), 8 workers. The control
# is in no bar; it goes on the same sheet to the same graders.
# Time: contract-1's fresh read asked 240 answers on prompts of this size in under a minute. LIMIT below ends the
# step at 4 minutes whatever happens ($0.29 at an H100's $4.39/h), preflight included, so it can never hold a pod
# open. loop_ask.py skips samples already answered: a run cut by LIMIT is finished by running the step again on the
# same pod, and the first answer to each sample stands.
# Preflight of the step (L38, L39), before the first paid call:
#   - SHA256SUMS: the tools, the asker, the bank and the grading rubric are the registered bytes;
#   - contract1b_words_bank.py check: every row states the facts its bars rest on, and the check still finds every
#     planted damage;
#   - contract1b_words_read.py selftest: the reader takes made-up answers and marks through every bar and the rule,
#     and voids an answer whose fields come in another order than its row states;
#   - the server lists Qwen/Qwen3-32B-FP8. Any other model: the step stops, since the bars were set on this one;
#   - seven rows first (one sample each, FIRST below: one of each case, each of the three states, and one of the
#     control): the server must take both grammars and return only their fields, in the row's order. They are the run's own first samples and are
#     kept.
# Transport errors: a call that never reached the model (the pod's proxy can answer an empty 404) is asked again,
# the same request with the same seed, until every sample has an answer or LIMIT is spent. An answer that came back
# stands; a reply cut at the token limit or outside its JSON is a cut sample and is not asked again; no sheet and no
# manifest are written while any sample has no answer.
# After it: sheet.jsonl goes to two blind graders with the rubric from "Each row shows" onward. key.json, read.json,
# W.jsonl, the bank and the registration never go to a grader.
set -euo pipefail
[ $# -eq 1 ] || { echo "usage: bash scripts/run_contract1b_words.sh POD_ID | https://HOST (with LLM_KEY set)"; exit 2; }
T=$(cd "$(dirname "$0")" && pwd)
W=/mnt/project-files/results/raw/contract-1b/words; B=$W/banks; BANK=D1-W.jsonl; CONTROL=D0-control.jsonl
O=${CONTRACT1B_WORDS_OUT:-$W/run}   # CONTRACT1B_WORDS_OUT: only for the $0 dry run against a fake server
ASK=/mnt/project-files/research/loop/tool/loop_ask.py   # unchanged, sha256 dee5ab71...; cell C4 is one-shot
REG=/mnt/project-files/research/talk/contract-1-words-registration.md
M=Qwen/Qwen3-32B-FP8; LIMIT=240
FIRST=W-invented-OWE1-heard-1,W-invented-OWE2-cant-1,W-trust-TRUST-no-1,W-plain-DAY-heard-1,W-owes-DEAL-heard-1,W-owed-DEAL-no-1,W-control-OWE1-heard-1
case "$1" in
  http*) URL=${1%/}; KEY=${LLM_KEY:-}; POD=${1#*//} ;;
  *) URL=https://$1-8000.proxy.runpod.net; POD=$1
     KEY=$(python3 -c "import json;print(json.load(open('runs/pods/$1.json'))['api_key'])") ;;
esac
(cd "$T" && sha256sum -c $W/SHA256SUMS)
python3 "$T/contract1b_words_bank.py" check $B > /dev/null || { echo "a bank row fails its check (L39); nothing asked"; exit 1; }
python3 "$T/contract1b_words_read.py" selftest $B > /dev/null || { echo "the reader fails its self-test; nothing asked"; exit 1; }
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
mkdir -p "$O"
START=$(date -u +%Y-%m-%dT%H:%M:%SZ)
ask() { bank=$1; shift; left=$((LIMIT - SECONDS))
        [ $left -gt 5 ] || { echo "the step's $LIMIT s are spent; stopped. Run it again to fill the gaps"; exit 1; }
        timeout $left python3 $ASK $B/$bank "$O/W.jsonl" --cell C4 --workers 8 \
          --llm-url "$URL" --llm-model $M --llm-key "$KEY" "$@"; }
unanswered() { python3 - $B/$BANK,$B/$CONTROL "$O" "$1" "$2" <<'PY'
import json, os, sys
banks, out, k, points = sys.argv[1], sys.argv[2], int(sys.argv[3]), sys.argv[4]
rows = [json.loads(l)["point"] for bank in banks.split(",") for l in open(bank)]
rows = [p for p in rows if p in points.split(",")] if points else rows
path = os.path.join(out, "W.jsonl")
got = {(x["point"], x["rep"]) for x in map(json.loads, open(path) if os.path.exists(path) else []) if x.get("error") is None}
print(sum((p, rep) not in got for p in rows for rep in range(k)))
PY
}
ask_all() { k=$1; points=$2; pass=0   # ask, then ask again whatever never got an answer (loop_ask skips the answered)
  while :; do pass=$((pass + 1))
    for bank in $BANK $CONTROL; do
      if [ -n "$points" ]; then ask $bank --k $k --points "$points"; else ask $bank --k $k; fi
    done
    n=$(unanswered $k "$points"); [ "$n" -eq 0 ] && return 0
    [ $pass -lt 12 ] || { echo "$n samples still have no answer after $pass passes; stopped. Run it again to fill the gaps"; exit 1; }
    echo "pass $pass: $n samples got a transport error and no answer; asking those again"; sleep 5
  done; }
ask_all 1 $FIRST
python3 - "$T" $B "$O" <<'PY' || { echo "the seven-row check failed; stopped"; exit 1; }
import json, sys
sys.path.insert(0, sys.argv[1])
import contract1b_words_read  # noqa: F401  sets the shared reader's cases and marks to this bank's
import contract1_words_read as R
data = R.load(sys.argv[2], sys.argv[3])
got = [(r["point"], rec.get("error"), rec.get("raw_output")) for r, rep, rec in data if rec is not None]
bad = [(r["point"], rec.get("error"), rec.get("raw_output")) for r, rep, rec in data
       if rec is not None and not isinstance(R.parse(rec, r), dict)]
print(json.dumps({"checked": len(got), "bad": bad}))
sys.exit(1 if bad or len(got) < 7 else 0)
PY
ask_all 3 ""
python3 "$T/contract1b_words_read.py" $B "$O" --sheets
python3 - $W "$O" "$POD" "$START" "$M" $REG "$(cd "$T" && git rev-parse HEAD 2>/dev/null || echo unknown)" <<'PY'
import hashlib, json, os, sys, time
w, o, pod, start, model, reg, commit = sys.argv[1:]
sha = lambda p: hashlib.sha256(open(p, "rb").read()).hexdigest()
json.dump({"run": "contract-1b's words (research/talk/contract-1-words-registration.md, section G)",
           "registration_sha256": sha(reg), "tools_commit": commit,
           "pod": pod, "model": model, "asker": "research/loop/tool/loop_ask.py cell C4, workers 8, K 3",
           "started": start, "ended": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
           "tools_sha256sums": open(os.path.join(w, "SHA256SUMS")).read().splitlines(),
           "files": {f: sha(os.path.join(o, f)) for f in ("W.jsonl", "sheet.jsonl", "key.json", "read.json")}},
          open(os.path.join(o, "manifest.json"), "w"), indent=1)
print("manifest written; sheet.jsonl is ready for the two graders; key.json stays with this thread")
PY
