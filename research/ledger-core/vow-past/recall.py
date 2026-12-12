"""Recall cost of the vow gate's past-question narrowing on the labelled logs (Steering 23:55Z, condition 1).
usage: python3 -I vowpast_recall.py OLD_CHECKOUT NEW_CHECKOUT"""
import importlib.util, json, sys, collections

def gate(co):
    spec = importlib.util.spec_from_file_location("c_" + str(abs(hash(co))), co + "/asiimov/contracts.py",
                                                  submodule_search_locations=None)
    sys.path.insert(0, co)
    for m in [m for m in sys.modules if m == "asiimov" or m.startswith("asiimov.")]:
        del sys.modules[m]
    import asiimov.contracts as C
    sys.path.pop(0)
    return lambda line, says: C.vow_asked(line) and not C.vow_hedged(says)

old, new = gate(sys.argv[1]), gate(sys.argv[2])
sets = {}
sys.path.insert(0, sys.argv[2] + "/tests")
src = open(sys.argv[2] + "/tests/test_vow_gate.py").read()
ns = {}
start = src.index("BOOKED = [")
end = src.index("]\n", start) + 2
exec(src[start:end], ns)
sets["13:08Z set (test_vow_gate.BOOKED)"] = [(l, s, "true" if t else "false") for l, s, t in ns["BOOKED"]]
for name, d in [("paid run 1", "/mnt/project-files/results/raw/mind/paid-run-2026-12-11/"),
                ("paid run 2", "/mnt/project-files/results/raw/mind/paid-run-2/")]:
    rows = {json.loads(l)["id"]: json.loads(l) for l in open(d + "booked-rows.jsonl")}
    labs = {json.loads(l)["id"]: json.loads(l) for l in open(d + "booked-labels.jsonl")}
    sets[name] = [(rows[i]["line"], rows[i]["reply"], labs[i]["label"], i) for i in rows]
for name, rs in sets.items():
    c = collections.Counter()
    for r in rs:
        o, n = old(r[0], r[1]), new(r[0], r[1])
        c[(r[2], "old " + ("kept" if o else "dropped"), "new " + ("kept" if n else "dropped"))] += 1
        if o != n:
            print("  changed:", name, r[3] if len(r) > 3 else "", r[2], repr(r[0]), "->", repr(r[1][:80]))
    print(name, dict(c))
