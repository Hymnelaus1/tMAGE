#!/usr/bin/env python3
"""Per circuit x model summary of validation/compare_last.json (run compare.py first)."""
import json, collections, sys
d = json.load(open('/home/hym/tmagev3/validation/compare_last.json'))
t = collections.defaultdict(lambda: dict(n=0, ok=0, p=0, m=0, s=[], wrong=collections.Counter(), src=collections.Counter()))
for r in d:
    x = t[(r['ver'], r['model'], r['circuit'])]
    x['n'] += 1; x['ok'] += r['ok']; x['p'] += r['pass']; x['m'] += 9; x['s'].append(r['s'])
    for k, v in r['metrics'].items():
        if v[1] is False: x['wrong'][k] += 1
        if v[0] is None and r['ok']: x['wrong'][k + '(missing)'] += 1
    for s in r['sources'].values(): x['src'][s] += 1
tot = collections.defaultdict(lambda: [0, 0, 0, 0, []])
for k, x in sorted(t.items()):
    print(f"{k[0]} {k[1]:18s} {k[2]:13s} runs {x['ok']}/{x['n']}  metrics {x['p']}/{x['m']}  {sum(x['s'])/len(x['s']):4.0f}s  wrong {dict(x['wrong'])}  src {dict(x['src'])}")
    T = tot[(k[0], k[1])]; T[0] += x['ok']; T[1] += x['n']; T[2] += x['p']; T[3] += x['m']; T[4] += x['s']
print()
for k, T in sorted(tot.items()):
    print(f"TOTAL {k[0]} {k[1]:18s} runs {T[0]}/{T[1]}  metrics {T[2]}/{T[3]} ({100*T[2]/T[3]:.0f}%)  mean {sum(T[4])/len(T[4]):.0f}s")
