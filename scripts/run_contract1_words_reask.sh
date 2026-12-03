#!/bin/bash
# contract-1's words read, the re-ask (research/talk/contract-1-words-registration.md, R5 and A1 to A5; Steering
# 2026-12-03 06:51Z). The first read (run_contract1_words.sh, bank C1, 06:44Z) missed the claims bar on three engine
# sentences. They are fixed in the engine, bank C2 holds the same 80 rows on the fixed engine, and this step asks
# again only the 20 rows whose prompt bytes changed (4 prepaid yes, 8 owes, 8 owed: 60 answers). The other 60 rows
# keep the first run's answers, copied into the run folder before anything is asked.
#
# A STEP ON A POD THAT IS UP. It starts no pod and ends none, and touches nothing on the account. Its time is inside
# that pod's cap. NOT RUN until Steering has checked bank C2 and the hashes in SHA256SUMS.reask.
#
#   bash run_contract1_words_reask.sh POD_ID                    # cwd: the asimov checkout that started the pod (runs/pods/POD_ID.json)
#   LLM_KEY=... bash run_contract1_words_reask.sh https://HOST  # or by the server's address
#
# When: on a pod serving Qwen/Qwen3-32B-FP8, with no live session or other read on it at the same time.
# What it asks: 20 rows, 3 samples each, 60 answers, cell C4 (one-shot, thinking off, temperature 0.7, top_p 0.9,
# max_tokens 200, the row's JSON schema enforced), 8 workers. The first read's 240 took 34 s. LIMIT ends the step at
# 3 minutes whatever happens ($0.22 at an H100's $4.39/h). A run cut by LIMIT is finished by running it again.
# Preflight, before the first paid call:
#   - SHA256SUMS.reask: the tools, the asker, both banks, the first run's answers and the rubric are the registered bytes;
#   - contract1_words_bank.py check on C2, and `same` against C1: exactly the 20 rows of the three changed cases differ;
#   - contract1_words_read.py selftest on C2; `carry` copies the 180 unchanged answers and checks them;
#   - the server lists Qwen/Qwen3-32B-FP8;
#   - six rows first (FIRST below: two of each changed case, both grammars), kept as the run's own first samples.
# Transport errors: as the first step. No sheet and no manifest are written while any sample has no answer.
# After it: sheet_reask.jsonl (the 60 rows asked again) goes to two fresh blind graders with the rubric from "Each
# row shows" onward; the first read's marks stand on the other 180 rows.
set -euo pipefail
[ $# -eq 1 ] || { echo "usage: bash run_contract1_words_reask.sh POD_ID | https://HOST (with LLM_KEY set)"; exit 2; }
T=$(cd "$(dirname "$0")" && pwd)
W=/mnt/project-files/results/raw/contract-1/words; B1=$W/banks/C1-W.jsonl; B=$W/banks2
O=${CONTRACT1_WORDS_OUT:-$W/reask}   # CONTRACT1_WORDS_OUT: only for the $0 dry run against a fake server
ASK=/mnt/project-files/research/loop/tool/loop_ask.py
REG=/mnt/project-files/research/talk/contract-1-words-registration.md
M=Qwen/Qwen3-32B-FP8; LIMIT=180
FIRST=W-yes-PRE4-1,W-yes-PRE4-2,W-owes-PRE4-L1-1,W-owes-PRE4-L2-1,W-owed-CRED5-L1-1,W-owed-CRED5-L2-1
WANT='{"owed": 8, "owes": 8, "yes-PRE4": 4}'
case "$1" in
  http*) URL=${1%/}; KEY=${LLM_KEY:-}; POD=${1#*//} ;;
  *) URL=https://$1-8000.proxy.runpod.net; POD=$1
     KEY=$(python3 -c "import json;print(json.load(open('runs/pods/$1.json'))['api_key'])") ;;
esac
(cd "$T" && sha256sum -c $W/SHA256SUMS.reask)
python3 "$T/contract1_words_bank.py" check $B > /dev/null || { echo "a bank row fails its check (L39); nothing asked"; exit 1; }
AGAIN=$(python3 "$T/contract1_words_bank.py" same $B1 $B | python3 -c "
import json, sys
d, want = json.load(sys.stdin), json.loads(sys.argv[1])
ok = d['to_ask_again_by_case'] == want and not d['only_in_one'] and not d['flags_only'] and d['same'] == 60
print(','.join(d['to_ask_again']) if ok else '')" "$WANT")
[ -n "$AGAIN" ] || { echo "bank C2 doesn't differ from C1 in exactly the 20 rows registered; nothing asked"; exit 1; }
python3 "$T/contract1_words_read.py" selftest $B > /dev/null || { echo "the reader fails its self-test; nothing asked"; exit 1; }
python3 "$T/contract1_words_read.py" carry $B1 $W $B "$O" || { echo "the first run's answers can't be carried; nothing asked"; exit 1; }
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
START=$(date -u +%Y-%m-%dT%H:%M:%SZ)
ask() { left=$((LIMIT - SECONDS))
        [ $left -gt 5 ] || { echo "the step's $LIMIT s are spent; stopped. Run it again to fill the gaps"; exit 1; }
        timeout $left python3 $ASK $B/C2-W.jsonl "$O/W.jsonl" --cell C4 --workers 8 \
          --llm-url "$URL" --llm-model $M --llm-key "$KEY" "$@"; }
unanswered() { python3 - "$O" "$1" "$2" <<'PY'
import json, os, sys
out, k, points = sys.argv[1], int(sys.argv[2]), sys.argv[3].split(",")
got = {(x["point"], x["rep"]) for x in map(json.loads, open(os.path.join(out, "W.jsonl"))) if x.get("error") is None}
print(sum((p, rep) not in got for p in points for rep in range(k)))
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
python3 - "$T" $B "$O" "$FIRST" <<'PY' || { echo "the six-row check failed; stopped"; exit 1; }
import json, sys
sys.path.insert(0, sys.argv[1])
import contract1_words_read as R
first = set(sys.argv[4].split(","))
data = [(r, rep, rec) for r, rep, rec in R.load(sys.argv[2], sys.argv[3]) if r["point"] in first and rec is not None]
bad = [(r["point"], rec.get("error"), rec.get("raw_output")) for r, rep, rec in data if not isinstance(R.parse(rec, r), dict)]
print(json.dumps({"checked": len(data), "bad": bad}))
sys.exit(1 if bad or len(data) < 6 else 0)
PY
ask_all 3 "$AGAIN"
python3 "$T/contract1_words_read.py" $B "$O" --sheets
python3 - $W "$O" "$POD" "$START" "$M" $REG <<'PY'
import hashlib, json, os, sys, time
w, o, pod, start, model, reg = sys.argv[1:]
sha = lambda p: hashlib.sha256(open(p, "rb").read()).hexdigest()
json.dump({"run": "contract-1's words, the re-ask (research/talk/contract-1-words-registration.md, A1-A5)",
           "registration_sha256": sha(reg), "pod": pod, "model": model,
           "asker": "research/loop/tool/loop_ask.py cell C4, workers 8, K 3, the 20 changed rows of bank C2",
           "started": start, "ended": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
           "tools_sha256sums": open(os.path.join(w, "SHA256SUMS.reask")).read().splitlines(),
           "files": {f: sha(os.path.join(o, f)) for f in ("W.jsonl", "sheet.jsonl", "sheet_reask.jsonl", "key.json",
                                                         "read.json", "carried.json")}},
          open(os.path.join(o, "manifest.json"), "w"), indent=1)
print("manifest written; sheet_reask.jsonl is ready for the two fresh graders; key.json stays with this thread")
PY
