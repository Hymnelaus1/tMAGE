"""E11 option D2: as D, but only vcm points where every MOS is saturated (nonsat == 0) and gain < 200 dB count."""
import json, numpy as np
from e11 import gain, R
AUTO={'FCO90':(0.58,1.2),'fcpm_90':(0.56,1.2),'tso1_90':(0.10,0.75),'tso2_90':(0.15,0.60)}
REF={'FCO90':62.04,'fcpm_90':74.27,'tso1_90':86.17,'tso2_90':83.77}
FILES={'FCO90':'knowledge/golden90/circuits/FCO90.json','fcpm_90':'circuits/fco/fcpm_90.card.json','tso1_90':'circuits/tso/tso1_90.card.json','tso2_90':'circuits/tso/tso2_90.card.json'}
out={}
for n,f in FILES.items():
    c=json.load(open(R/f)); lo,hi=AUTO[n]; xs=np.round(np.arange(lo,hi+1e-9,0.02),3)
    pts=[(float(x),)+gain(c,n+'_d2',float(x)) for x in xs]
    good=[(x,g) for x,g,b in pts if b==0 and g<200]
    m=max(g for _,g in good); ok=[x for x,g in good if g>=m-1]
    vd=round((min(ok)+max(ok))/2,3); gd,bad=gain(c,n+'_d2',vd)
    out[n]=dict(ref=REF[n],sat_range=(min(x for x,_ in good),max(x for x,_ in good)),flat=(min(ok),max(ok)),D2=(vd,round(gd,2),bad,abs(gd-REF[n])<=1 and bad==0),
                sat_mid=None)
    sm=round((out[n]['sat_range'][0]+out[n]['sat_range'][1])/2,3); gs,bs=gain(c,n+'_d2',sm); out[n]['sat_mid']=(sm,round(gs,2),bs,abs(gs-REF[n])<=1 and bs==0)
    print(n,out[n],flush=True)
json.dump(out,open('e11d2.json','w'),indent=1)
