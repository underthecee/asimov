import json, sys, collections, gzip
VAGUE = ("review", "assess", "evaluate", "reflect", "consider", "decide", "check", "take a break", "rest", "prepare",
         "plan", "think", "relax", "continue", "ensure", "see if", "make sure", "enjoy")
for p in sys.argv[1:]:
    op = gzip.open if p.endswith('.gz') else open
    ev = [json.loads(l) for l in op(p, 'rt')]
    by_id = {e['id']: e for e in ev}
    w_all = w_person = w_vague = 0
    acts = collections.Counter(); causes = collections.Counter(); n = 0
    for e in ev:
        if e['kind'] in ('mind_dawn', 'mind_turn'):
            try:
                o = json.loads(e.get('mind', {}).get('raw_output', '') or '{}')
            except Exception:
                o = {}
            ws = o.get('waits') if e['kind'] == 'mind_dawn' else ([{'for': o.get('wait_for'), 'who': o.get('wait_who'), 'do': o.get('wait_do')}] if o.get('wait_for') not in (None, 'nothing') else [])
            for w in ws or []:
                if not isinstance(w, dict):
                    continue
                w_all += 1
                person = w.get('who') not in (None, '', 'nobody')
                w_person += person
                d = (w.get('do') or '').lower()
                w_vague += (not person) and any(d.startswith(v) or (' ' + v) in d[:40] for v in VAGUE)
            if e['kind'] == 'mind_turn':
                n += 1
                acts[o.get('action')] += 1
                par = by_id.get((e.get('parents') or [None])[0])
                causes[(par or {}).get('kind', '?') + ':' + str(((par or {}).get('data') or {}).get('when', ''))] += 1
    print(p, 'waits', w_all, 'name a person', w_person, 'no person + chore verb', w_vague)
    print('  turns', n, 'causes', dict(causes.most_common()))
    print('  actions', dict(acts.most_common()))
