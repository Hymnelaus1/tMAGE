import json,sys
from e14_slew import *
res=[]
for n in TOPO:
    ops=[('tso_half',0.25),('tso_half',0.20)] if TOPO[n]=='tso' else [('fco_ext',0.20),('fco_ext',0.30)]
    for k,v in ops: res.append(run(n,k,v,'vcm65'))
json.dump(res,open('e14_slew_vcm65.json','w'),indent=1)
