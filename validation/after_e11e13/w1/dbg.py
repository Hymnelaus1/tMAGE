import sys,os
sys.path.insert(0,'/home/hym/tmagev3/engine')
import cardgen as cg
lis=open('new/fcpm_90/icmr_track.lis',errors='replace').read()
sw,cols=cg.parse_dc_prints(lis)
print(len(sw))
import json
c=json.load(open('new/fcpm_90.card.json'))
devs=[d['name'] for d in c['auto']['devices']]
for k in range(0,len(sw),6):
    s=[]
    for d in devs:
        try:
            m=cols[('lx3','xdut.'+d)][k]-abs(cols[('lv10','xdut.'+d)][k]); s.append('%s:%.2f'%(d,m))
        except KeyError: pass
    print(round(sw[k],2),' '.join(s))
