import json, sys
# for each booked villager come, the readings the engine made of the player's line (hands, yesno, buy, owe, asks, hearing)
for path in sys.argv[1:]:
    ev = [json.loads(l) for l in open(path)]
    byid = {e['id']: e for e in ev}
    # index mind events that cite a said event
    cites = {}
    for e in ev:
        if e['kind'].startswith('mind_'):
            for p in e['parents']:
                cites.setdefault(p, []).append(e)
    for l in open('booked.jsonl'):
        r = json.loads(l)
        if r['log'] != path.split('/')[-1]:
            continue
        rep = byid[byid[r['cid']]['data']['vow']]
        # find the said event
        q, seen, said = [rep['id']], set(), None
        while q:
            x = q.pop()
            if x in seen or x not in byid: continue
            seen.add(x)
            if byid[x]['kind'] == 'said': said = byid[x]; break
            q.extend(byid[x]['parents'])
        reads = []
        for m in cites.get(said['id'], []):
            reads.append((m['kind'], (m.get('mind') or {}).get('raw_output', '')[:160]))
        # the answer mind event: its raw output and view hints
        ans = [byid[p] for p in rep['parents'] if p in byid]
        araw = ans[0]['mind']['raw_output'][:300] if ans and ans[0].get('mind') else ''
        print(r['log'][:6], r['cid'], '|', said['data']['text'])
        for k, v in reads: print('    ', k, v)
        print('     answer raw:', araw)
        print('     reply data keys:', {k: v for k, v in rep['data'].items() if k not in ('says',)})
