"""E11 option D: sweep open-loop gain over vcm inside tMAGE's own ICMR (autocard of the _tf1 runs), take the middle of the region
where gain >= max - 1 dB. Same criterion as e11.py (within 1 dB of the reference, all MOS saturated)."""
import json, numpy as np
from e11 import gain, R, C   # re-runs e11 options too (fine, logged)
AUTO={'FCO90':(0.58,1.2),'fcpm_90':(0.56,1.2),'tso1_90':(0.10,0.75),'tso2_90':(0.15,0.60),'TSO90':(0.06,0.72)}
REF={'FCO90':62.04,'fcpm_90':74.27,'tso1_90':86.17,'tso2_90':83.77,'TSO90':84.98}
FILES={'FCO90':'knowledge/golden90/circuits/FCO90.json','fcpm_90':'circuits/fco/fcpm_90.card.json','tso1_90':'circuits/tso/tso1_90.card.json','tso2_90':'circuits/tso/tso2_90.card.json'}
out={}
for n,f in FILES.items():
    c=json.load(open(R/f)); lo,hi=AUTO[n]; xs=np.round(np.arange(lo,hi+1e-9,0.02),3)
    g=[gain(c,n+'_d',float(x))[0] for x in xs]; m=max(g); ok=[x for x,y in zip(xs,g) if y>=m-1]
    vd=round(float((min(ok)+max(ok))/2),3); gd,bad=gain(c,n+'_d',vd)
    mid=round((lo+hi)/2,3); gm,bm=gain(c,n+'_m',mid)
    out[n]=dict(ref=REF[n],now_mid=(mid,round(gm,2),bm,abs(gm-REF[n])<=1 and bm==0),D=(vd,round(gd,2),bad,abs(gd-REF[n])<=1 and bad==0),flat=(float(min(ok)),float(max(ok))))
    print(n,out[n])
json.dump(out,open('e11d.json','w'),indent=1)
