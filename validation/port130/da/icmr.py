import sys,json; from lib import *
import numpy as np
from concurrent.futures import ThreadPoolExecutor
dut,sub,base,mode=sys.argv[1:5]   # mode fol|cm
lo=float(sys.argv[5]) if len(sys.argv)>5 else 0.0
hi=float(sys.argv[6]) if len(sys.argv)>6 else 1.2
def one(v):
    inn="vout" if mode=='fol' else "vcm_n"
    extra="" if mode=='fol' else "vn vcm_n 0 %.3f\n"%v
    deck=f"* icmr\n{HDR}.include '/home/hym/tmagev3/circuits/da130/{dut}.inc'\nvdd vdd 0 1.2\nvss vss 0 0\nvcm vinp 0 {v:.3f}\n{extra}xdut vinp {inn} vout vdd vss {sub}\ncl vout 0 1p\n.op\n.end\n"
    lis=run(f"icmr_{v:.2f}",deck,base+"/icmr")
    op=parse_op(lis); worst=9;bad=[]
    for e,t in op.items():
        if 'vds' not in t or e.endswith('iref'): continue
        m=abs(num(t['vds']))-abs(num(t['vdsat']))
        if t['region']!='Saturation': m=min(m,-1)
        if m<0.05: bad.append(e)
        worst=min(worst,m)
    return v,worst,bad
vs=np.arange(lo,hi+1e-9,0.025)
with ThreadPoolExecutor(6) as ex: r=list(ex.map(one,vs))
good=[v for v,w,b in r if not b]
for v,w,b in r: print(f"{v:.3f} margin={w*1000:.0f}mV bad={b}")
print("ICMR",min(good) if good else None,max(good) if good else None)
