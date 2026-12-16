import json,re,subprocess,glob,os
from pathlib import Path
R=Path('/home/hym/tmagev3'); os.chdir('/home/hym/tmagev3/validation/after_e11e13/w4/ref')
def deck(c,vcm,tag):
    b=c['bias']; roles=c['roles']; subckt=c['subckt']
    vb={p:b['vbias'][p] for p in c['pins'] if roles[p]=='bias_voltage'} if isinstance(b.get('vbias'),dict) else {p:b['vbias'] for p in c['pins'] if roles[p]=='bias_voltage'}
    def inst(x,p,m,o,vd):
        mp={'input_pos':p,'input_neg':m,'output':o,'supply_pos':vd,'supply_neg':'0'}
        return f"x{x} "+" ".join(mp.get(roles[q]) or q for q in c['pins'])+f" {subckt}"
    L=[f"* {tag}",".lib '/opt/synopsys/edk/SAED90nm_PDK_10222017/hspice/SAED90nm.lib' TT_12",f".include '{R/c['dut_file']}'","vdd vdd 0 1.2","vdds vdds 0 1.2 ac 1"]
    L+=[f"v{k} {k} 0 {v}" for k,v in vb.items()]
    L+=[f"vcm cm 0 {vcm}","vp pd cm ac 0.5","vm md cm ac -0.5",inst('d','pd','fbd','od','vdd'),"lfd od fbd 1g","cfd fbd md 1g","cld od 0 1p",
     "vc pc cm ac 1",inst('c','pc','fbc','oc','vdd'),"lfc oc fbc 1g","cfc fbc pc 1g","clc oc 0 1p",
     inst('s','cm','fbs','os','vdds'),"lfs os fbs 1g","cfs fbs cm 1g","cls os 0 1p",
     ".op",".ac dec 20 1 1g",".meas ac ad find vdb(od) at=10",".meas ac acm find vdb(oc) at=10",".meas ac avdd find vdb(os) at=10",
     ".meas ac ugf when vdb(od)=0",".meas ac pm find vp(od) when vdb(od)=0",".option post=0",".end"]
    return "\n".join(L)+"\n"
res={}
for n,ref in [('FCO90',0.72),('fcpm_90',None),('tso1_90',None),('tso2_90',None),('fcpml_90',0.72)]:
    c=json.load(open(glob.glob(f'/home/hym/tmagev3/runs/v3m_20261216*_{n}after*/card.json')[0]))
    refc=json.load(open(R/{'FCO90':'knowledge/golden90/circuits/FCO90.json'}.get(n,f"circuits/{'fco' if 'fc' in n else 'tso'}/{n}.card.json")))
    vcms={'card':c['bias']['vcm'],'reference_card':refc['bias']['vcm']}
    res[n]={}
    for k,v in vcms.items():
        tag=f"{n}_{k}_{v}"; Path(tag+'.sp').write_text(deck(c,v,tag))
        subprocess.run(['hspice','-i',tag+'.sp','-o',tag],capture_output=True)
        lis=Path(tag+'.lis').read_text(errors='replace')
        m={a.lower():float(x) for a,x in re.findall(r"^\s*(ad|acm|avdd|ugf|pm)\s*=\s*([-+0-9.eE]+)",lis,re.M|re.I)}
        nons=sum(1 for l in re.findall(r"^\s*region\s+(.*)$",lis,re.M) for w in l.split() if w.lower() in('linear','cutoff','subth'))
        res[n][k]=dict(vcm=v,gain=round(m['ad'],2),cmrr=round(m['ad']-m['acm'],1),psrr=round(m['ad']-m['avdd'],1),ugf=round(m['ugf']/1e6,2),pm=round(180+m['pm'],1),nonsat=nons)
        print(n,k,res[n][k],flush=True)
json.dump(res,open('../refcheck.json','w'),indent=1)
