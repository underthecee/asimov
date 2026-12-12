"""acts (Core 1, the mind thread, 2026-12-11; Phase 4 step 2's mind half): builds check 1's `all` player for a world
whose `talk` stake has `acts`, check-sandbox-v4-7c-acts.py, from check-sandbox-v4-7c.py (sha256 78c63cdb). In a world
without the key it plays exactly as v4-7c. With it, so that a decision on every act the record holds reaches a prompt:
(1) in the hourly eight lines, the food ask is said with the ask's chip (move asks_food) and "Can I buy some food
from you?" with the buy's chip (move wants_to_buy_food at the stall's price), so a typed ask comes from the other six; (2) the hourly goods
gift goes by turns of three: the gift, an offer that asks for 2 food, and a trade of one of the body's goods for 1
food. Usage: python3 make_script47c_acts.py BASE OUT"""
import hashlib
import pathlib
import sys

BASE, OUT = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2])
src = BASE.read_text()
base_sha = hashlib.sha256(src.encode()).hexdigest()
assert base_sha[:8] == "78c63cdb", base_sha


def patch(s, anchor, new, where="before"):
    assert s.count(anchor) == 1, (anchor[:80], s.count(anchor))
    return s.replace(anchor, new + anchor if where == "before" else anchor + new)


def swap(s, old, new):
    assert s.count(old) == 1, (old[:80], s.count(old))
    return s.replace(old, new)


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

OUT.write_text(out)
print(base_sha[:8], "->", hashlib.sha256(out.encode()).hexdigest()[:8])
