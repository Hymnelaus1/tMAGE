import sys,os,re
from lib import *
def sat_check(cid,tb,r):
    t=open(f'{ROOT}/{cid}/{tb}.sp').read()
    m=re.search(r'EXPECT_SAT:\s*(\S+)',t); bad=[]
    if not m or m.group(1)=='none': return None
    for n in m.group(1).split(','):
        d=r['op'].get(n)
        if d is None: bad.append(n+':missing'); continue
        if d['region']!='Saturation' or abs(d['vds'])<abs(d['vdsat']): bad.append(f"{n}:{d['region']} vds-vdsat={abs(d['vds'])-abs(d['vdsat']):.3f}")
    return bad
if __name__=='__main__':
    cid=sys.argv[1]
    for tb in sys.argv[2:]:
        r=run(f'{ROOT}/{cid}/{tb}.sp')
        print('==',cid,tb,'SATBAD',sat_check(cid,tb,r)); print({k:(float("%.6g"%v) if v is not None else None) for k,v in r['meas'].items()})
