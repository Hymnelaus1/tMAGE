"""E14 slew options (criteria in docs/recommendations_log.md E14, written before). Outside the engine."""
import json,sys,glob
from pathlib import Path
sys.path.insert(0,'/home/hym/tmagev3/engine'); import methods as M, sim
R=Path('/home/hym/tmagev3'); LIB=".lib '/opt/synopsys/edk/SAED90nm_PDK_10222017/hspice/SAED90nm.lib' TT_12"
RUNS={'TSO90':'212127','tso1_90':'212703','tso2_90':'212953','FCO90':'212416','fcpm_90':'213242','fcpml_90':'213531'}
TOPO={'TSO90':'tso','tso1_90':'tso','tso2_90':'tso','FCO90':'fco','fcpm_90':'fco','fcpml_90':'fco'}
wd=Path(__file__).parent/'work'; wd.mkdir(exist_ok=True)
def card(n):
    d=glob.glob(str(R/f'runs/v3m_20261216_{RUNS[n]}_*after_e11e13*'))[0]
    return json.load(open(d+'/card.json'))
def steps(c,kind,val,vcm):
    lo,hi=c['icmr']; vdd=c['bias']['vdd']; vss=c['bias'].get('vss',0.0)
    if kind=='tso_half': return max(vss,vcm-val),min(vdd,vcm+val)
    if kind=='tso_icmr': return max(lo,vcm-val),min(hi,vcm+val)
    if kind=='fco_ext': return max(vss,lo-val),min(vdd,hi+val)
def run(n,kind,val,vcmtag):
    c=card(n); lo,hi=c['auto']['vcm_track_range']
    vcm=c['bias']['vcm'] if vcmtag=='card' else round(lo+0.65*(hi-lo),3)
    c['bias']['vcm']=vcm
    vl,vh=steps(c,kind,val,vcm)
    p=M.resolve('tran_slew',{'vl':vl,'vh':vh},c); (body,meas),p=M.build('tran_slew',c,c['subckt'],p)
    dut=(R/c['dut_file']).read_text()
    tag=f"{n}_{kind}{val}_{vcmtag}".replace('.','p')
    (wd/f"{tag}.sp").write_text(f"* e14\n{LIB}\n{dut}\n{body}\n{meas}\n.end\n")
    sim.run_hspice(wd,f"{tag}.sp"); v=sim.read_measures(wd,tag)
    q=v['slewrate']/v['sr_lim']; st=v.get('pair_steer')
    r=dict(circuit=n,option=f"{kind}={val}",vcm_mode=vcmtag,vcm=vcm,step=(round(vl,3),round(vh,3)),sr=round(v['slewrate']/1e6,2),sr_avg=round(v['sr_avg']/1e6,2),lim=round(v['sr_lim']/1e6,2),ratio=round(q,4),steer=round(st,3),itail_uA=round(v['itail']*1e6,2),vout=(round(v['vout_lo'],3),round(v['vout_hi'],3)),
      idev={k:round(x*1e6,2) for k,x in v.items() if k.startswith('i_')},pass_=bool(0.90<=q<=1.20 and st<=0.2))
    print(r,flush=True); return r
if __name__=='__main__':
    res=[]
    opts={'tso':[('tso_half',0.15),('tso_half',0.18),('tso_half',0.20),('tso_half',0.25),('tso_icmr',0.25)],'fco':[('fco_ext',0.10),('fco_ext',0.15),('fco_ext',0.20),('fco_ext',0.30)]}
    for n,t in TOPO.items():
        for k,v in opts[t]: res.append(run(n,k,v,'card'))
    json.dump(res,open('e14_slew.json','w'),indent=1)
