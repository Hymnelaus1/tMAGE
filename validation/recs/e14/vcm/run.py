import json,re,subprocess,glob,sys
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0,'/home/hym/tmagev3')
from engine import cardgen as cg
R=Path('/home/hym/tmagev3'); W=Path('/home/hym/tmagev3/validation/recs/e14/vcm/work')
trk=json.load(open('/home/hym/tmagev3/validation/recs/e14/vcm/tracking.json'))
CIR={'FCO90':('fco_sedra','knowledge/golden90/circuits/FCO90.json'),'fcpm_90':('fcpm_90','circuits/fco/fcpm_90.card.json'),
 'tso1_90':('tso1_90','circuits/tso/tso1_90.card.json'),'tso2_90':('tso2_90','circuits/tso/tso2_90.card.json'),
 'TSO90':('tso','knowledge/golden90/circuits/TSO90.json'),'fcpml_90':('fcpml_90','circuits/fco/fcpml_90.card.json')}
REF={'FCO90':62.04,'fcpm_90':74.27,'tso1_90':86.17,'tso2_90':83.77,'TSO90':84.98,'fcpml_90':81.79}
def card_of(n):
    key=CIR[n][0]
    for d in glob.glob('/home/hym/tmagev3/runs/v3m_20261216_2*after*_r1'):
        c=json.load(open(d+'/card.json'))
        if c['subckt']==key: return c,d
def deck(c,d,vcm,tag):
    b=c['bias']; roles=c['roles']; subckt=c['subckt']
    vb={p:b['vbias'][p] for p in c['pins'] if roles[p]=='bias_voltage'} if isinstance(b.get('vbias'),dict) else {}
    ib={p:b['ibias'] for p in c['pins'] if roles[p]=='bias_current'}
    def inst(x,p,m,o,vd):
        mp={'input_pos':p,'input_neg':m,'output':o,'supply_pos':vd,'supply_neg':'0'}
        return f"x{x} "+" ".join(mp.get(roles[q]) or (q+'_'+x if q in ib else q) for q in c['pins'])+f" {subckt}"
    L=[f"* {tag}",".lib '/opt/synopsys/edk/SAED90nm_PDK_10222017/hspice/SAED90nm.lib' TT_12",f".include '{d}/circuit.sp'","vdd vdd 0 1.2","vdds vdds 0 1.2 ac 1"]
    L+=[f"v{k} {k} 0 {v}" for k,v in vb.items()]
    for k,v in ib.items(): L+=[f"ib_{k}_{x} {k}_{x} 0 {v}" for x in 'dcs']   # sink from pin to vss, one per instance
    L+=[f"vcm cm 0 {vcm}","vp pd cm ac 0.5","vm md cm ac -0.5",inst('d','pd','fbd','od','vdd'),"lfd od fbd 1g","cfd fbd md 1g","cld od 0 1p",
     "vc pc cm ac 1",inst('c','pc','fbc','oc','vdd'),"lfc oc fbc 1g","cfc fbc pc 1g","clc oc 0 1p",
     inst('s','cm','fbs','os','vdds'),"lfs os fbs 1g","cfs fbs cm 1g","cls os 0 1p",
     ".op",".ac dec 20 1 1g",".meas ac ad find vdb(od) at=10",".meas ac acm find vdb(oc) at=10",".meas ac avdd find vdb(os) at=10",
     ".meas ac ugf when vdb(od)=0",".meas ac pm find vp(od) when vdb(od)=0",".option post=0",".end"]
    return "\n".join(L)+"\n"
def sim(n,vcm):
    c,d=card_of(n); tag=f"{n}_{vcm:.3f}"; p=W/tag
    (W/(tag+'.sp')).write_text(deck(c,d,vcm,tag))
    subprocess.run(['bash','-c',f'source {cg.ENV_SH} >/dev/null 2>&1; cd {W} && hspice -i {tag}.sp -o {tag} > {tag}.out 2>&1'])
    lf=Path(str(p)+'.lis')
    if not lf.exists(): return dict(vcm=vcm,error='no lis')
    lis=lf.read_text(errors='replace')
    if 'license' in lis.lower() and 'error' in lis.lower() and 'ad' not in lis: return dict(vcm=vcm,error='license')
    m={}
    for a,x in re.findall(r"^\s*(ad|acm|avdd|ugf|pm)\s*=\s*(\S+)",lis,re.M|re.I):
        try: m[a.lower()]=cg.hs_number(x)
        except Exception: pass
    if 'ad' not in m: return dict(vcm=vcm,error='no meas: '+' | '.join([l for l in lis.splitlines() if 'error' in l.lower()][:2]))
    # region of instance d only: blocks "subckt ... xd" ; fallback: count over all instances / 3
    regs=re.findall(r"^\s*region\s+(.*)$",lis,re.M)
    allr=[w.lower() for l in regs for w in l.split()]
    nons=sum(1 for w in allr if w in('linear','cutoff','subth')); tot=len(allr)
    return dict(vcm=vcm,gain=round(m['ad'],2),cmrr=round(m['ad']-m['acm'],1),psrr=round(m['ad']-m['avdd'],1),
      ugf=round(m.get('ugf',0)/1e6,2),pm=round(180+m['pm'],1) if 'pm' in m else None,nonsat_all3=nons,nmos_all3=tot)
if __name__=='__main__':
    jobs=[];opts={}
    for n in CIR:
        t=trk[CIR[n][0]]; lo,hi=t['lo'],t['hi']; o={}
        for k,f in [('a1',0.5),('a2',0.6),('a3',0.65),('a4',0.7),('a5',0.75)]: o[k]=round(lo+f*(hi-lo),2)
        o['a6']=round(t['a6_vcm'],2)
        o['b']=json.load(open(R/CIR[n][1]))['bias']['vcm']
        o['card_now']=t['card_vcm']
        opts[n]=o
    todo={(n,v) for n in opts for v in opts[n].values()}
    with ThreadPoolExecutor(6) as ex: out=dict(zip(sorted(todo),ex.map(lambda a:sim(*a),sorted(todo))))
    res={n:{k:dict(out[(n,v)],ref_gain=REF[n]) for k,v in opts[n].items()} for n in opts}
    json.dump(dict(options=opts,results=res,tracking={CIR[n][0]:{k:v for k,v in trk[CIR[n][0]].items() if k!='margin_curve'} for n in CIR}),open('/home/hym/tmagev3/validation/recs/e14/vcm/results.json','w'),indent=1)
    for n in res:
        for k,r in res[n].items(): print(n,k,r)
