import sys,glob,json,math
sys.path.insert(0,'/home/hym/tmagev3')
from engine import cardgen as cg
out={}
for d in sorted(glob.glob('/home/hym/tmagev3/runs/v3m_20261216_2*after*_r1')):
    n=d.split('_')[-4] if False else None
    card=json.load(open(d+'/card.json')); n=card['id'] if 'id' in card else d
    sw,cols=cg.parse_dc_prints(open(d+'/work/autocard/icmr_track.lis',errors='replace').read())
    devs=sorted({k[1].split('.',1)[1] for k in cols if k[0]=='lx3'})
    res=cg.eval_sweep(None,None,devs,sw,cols)
    ic=cg.find_icmr(res)
    run=[r for r in res if ic['lo']-1e-9<=r['v']<=ic['hi']+1e-9 and not r['fails']]
    best=max(run,key=lambda r:r['worst'])
    out[card['subckt']]=dict(card_id=n,lo=ic['lo'],hi=ic['hi'],ok=ic['ok'],card_vcm=card['bias']['vcm'],card_range=card['auto'].get('vcm_track_range'),
       a6_vcm=best['v'],a6_margin=best['worst'],a6_dev=best['wdev'],
       margin_curve=[(r['v'],round(r['worst'],3),r['wdev']) for r in run][::5])
    print(card['subckt'],{k:v for k,v in out[card['subckt']].items() if k!='margin_curve'})
json.dump(out,open('tracking.json','w'),indent=1)
