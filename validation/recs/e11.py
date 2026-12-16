"""E11 options, measured with an independent open-loop deck (servo 1G, 1 V diff AC), gain at 10 Hz, all-MOS regions.
Criterion (written before): option passes if gain within 1 dB of the reference (FCO90 golden 62.04 dB; fcpm_90 worker/opus deck 74.27 dB)
and every MOS saturated, on BOTH circuits."""
import json,re,subprocess
from pathlib import Path
R=Path('/home/hym/tmagev3'); LIB=".lib '/opt/synopsys/edk/SAED90nm_PDK_10222017/hspice/SAED90nm.lib' TT_12"
C={'FCO90':('knowledge/golden90/circuits/FCO90.json',62.04),'fcpm_90':('circuits/fco/fcpm_90.card.json',74.27)}
def inst(c,p,m,o):
    mp={'input_pos':p,'input_neg':m,'output':o,'supply_pos':'vdd','supply_neg':'0'}; return "x1 "+" ".join(mp[c['roles'][q]] for q in c['pins'])+" "+c['subckt']
def run(tag,lines):
    Path(tag+'.sp').write_text("* e11\n"+LIB+"\n"+"\n".join(lines)+"\n.end\n"); subprocess.run(['hspice','-i',tag+'.sp','-o',tag],capture_output=True); return Path(tag+'.lis').read_text(errors='replace')
def gain(c,n,vcm,vref=None):
    # vref: DC level the servo holds the output at (None = output held at vcm, as tMAGE does now)
    L=[f".include '{R/c['dut_file']}'","vdd vdd 0 1.2",f"vcm cm 0 {vcm}","vp p cm ac 0.5","vm mm cm ac -0.5",inst(c,'p','fb','out'),"cl out 0 1p"]
    if vref is None: L+=["lf out fb 1g","cf fb mm 1g"]
    else: L+=[f"vr r 0 {vref}","ef e 0 out r 1","lf e fb2 1g","cf fb2 0 1g","ex fb mm fb2 0 1"]  # servo forces out=vref via feedback on vinn
    L+=[".op",".ac dec 10 1 1meg",".meas ac g find vdb(out) at=10"]
    lis=run(f"{n}_{vcm}_{vref}",L); g=float(re.search(r"^\s*g\s*=\s*([-+0-9.eE]+)",lis,re.M).group(1))
    bad=sum(w.lower() in('linear','cutoff') for l in re.findall(r"^\s*region\s+(.*)$",lis,re.M) for w in l.split())
    return g,bad
def outrange(c,n):
    # follower DC sweep: output range where |vout - vin| < 10 mV
    lis=run(n+"_fol",[f".include '{R/c['dut_file']}'","vdd vdd 0 1.2","vin in 0 0.6",inst(c,'in','out','out'),".dc vin 0 1.2 0.01",".print dc v(out)"])
    def num(s): return float(s[:-1])*1e-3 if s.endswith('m') else float(s)
    pts=[(num(a),num(b)) for a,b in re.findall(r"^\s*([0-9.]+m?)\s+([-0-9.]+m?)\s*$",lis,re.M)]
    ok=[x for x,y in pts if abs(x-y)<0.01]; return (min(ok),max(ok)) if ok else None
res={}
for n,(f,ref) in C.items():
    c=json.load(open(R/f)); lo,hi=c['icmr']; o=outrange(c,n)
    va=round((max(lo,o[0])+min(hi,o[1]))/2,3)
    opts={'now (mid ICMR, out=vcm)':gain(c,n,round((lo+hi)/2,3)),
          f'A (mid ICMR∩out range {o[0]:.2f}-{o[1]:.2f} = {va})':gain(c,n,va),
          'B (mid ICMR, out held at VDD/2)':gain(c,n,round((lo+hi)/2,3),0.6),
          'card vcm (designer)':gain(c,n,c['bias']['vcm'])}
    res[n]={k:dict(gain=round(g,2),nonsat=b,pass_=abs(g-ref)<=1 and b==0) for k,(g,b) in opts.items()}
    print(n,'ref',ref); [print('   ',k,v) for k,v in res[n].items()]
json.dump(res,open('e11.json','w'),indent=1)
