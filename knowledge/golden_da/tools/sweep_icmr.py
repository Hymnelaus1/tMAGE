#!/usr/bin/env python3
"""sweep_icmr.py <class_dir> : per-VCM .op (one deck, .alter), lists VCM where every MOSFET has |Vds|>=|Vdsat| and region Saturation."""
import sys, os, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lib import *
import gen
def parse_runs(lis):
    L = open(lis, errors='ignore').read().split('\n'); runs = []; cur = {}
    d = parse_op(lis)  # fallback not used
    i = 0
    while i < len(L):
        if L[i].startswith(' element'):
            names = L[i].split()[1:]; j = i + 1; rows = {}
            while j < len(L) and L[j].strip():
                if L[j].startswith('  gam eff'): rows['gam eff'] = L[j][10:].split()
                else:
                    p = L[j].strip().split(); rows[p[0]] = p[1:]
                j += 1
            if 'region' in rows:
                sub = L[i-1].split()[1:] if L[i-1].startswith(' subckt') else ['']*len(names)
                for k, nm in enumerate(names):
                    full = sub[k] + '.' + nm.split(':')[-1]
                    dev = {key: (p[k] if key in ('region', 'model') else num(p[k])) for key, p in rows.items() if k < len(p)}
                    if full in cur: runs.append(cur); cur = {}
                    cur[full] = dev
            i = j
        else: i += 1
    if cur: runs.append(cur)
    return runs
if __name__ == '__main__':
    cid = sys.argv[1]; c = dict(gen.CFG[cid]); c['id'] = cid
    step = 0.01; vl = [round(0.0 + step * k, 2) for k in range(0, 121)]
    fol = len(sys.argv) > 2 and sys.argv[2] == 'follower'
    p = os.path.join(gen.ROOT, cid, '_fol_op.sp' if fol else '_icmr_op.sp')
    open(p, 'w').write(gen.follower_op(c, vl) if fol else gen.icmr_op(c, vl))
    run(p)
    runs = parse_runs(p[:-3] + '.lis')
    rows = []
    for v, r in zip(vl, runs):
        marg = {k: abs(d['vds']) - abs(d['vdsat']) for k, d in r.items()}
        ok = all(d['region'] == 'Saturation' for d in r.values()) and all(m >= 0 for m in marg.values())
        worst = min(marg, key=marg.get)
        rows.append({'vcm': v, 'ok': ok, 'worst': worst, 'margin': marg[worst], 'regions': {k: d['region'] for k, d in r.items()}})
    okv = [r['vcm'] for r in rows if r['ok']]
    # longest contiguous run
    best = []; cur = []
    for r in rows:
        if r['ok']: cur.append(r['vcm'])
        else:
            if len(cur) > len(best): best = cur
            cur = []
    if len(cur) > len(best): best = cur
    out = {'n_runs': len(runs), 'icmr_low': best[0] if best else None, 'icmr_high': best[-1] if best else None,
           'mid': round((best[0] + best[-1]) / 2, 3) if best else None, 'rows': rows}
    for r_ in out['rows']: r_.pop('regions', None); r_['margin'] = round(r_['margin'], 4)
    json.dump(out, open(os.path.join(gen.ROOT, cid, 'sweep_follower.json' if fol else 'sweep_icmr.json'), 'w'), indent=1)
    print(cid, 'follower' if fol else 'balanced', len(runs), 'runs', 'range', out['icmr_low'], out['icmr_high'], 'mid', out['mid'])
    for r in rows[::5]: print(r['vcm'], r['ok'], r['worst'], round(r['margin'], 3))
