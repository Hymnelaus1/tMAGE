import json,re,glob
for d,g in (("TSO90","03_TSO"),("FCO90","04_FCO")):
    gold=json.load(open(f"/home/hym/tmagev3/knowledge/golden90/{g}/golden.json"))
    per={}
    for f in glob.glob(f"{d}/tb_*.lis"):
        t=open(f).read(); tb=f.split('/')[-1][:-4]
        S={'f':1e-15,'p':1e-12,'n':1e-9,'u':1e-6,'m':1e-3,'k':1e3,'x':1e6,'g':1e9,'':1}
        per[tb]={m.group(1):float(m.group(2))*S[m.group(3)] for m in re.finditer(r"\b([a-z0-9_]+)=\s*([-+]?[0-9.]+(?:e[-+]?\d+)?)([fpnumkxg]?)(?=\s|$)",t)}
    bad=0
    for k,v in gold.items():
        key=k.split('.')[-1]; tb=v['tb'][:-3]
        key={'pm_acloop_deg':'pm_deg','ugf_stb_hz':'ugf_hz','cl_bw3db_hz':'bw3db_hz'}.get(key,key)
        mv=per.get(tb,{}).get(key)
        if mv is None:
            for kk in (key,key.replace('_s','_s')):
                pass
            print("NOTFOUND",d,k,tb)
            continue
        gv=v['value']; r=(mv-gv)/abs(gv)*100 if gv else 0
        if abs(r)>0.01: bad+=1; print("DIFF",d,k,gv,mv,r)
    print(d,"done, diffs>0.01%:",bad)
