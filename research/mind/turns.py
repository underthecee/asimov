"""Diagnosis: what living villagers' own turns are about and what they do (real-minds logs)."""
import json, sys, collections, re

def load(p):
    return [json.loads(l) for l in open(p)]

def analyse(path):
    ev = load(path)
    by_id = {e['id']: e for e in ev}
    names = {a['id']: a['name'] for a in ev[0]['data']['population']['agents']}
    turns, dawns, trig, waits = [], [], [], []
    out = collections.Counter()
    for e in ev:
        k = e['kind']
        if k == 'mind_dawn':
            raw = e.get('mind', {}).get('raw_output', '')
            try:
                o = json.loads(raw)
            except Exception:
                o = {}
            for w in (o.get('waits') or []):
                waits.append((e['actor'], 'dawn', w.get('for'), w.get('who'), w.get('do')))
        if k == 'mind_turn':
            raw = e.get('mind', {}).get('raw_output', '')
            try:
                o = json.loads(raw)
            except Exception:
                o = {}
            par = [by_id[p] for p in e.get('parents', []) if p in by_id]
            cause = par[0]['kind'] if par else None
            cdata = par[0]['data'] if par else {}
            turns.append(dict(tick=e['tick'], who=e['actor'], cause=cause, cdata=cdata, out=o, id=e['id']))
            if o.get('wait_for') and o.get('wait_for') != 'nothing':
                waits.append((e['actor'], 'turn', o.get('wait_for'), o.get('wait_who'), o.get('wait_do')))
    return ev, by_id, names, turns, waits

for p in sys.argv[1:]:
    ev, by_id, names, turns, waits = analyse(p)
    print('=' * 20, p)
    # what fires turns
    c = collections.Counter()
    for t in turns:
        if t['cause'] == 'trigger':
            c['trigger:' + t['cdata'].get('when', '?')] += 1
        else:
            c[t['cause']] += 1
    print('turn causes', dict(c))
    acts = collections.Counter(t['out'].get('action') for t in turns)
    print('turn actions', dict(acts))
    spoke = sum(1 for t in turns if (t['out'].get('say') or '').strip() and (t['out'].get('say_to') or 'nobody') != 'nobody')
    print('turns', len(turns), 'with a line', spoke)
    # waits: person named?
    wc = collections.Counter()
    for w in waits:
        wc[(w[1], w[2], 'person' if w[3] and w[3] != 'nobody' else 'nobody')] += 1
    print('waits set', len(waits), dict(wc))
    for w in waits[:80]:
        print('  ', names[w[0]], w[1], w[2], w[3], '|', (w[4] or '')[:110])
    print('-- turns')
    for t in turns:
        o = t['out']
        print(f"  t{t['tick']} {names[t['who']]:16s} cause={t['cause']}:{t['cdata'].get('when','')}/{(t['cdata'].get('do') or '')[:50]!r} -> act={o.get('action')} tgt={o.get('target')} say_to={o.get('say_to')} say={(o.get('say') or '')[:80]!r} thought={(o.get('thought') or '')[:80]!r}")
