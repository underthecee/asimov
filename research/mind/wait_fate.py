import json, sys, gzip, collections
for p in sys.argv[1:]:
    op = gzip.open if p.endswith('.gz') else open
    ev = [json.loads(l) for l in op(p, 'rt')]
    held = collections.defaultdict(list)   # villager -> [(when, who, set_event)]
    cap = 4
    fate = collections.Counter()
    for e in ev:
        a, d = e['actor'], e['data']
        if e['kind'] == 'life' and ('waits' in d or 'wait' in d):
            for w in (d.get('waits') or [d.get('wait')]):
                key = (w['when'], w['who'])
                old = [x for x in held[a] if (x[0], x[1]) == key]
                if old:
                    fate['replaced silently (same moment)'] += len(old)
                held[a] = [x for x in held[a] if (x[0], x[1]) != key] + [(w['when'], w['who'], w['event'])]
                if len(held[a]) > cap:
                    fate['cut silently (over 4 held)'] += len(held[a]) - cap
                    held[a] = held[a][-cap:]
                fate['set'] += 1
        elif e['kind'] == 'life' and 'lapsed' in d:
            n = len(d['lapsed'])
            fate['lapsed (2 days, logged)'] += n
            held[a] = [x for x in held[a] if x[2] not in d['lapsed']]
        elif e['kind'] == 'trigger' and d.get('when') != 'tension':
            fate['fired'] += 1
            held[a] = [x for x in held[a] if not (x[0] == d['when'] and x[1] == d['who'])]
    fate['still held at end'] = sum(len(v) for v in held.values())
    print(p, dict(fate))
