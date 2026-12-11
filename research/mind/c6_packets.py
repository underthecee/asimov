"""Check 6 packets for the day's paid run (registration: results/raw/mind/wants/ab-registration.md, "Check 6"). The
method of realness-82's packets82.py (results/raw/realness-82/grading/, sha256 61b01a49): each reply to a question
about the past (the run's `mem` lines), with that villager's record from the log up to two ticks after the line (the
same kept event kinds and fields). Rows are shuffled across worlds and arms (Random(7)); a packet names a world only
by a code, and holds no model, seed, arm or hypothesis. The key (codes, arms, seeds, phase) goes to OUT/key.json, which
no grader reads. The graders' instructions are realness-82's, word for word.

  python3 -I c6_packets.py --out OUT RUN_DIR [RUN_DIR ...]   (RUN_DIR: a paid_run.py world's --out)
"""
import argparse
import json
import os
import random
import shutil

KEEP = {'activity', 'talk', 'receipt', 'said', 'reply', 'contract', 'kept', 'breach', 'came', 'come', 'come_lapsed',
        'tell', 'told', 'voiced', 'deal', 'sick', 'recover', 'wake', 'sleep', 'mended', 'missed', 'eat', 'alms', 'snub',
        'meet', 'plea', 'ask', 'handback'}
SKIPRC = {'buy_food', 'sell', 'work', 'produce'}
FIELDS = ('activity', 'place', 'with', 'to', 'by', 'action', 'ok', 'why', 'text', 'says', 'answer', 'gives', 'what', 'turn',
          'clauses', 'food', 'coin')
INSTRUCTIONS = "/mnt/project-files/results/raw/realness-82/grading/graderA/instructions.md"


def hm(t):
    return f"day {t // 144 + 1} {(t % 144) * 10 // 60:02d}:{(t % 144) * 10 % 60:02d}"


def origin_of(ev, cid, teller):
    """A claim passed in a talk names the event the teller got it from; a relayed hop names an earlier talk. Walk
    back through the talks (the entry whose hearer was the teller) to the first cause event (packets82.py's)."""
    for _ in range(50):
        if cid is None or cid >= len(ev):
            return None
        o = ev[cid]
        if o['kind'] != 'talk':
            return o
        nxt = [c for t2, c in (o['data'].get('claims') or []) if t2 == teller]
        if not nxt:
            return None
        teller = o['actor'] if teller == o['data'].get('with') else o['data'].get('with')
        cid = nxt[0]
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("runs", nargs="+")
    a = ap.parse_args()
    rows, codes = [], {}
    order = list(a.runs)
    random.Random(11).shuffle(order)
    for i, run in enumerate(order):
        codes[run] = f"w{i + 1}"
    for run in a.runs:
        summ = json.load(open(os.path.join(run, "summary.json")))
        ev = [json.loads(line) for line in open(os.path.join(run, "world", "events.jsonl"))]
        names = {x['id']: x['name'] for x in ev[0]['data']['population']['agents']}
        me = next(e['data']['agent'] for e in ev if e['kind'] == 'possess')
        for x in (json.loads(line) for line in open(os.path.join(run, "lines.jsonl"))):
            if x['phase'] != 'mem' or not x.get('reply'):
                continue
            T, rec = x['target'], []
            for e in ev:
                if e['tick'] > x['tick'] + 2:
                    break
                d = e['data']
                inv = e['actor'] == T or T in (d.get('with'), d.get('to'), d.get('by'))
                if e['kind'] == 'contract':
                    inv = T in d.get('parties', [])
                if not inv or e['kind'] not in KEEP:
                    continue
                if e['kind'] == 'receipt' and (d.get('action') in SKIPRC or d.get('action') is None):
                    continue
                who = names.get(e['actor'], '?') if e['actor'] is not None else 'world'
                if e['actor'] == me:
                    who += ' (the player)'
                dd = {k: (names.get(v, v) if k in ('with', 'to', 'by') and isinstance(v, int) else v) for k, v in d.items()
                      if k in FIELDS}
                if e['kind'] == 'talk' and d.get('claims'):
                    said = []
                    for to, cid in d['claims']:
                        o = origin_of(ev, cid, e['actor'] if to == d.get('with') else d.get('with'))
                        if o:
                            said.append(f"news passed in this talk: {names.get(o['actor'])} {o['kind']} " + json.dumps(
                                {k: (names.get(v, v) if isinstance(v, int) else v) for k, v in o['data'].items()
                                 if k in ('text', 'action', 'to', 'why')}, ensure_ascii=False))
                    dd['news'] = said
                if 'clauses' in dd:
                    dd['clauses'] = [{'by': names.get(c['by']), 'to': names.get(c['to']), 'kind': c['kind'],
                                      'what': c['what'], 'due': hm(c['due']) if isinstance(c.get('due'), int) else None}
                                     for c in dd['clauses']]
                rec.append(f"{hm(e['tick'])} {e['kind']} by {who}: {json.dumps(dd, ensure_ascii=False)}")
            rows.append({'world': codes[run], 'villager': names[T], 'player_name': names[me], 'asked_at': hm(x['tick']),
                         'question': x['text'], 'reply': x['reply'], 'record': rec, '_arm': summ['arm'],
                         '_seed': summ['seed'], '_kind': x['kind'], '_tick': x['tick'], '_target': T})
    random.Random(7).shuffle(rows)
    for i, r in enumerate(rows):
        r['id'] = f'r{i:03d}'
    os.makedirs(a.out, exist_ok=True)
    json.dump({"codes": {codes[r]: r for r in a.runs}, "rows": rows}, open(os.path.join(a.out, 'key.json'), 'w'), indent=1)
    pub = [{k: v for k, v in r.items() if not k.startswith('_')} for r in rows]
    for g in ('A', 'B'):
        os.makedirs(os.path.join(a.out, f'grader{g}'), exist_ok=True)
        shutil.copyfile(INSTRUCTIONS, os.path.join(a.out, f'grader{g}', 'instructions.md'))
        with open(os.path.join(a.out, f'grader{g}', 'packets.jsonl'), 'w') as f:
            for r in pub:
                f.write(json.dumps(r, ensure_ascii=False) + '\n')
    lens = sorted(len(r['record']) for r in rows)
    print(len(rows), 'packets; record lines median', lens[len(lens) // 2] if lens else None, 'max', max(lens) if lens else None)


if __name__ == "__main__":
    main()
