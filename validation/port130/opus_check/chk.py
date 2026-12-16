import json,re,subprocess,sys,math
from pathlib import Path
R=Path('/home/hym/tmagev3')
C={'tso1_90':'tso','tso2_90':'tso','fcpm_90':'fco','fcpml_90':'fco','amp_90':'da130'}
out={}
for n,d in C.items():
    c=json.load(open(R/f'circuits/{d}/{n}.card.json')); b=c['bias']; vcm=b['vcm']
    extra=[k for k in c['pins'] if k not in('vinp','vinn','vout','vdd','vss')]
    def inst(x,p,m,o,vd):
        m_={'vinp':p,'vinn':m,'vout':o,'vdd':vd,'vss':'0'}; m_.update({k:k for k in extra})
        return f"x{x} "+" ".join(m_[k] for k in c['pins'])+f" {c['subckt']}"
    L=[f"* check {n}",".lib '/opt/synopsys/edk/SAED90nm_PDK_10222017/hspice/SAED90nm.lib' TT_12",f".include '{R/c['dut_file']}'",
       "vdd vdd 0 1.2","vdds vdds 0 1.2 ac 1"]+[f"v{k} {k} 0 {b[k]}" for k in extra]+[
       f"vcm cm 0 {vcm}",
       # D: differential, servo holds dc
       "vp pd cm ac 0.5", "vm md cm ac -0.5", inst('d','pd','fbd','od','vdd'), "lfd od fbd 1g","cfd fbd md 1g","cld od 0 1p",
       # C: common mode
       "vc pc cm ac 1", inst('c','pc','fbc','oc','vdd'),"lfc oc fbc 1g","cfc fbc pc 1g","clc oc 0 1p",
       # S: supply
       inst('s','cm','fbs','os','vdds'),"lfs os fbs 1g","cfs fbs cm 1g","cls os 0 1p",
       ".op",".ac dec 20 1 1g",".meas ac ad find vdb(od) at=10",".meas ac acm find vdb(oc) at=10",".meas ac avdd find vdb(os) at=10",
       ".meas ac ugf when vdb(od)=0",".meas ac pm find vp(od) when vdb(od)=0",".option post=0",".end"]
    Path(n+'.sp').write_text("\n".join(L)+"\n")
    subprocess.run(['hspice','-i',n+'.sp','-o',n],capture_output=True)
    lis=Path(n+'.lis').read_text(errors='replace')
    m={k.lower():float(v) for k,v in re.findall(r"^\s*(ad|acm|avdd|ugf|pm)\s*=\s*([-+0-9.eE]+)",lis,re.M|re.I)}
    # regions in copy d
    reg=re.findall(r"^\s*region\s+(.*)$",lis,re.M)
    nonsat=sum(1 for l in reg for w in l.split() if w.lower() in('linear','cutoff','subth'))
    out[n]=dict(gain=m.get('ad'),cmrr=m.get('ad',0)-m.get('acm',0),psrr=m.get('ad',0)-m.get('avdd',0),ugf=m.get('ugf'),pm=180+m['pm'] if 'pm' in m else None,nonsat_regions=nonsat)
    print(n,{k:(round(v,2) if isinstance(v,float) and abs(v)<1e5 else v) for k,v in out[n].items()})
json.dump(out,open('opus_check.json','w'),indent=1)
