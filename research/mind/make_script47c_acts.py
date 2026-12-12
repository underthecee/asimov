"""acts (Core 1, the mind thread, 2026-12-11; Phase 4 step 2's mind half): builds check 1's `all` player for a world
whose `talk` stake has `acts`, check-sandbox-v4-7c-acts.py, from check-sandbox-v4-7c.py (sha256 78c63cdb). In a world
without the key it plays exactly as v4-7c. With it, so that a decision on every act the record holds reaches a prompt:
(1) in the hourly eight lines, the food ask is said with the ask's chip (move asks_food) and "Can I buy some food
from you?" with the buy's chip (move wants_to_buy_food at the stall's price), so a typed ask comes from the other six; (2) the hourly goods
gift goes by turns of three: the gift, an offer that asks for 2 food, and a trade of one of the body's goods for 1
food. Usage: python3 make_script47c_acts.py [BASE [OUT]]
Defaults to the bundled check-sandbox-v4-7c.py and writes BASE's name with -acts in the working directory."""
import argparse
import hashlib
from pathlib import Path

kit = Path(__file__).resolve().parent.parent.parent / "docs/handoff/check1-kit"
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("base", type=Path, nargs="?", default=kit / "research/economy1/play/check-sandbox-v4-7c.py")
parser.add_argument("out", type=Path, nargs="?")
args = parser.parse_args()
OUT = args.out or Path(args.base.stem + "-acts.py")
if OUT.exists() and OUT.samefile(args.base):
    parser.error("output would overwrite the sealed input")
raw = args.base.read_bytes()
base_sha = hashlib.sha256(raw).hexdigest()
if base_sha != "78c63cdb180802de5f97460bdc06b3fa85a5d8cc715539ce631d57c9751cf70f":
    parser.error(f"unsupported player SHA256 {base_sha}")
src = raw.decode("utf-8")


def swap(s, old, new):
    count = s.count(old)
    if count != 1:
        parser.error(f"expected one anchor, found {count} for {old[:80]!r}")
    return s.replace(old, new)


def patch(s, anchor, new):
    return swap(s, anchor, new + anchor)


out = swap(src, '"""check-sandbox-v4-7c.py (check 1\'s `all` player', '''"""check-sandbox-v4-7c-acts.py (the mind thread, 2026-12-11; research/mind/make_script47c_acts.py): v4-7c below
(sha256 78c63cdb), and in a world whose `talk` stake has `acts`, chips said with the hourly food ask and buy line,
and the hourly goods gift by turns of three: the gift, an offer asking for 2 food, a trade of a good for
1 food. A world without the key plays as v4-7c.

check-sandbox-v4-7c.py (check 1's `all` player''')
out = patch(out, "    def goods_act(t, near):\n", '''    def acts_on():
        """acts: the world's `talk` stake has the key."""
        return bool((sim.events[0].data["population"]["stakes"].get("talk") or {}).get("acts"))

    def acts_chip(j):
        """acts: the chip the hourly food ask (slot 0) and buy line (slot 4) are said with."""
        if not acts_on() or j % 8 not in (0, 4):
            return {}
        goods_sent["acts:chip_ask" if j % 8 == 0 else "acts:chip_buy"] += 1
        return {"move": "asks_food"} if j % 8 == 0 else {"move": "wants_to_buy_food", "price": sim._price()}

''')
out = patch(out, "        if turn == 1 and mine and near:\n", '''        if turn == 1 and mine and near and acts_on():  # acts: by turns the gift (below), an ask of 2 food, a trade
            c = goods_sent["acts:turn"]
            goods_sent["acts:turn"] += 1
            o = near[(seed + n) % len(near)]["id"]
            if c % 3 == 1:
                goods_sent["acts:offer_ask"] += 1
                return {"kind": "act", "action": "offer", "target": o, "give": {}, "want": {"food": 2}}
            if c % 3 == 2:
                goods_sent["acts:offer_trade"] += 1
                return {"kind": "act", "action": "offer", "target": o, "give": {mine[n % len(mine)]: 1}, "want": {"food": 1}}
''')
out = swap(out, '''                acts, k = [{"kind": "act", "action": "say", "target": o["id"], "text": text}], k + 1''',
           '''                acts, k = [{"kind": "act", "action": "say", "target": o["id"], "text": text, **acts_chip(k)}], k + 1''')

compile(out, str(OUT), "exec")
built = out.encode("utf-8")
OUT.write_bytes(built)
print(base_sha[:8], "->", hashlib.sha256(built).hexdigest())
