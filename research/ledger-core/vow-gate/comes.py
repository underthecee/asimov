import json, sys
# list every contract a villager's reply booked (vow or bring), with the player's line and the reply
def load(p):
    ev = [json.loads(l) for l in open(p)]
    return {e['id']: e for e in ev}, ev
for path in sys.argv[1:]:
    byid, ev = load(path)
    for e in ev:
        if e['kind'] != 'contract':
            continue
        d = e['data']
        src = d.get('vow') or d.get('bring')
        if src is None:
            continue
        rep = byid[src]
        # the reply cites the answer's mind event; the answer cites the said event (occasion)
        said = None
        q = [rep['id']]
        seen = set()
        while q:
            x = q.pop()
            if x in seen or x not in byid: continue
            seen.add(x)
            if byid[x]['kind'] == 'said':
                said = byid[x]; break
            q.extend(byid[x].get('parents', []))
        # the mind event that read it
        mv = [byid[p] for p in e['parents'] if p in byid and byid[p]['kind'] in ('mind_vow','mind_bring')]
        out = mv[0]['mind'].get('raw_output') if mv else None
        print(json.dumps({'log': path.split('/')[-1], 'cid': e['id'], 'tick': e['tick'], 'kind': 'vow' if d.get('vow') else 'bring',
                          'line': said['data']['text'] if said else None, 'reply': rep['data'].get('says'),
                          'gives': rep['data'].get('gives'), 'clauses': d['clauses'], 'read': out}))
