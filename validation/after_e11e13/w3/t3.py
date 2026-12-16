import sys, json, re, subprocess
sys.path[:0]=["/home/hym/tmagev3","/home/hym/tmagev3/engine"]
from engine import autocard, methods
import cardgen
exec(open("../t2.py").read().split("card=autocard")[0].split("from engine import autocard")[1])
card=autocard.build(ctx,".",L(),pm)
hdr=[".option nomod nopage post=0 measdgt=7",".temp 25",".lib '/opt/synopsys/edk/SAED90nm_PDK_10222017/hspice/SAED90nm.lib' TT_12", ".inc '/home/hym/tmagev3/circuits/fco/fcpml_90.inc'"]
for tid in ("ac_loop","cmrr"):
    try:
        (deck,meas),p=methods.build(tid,card,"fcpml_90",{"servo":True})
    except Exception as e:
        print(tid,"build err",repr(e)); continue
    print(tid,"params",p)
    txt="\n".join(hdr)+"\n"+deck+"\n"+meas+"\n.option post=0\n.end\n"
    open(tid+".sp","w").write(txt)
    cardgen.run_hspice(".",tid,txt)
    lis=open(tid+".lis",errors="replace").read()
    print(re.findall(r"^\s*(gain|bw|ugf|phase_margin|ad_db|acm_db|avdd_db|cmrr|psrr)\s*=\s*([-+0-9.eE]+)",lis,re.M|re.I))
