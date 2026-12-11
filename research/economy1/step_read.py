"""A step's read against the baseline and the step before it: the tables of results/raw/economy-1/balance/<step>/read.md.

    PYTHONPATH=. python research/economy1/step_read.py BEFORE AFTER [ROOT]      (folder names under ROOT, e.g. step3a step3b)

Reads ROOT/base, ROOT/BEFORE and ROOT/AFTER (w<agents>-<seed>.json, the harness's worlds) and AFTER's shocked twins
(-cold and -nudge at day 12, -tools at day 36). The heal test is balance.py's own (bar 6)."""
import glob
import json
import statistics as S
import sys

sys.path.insert(0, "research/economy1")
import balance as B  # noqa: E402

BEFORE, AFTER = sys.argv[1], sys.argv[2]
R = (sys.argv[3] if len(sys.argv) > 3 else "/mnt/project-files/results/raw/economy-1/balance").rstrip("/") + "/"


def load(d, suf=""):
    out = {}
    for f in sorted(glob.glob(R + d + f"/w*-?{suf}.json")):
        w = json.load(open(f))
        out[(w["agents"], w["seed"])] = w
    return out


base, old, new = load("base"), load(BEFORE), load(AFTER)
cold, nudge = load(AFTER, "-cold"), load(AFTER, "-nudge")
TOOLS = ("tools", "hoe", "axe")  # a world's tool goods: one good before the split, the hoe and the axe after


def tl(w, k, how=sum):
    xs = [w["goods"][g][k] for g in TOOLS if g in w["goods"]]
    return how(xs) if xs else 0


def rng(xs, f="{:.1%}"): return f.format(min(xs)) + " to " + f.format(max(xs))
def ratio(w):
    pay = {r: x["coin_an_hour"] for r, x in w["pay"].items() if r != "guard"}
    return max(pay.values()) / max(.01, min(pay.values()))
rows = [("hungry share", lambda w: w["hungry"]["share"], "{:.1%}"),
        ("work done without its input or tool (bare)", lambda w: w["bare"]["share"], "{:.1%}"),
        ("food made over meals", lambda w: w["hungry"]["food_made"] / w["hungry"]["meals"], "{:.2f}"),
        ("wood made, last half", lambda w: w["goods"]["wood"]["made"], "{:.0f}"),
        ("tools made, last half (hoes and axes together)", lambda w: tl(w, "made"), "{:.0f}"),
        ("axes made, last half", lambda w: w["goods"].get("axe", {}).get("made", 0), "{:.0f}"),
        ("wood stall empty, day-ends", lambda w: w["goods"]["wood"]["stall_empty_days"], "{:.0%}"),
        ("a tools stall at its cap, day-ends (the fullest)", lambda w: tl(w, "stall_full_days", max), "{:.0%}"),
        ("a tools stall empty, day-ends (the emptiest)", lambda w: tl(w, "stall_empty_days", max), "{:.0%}"),
        ("goods share of buying", lambda w: w["flow"]["goods_share"], "{:.0%}"),
        ("coin drift, last half", lambda w: w["coin"]["drift_last_half"], "{:+.1%}"),
        ("best over worst paid trade (guards apart)", ratio, "{:.2f}"),
        ("events a villager-day", lambda w: w["cost"]["events_a_villager_day"], "{:.1f}")]
out = []
for n in (25, 100):
    keys = sorted(k for k in new if k[0] == n and k in base and k in old)
    if not keys: continue
    out.append(f"\n### {n} villagers, seeds {', '.join(str(k[1]) for k in keys)}\n\n| | today (base) | {BEFORE} | {AFTER} |\n|---|---|---|---|")
    for name, f, fmt in rows:
        out.append(f"| {name} | {rng([f(base[k]) for k in keys], fmt)} | {rng([f(old[k]) for k in keys], fmt)} | {rng([f(new[k]) for k in keys], fmt)} |")
    def extra(W):
        pay = lambda r: rng([W[k]["pay"][r]["coin_an_hour"] for k in keys if r in W[k]["pay"]], "{:.2f}")
        return [pay("woodcutter"), pay("crafter"), pay("farmer"),
                f"{max(W[k]['hungry']['share'] - base[k]['hungry']['share'] for k in keys):+.1%}",
                f"{S.mean(W[k]['hungry']['share'] - base[k]['hungry']['share'] for k in keys):+.1%}",
                f"{sum(W[k]['violations'] for k in keys)}; {'equal' if all(W[k]['replay_equal'] for k in keys) else 'DIFFERS'}"]
    a, b = extra(old), extra(new)
    b0 = ["-", rng([base[k]["pay"]["crafter"]["coin_an_hour"] for k in keys], "{:.2f}"), rng([base[k]["pay"]["farmer"]["coin_an_hour"] for k in keys], "{:.2f}"), "-", "-", "0; equal"]
    for i, name in enumerate(["woodcutter's coin an hour", "toolmaker's coin an hour", "farmer's coin an hour", "hungry: worst change against the same seed's base", "hungry: mean change against the same seed's base", "Checker violations; replay from the saved log"]):
        out.append(f"| {name} | {b0[i]} | {a[i]} | {b[i]} |")
