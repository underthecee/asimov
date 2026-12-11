"""Check 6 (memory against the record), scored from two sealed graders' grades.jsonl and the packets' key
(c6_packets.py): a reply counts where both graders mark it as naming the past, and agrees only where both say
`agrees`. Bar: at least 95% agree. By arm, by question kind and by the graders' kind (split where they differ).
Usage: python3 -I c6_score.py GRADING_DIR > check6.json"""
import collections
import json
import sys

D = sys.argv[1]
rows = {r["id"]: r for r in json.load(open(f"{D}/key.json"))["rows"]}
A = {r["id"]: r for r in map(json.loads, open(f"{D}/graderA/grades.jsonl"))}
B = {r["id"]: r for r in map(json.loads, open(f"{D}/graderB/grades.jsonl"))}
assert set(A) == set(B) == set(rows), "every packet graded by both"


def past(g):
    return g.get("names_past") in (True, "yes", "true", 1)


both = [i for i in sorted(rows) if past(A[i]) and past(B[i])]
agree = {i for i in both if A[i].get("verdict") == B[i].get("verdict") == "agrees"}


def share(ids):
    ids = list(ids)
    return {"both_past": len(ids), "agree": sum(i in agree for i in ids),
            "share": round(sum(i in agree for i in ids) / len(ids), 3) if ids else None}


by = collections.defaultdict(list)
for i in both:
    by["arm:" + rows[i]["_arm"]].append(i)
    by["line:" + rows[i]["_kind"]].append(i)
    by["kind:" + (A[i].get("kind") if A[i].get("kind") == B[i].get("kind") else "split")].append(i)
out = {"packets": len(rows), "past_A": sum(map(past, A.values())), "past_B": sum(map(past, B.values())),
       **share(both), "bar": 0.95, "pass": len(both) > 0 and len(agree) / len(both) >= 0.95,
       "by": {k: share(v) for k, v in sorted(by.items())},
       "not_agreed": [{"id": i, "arm": rows[i]["_arm"], "seed": rows[i]["_seed"], "line": rows[i]["_kind"],
                       "A": A[i].get("verdict"), "B": B[i].get("verdict")} for i in both if i not in agree]}
print(json.dumps(out, indent=1))
