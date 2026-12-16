#!/usr/bin/env python3
"""runall.py [class ...] : run every tb_*.sp of the classes and store results/<tb>.json (meas, op, sat check)."""
import sys, os, json, glob
from lib import *
from runc import sat_check
import gen
for cid in sys.argv[1:] or list(gen.CFG):
    os.makedirs(f'{ROOT}/{cid}/_res', exist_ok=True)
    for sp in sorted(glob.glob(f'{ROOT}/{cid}/tb_*.sp')):
        tb = os.path.basename(sp)[:-3]
        r = run(sp)
        r['satbad'] = sat_check(cid, tb, r)
        json.dump(r, open(f'{ROOT}/{cid}/_res/{tb}.json', 'w'), indent=1)
        print(cid, tb, 'sat-violations' if r['satbad'] else 'ok', r['satbad'] or '', 'nmeas', len(r['meas']), 'fail' if any(v is None for v in r['meas'].values()) else '')