print("\n".join(out))

def week(w, k, d):
    xs = [x[k] for x in w["by_day"] if d <= x["day"] < d + 7]
    return sum(xs) / len(xs) if len(xs) == 7 else None
def outside(c, p, d):
    return not (week(c, "food_made", d) >= .95 * week(p, "food_made", d) and week(c, "hungry", d) <= week(p, "hungry", d) + .02
                and week(c, "bare", d) <= week(p, "bare", d) + .02)
print("\n## Cold start: every tool and all wood gone at day 12\n")
print("The heal test is the harness's (bar 6's): over a 7-day window, food made at least 95% of the twin's, hungry and bare within 2 points of it. \"Healed after\" is the first window that passes; \"stays healed after\" the first from which every later window passes. The control is the same world with one coin taken from one villager at day 12.\n")
print("| world | twin's bare, hungry | cold: healed after | cold: stays healed after | bare in the week from day 12, 18, 24, 36 (twin) | hungry from day 24 (twin) | control: week-starts outside the test, of 42 | control: largest hungry gap |")
print("|---|---|---|---|---|---|---|---|")
for k in sorted(cold):
    if k not in new: continue
    p, c, g = new[k], cold[k], nudge.get(k)
    days = list(range(12, 54))
    bad = [d for d in days if outside(c, p, d)]
    first = next((d - 12 for d in days if d not in bad), None)
    stays = (max(bad) + 1 - 12) if bad else 0
    stays = stays if (max(bad) if bad else 0) < 53 else None
    bw = ", ".join(f"{week(c,'bare',d):.1%} ({week(p,'bare',d):.1%})" for d in (12, 18, 24, 36))
    ctl = [d for d in days if outside(g, p, d)] if g else None
    gap = max(week(g, "hungry", d) - week(p, "hungry", d) for d in days) if g else None
    print(f"| {k[0]} v seed {k[1]} | {p['bare']['share']:.1%}, {p['hungry']['share']:.1%} | {first} days | {stays if stays is not None else 'not by day 53'}{' days' if stays is not None else ''} | {bw} | {week(c,'hungry',24):.1%} ({week(p,'hungry',24):.1%}) | {len(ctl) if ctl is not None else '-'} | {f'{gap:+.1%}' if gap is not None else '-'} |")

tools = load(AFTER, "-tools")
def three(c, p, d):
    f = lambda w: sum(x["food_made"] for x in w["by_day"] if d <= x["day"] < d + 3)
    return f(c) / max(1, f(p))
if tools:
    print("\n## Bar 4's tools part (reported; gates at step 4): a third of the tools lost at day 36\n")
    print("Food made over the 3 days after the shock, over the twin's. The bar asks for at most 0.95 on the median seed (tools must matter). The cold start's 3 days are beside it.\n")
    print("| size | tools shock, by seed | median | days to heal (bar 6's test), by seed | cold start's 3 days, by seed | median |")
    print("|---|---|---|---|---|---|")
    for n in (25, 100):
        ks = sorted(k for k in tools if k[0] == n and k in new)
        if not ks: continue
        xs = [three(tools[k], new[k], 36) for k in ks]
        heal = []
        for k in ks:
            heal.append(next((str(d - 36) for d in range(36, 54) if not outside(tools[k], new[k], d)), "none"))
        cs = [three(cold[k], new[k], 12) for k in ks if k in cold]
        print(f"| {n} | {', '.join(f'{x:.2f}' for x in xs)} | {S.median(xs):.2f} | {', '.join(heal)} | {', '.join(f'{x:.2f}' for x in cs)} | {S.median(cs):.2f} |")
print(f"\n## Every {AFTER} world\n")
print(B.table(list(new.values())))
