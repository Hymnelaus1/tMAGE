"""E13 options on the TSO slew, step = tMAGE's own card ICMR (autocard, _tf1/_tf2 runs).
Criterion (written before): SR/limit in 0.85-1.2 and pair_steer <= 0.2, on all three circuits.
  now : window 20-80 % of output swing from the edge
  A   : window starts 2 ns after the edge (golden TSO deck)
  B   : step = vcm +- sqrt(2)*Vov-ish, here vcm +- 0.15 V"""
import json,sys,re
from pathlib import Path
sys.path.insert(0,'/home/hym/tmagev3/engine'); import methods as M, sim
R=Path('/home/hym/tmagev3'); LIB=".lib '/opt/synopsys/edk/SAED90nm_PDK_10222017/hspice/SAED90nm.lib' TT_12"
AUTO={'TSO90':(0.06,0.72,0.39),'tso1_90':(0.10,0.75,0.43),'tso2_90':(0.15,0.60,0.375)}
F={'TSO90':'knowledge/golden90/circuits/TSO90.json','tso1_90':'circuits/tso/tso1_90.card.json','tso2_90':'circuits/tso/tso2_90.card.json'}
wd=Path('/home/hym/tmagev3/validation/after_e11e13/w2/e13w'); wd.mkdir(exist_ok=True); out={}
for n,f in F.items():
    c=json.load(open(R/f)); lo,hi,vcm=AUTO[n]; c['icmr']=[lo,hi]; c['bias']['vcm']=vcm
    dut=(R/c['dut_file']).read_text(); out[n]={}
    for opt,(vl,vh,skip) in {'suggest':(M.suggestions(c)['vl'],M.suggestions(c)['vh'],0)}.items():
        p=M.resolve('tran_slew',{'vl':vl,'vh':vh},c); (body,meas),p=M.build('tran_slew',c,c['subckt'],p)
        if skip:
            td=M.TD; tf=M.TD+M.PW_SLEW
            meas=meas.replace("from='t20' to='t80'",f"from='max(t20,{td+skip:g})' to='t80'").replace("from='f80' to='f20'",f"from='max(f80,{tf+skip:g})' to='f20'")
        extra="iib ibx 0 20u\n" if 'bias_current' in c['roles'].values() else ""
        tag=f"{n}_{opt}"; (wd/f"{tag}.sp").write_text(f"* e13\n{LIB}\n{dut}\n{body}\n{meas}\n.end\n")
        sim.run_hspice(wd,f"{tag}.sp"); v=sim.read_measures(wd,tag)
        q=v['slewrate']/v['sr_lim'] if v.get('sr_lim') else None; st=v.get('pair_steer')
        out[n][opt]=dict(step=(round(vl,3),round(vh,3)),sr=round(v['slewrate']/1e6,2),lim=round(v['sr_lim']/1e6,2),ratio=round(q,3),steer=round(st,3),pass_=bool(0.85<=q<=1.2 and st<=0.2))
        print(n,opt,out[n][opt],flush=True)
json.dump(out,open('/home/hym/tmagev3/validation/after_e11e13/w2/e13_after.json','w'),indent=1)
