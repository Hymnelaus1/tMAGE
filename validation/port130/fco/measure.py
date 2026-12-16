import sys,re,json,subprocess,os,math
import mk, optab
ENV="source ~/tmagev3/config/env.sh; "
def sh(d,t):
    subprocess.run(ENV+f"cd {d} && hspice {t}.sp -o {t} >{t}.out 2>&1",shell=True,executable='/bin/bash')
def meas(lis):
    r={}
    for l in open(lis):
        m=re.match(r'^\s*([a-z0-9_]+)=\s*(\S+)\s*$',l)
        if m:
            s=m.group(2); sc={'f':1e-15,'p':1e-12,'n':1e-9,'u':1e-6,'m':1e-3,'k':1e3,'x':1e6,'g':1e9}
            try: r[m.group(1)]=float(s[:-1])*sc[s[-1]] if s[-1] in sc else float(s)
            except: r[m.group(1)]=s
    return r
def icmr(key,v,vlo=0.2,vhi=1.2,step=0.025):
    pts=[];x=vlo
    while x<=vhi+1e-9:
        d=f"{key}/icmr"; os.makedirs(d,exist_ok=True)
        open(f"{d}/dut.inc","w").write(open(f"{key}/dut.inc").read())
        open(f"{d}/t.sp","w").write(mk.icmr(v,round(x,4)))
        sh(d,"t")
        o,b=optab.table(f"{d}/t.lis")
        vout=None
        for l in open(f"{d}/t.lis"):
            m=re.search(r'\+\d:vout\s+=\s*(\S+)',l)
            if m: pass
        pts.append((round(x,4),b))
        x+=step
    good=[p[0] for p in pts if not p[1]]
    return pts,good
def slew(key,v,lo,hi):
    d=f"{key}/slew"; os.makedirs(d,exist_ok=True)
    open(f"{d}/dut.inc","w").write(open(f"{key}/dut.inc").read())
    open(f"{d}/t.sp","w").write(mk.slew(v,lo,hi)); sh(d,"t")
    t=[];vo=[];ic=[]
    on=False
    for l in open(f"{d}/t.lis"):
        p=l.split()
        if len(p)==4:
            try:
                f=[parse(x) for x in p]
            except: continue
            if any(x is None for x in f): continue
            t.append(f[0]);vo.append(f[1]);ic.append(f[2])
    return t,vo,ic
def parse(s):
    sc={'f':1e-15,'p':1e-12,'n':1e-9,'u':1e-6,'m':1e-3,'k':1e3,'x':1e6,'g':1e9}
    try:
        return float(s[:-1])*sc[s[-1]] if s[-1] in sc else float(s)
    except: return None
def sr(t,vo,ic,lo,hi,cl=1e-12):
    # edges: rising 20n..120n, falling 120n..220n (t up to 200n)
    out={}
    for nm,(a,b) in {'rise':(20e-9,120e-9),'fall':(120e-9,200e-9)}.items():
        idx=[i for i in range(len(t)) if a<=t[i]<=b]
        vv=[vo[i] for i in idx]; 
        vstart=vv[0] if nm=='rise' else max(vv); vend=vv[-1] if nm=='rise' else vv[-1]
        if nm=='rise': v0=vo[min(i for i in range(len(t)) if t[i]>=19e-9)]; v1=vv[-1]
        else: v0=max(vv); v1=vv[-1]
        vl=v0+0.2*(v1-v0); vh=v0+0.8*(v1-v0)
        sel=[i for i in idx if min(vl,vh)<=vo[i]<=max(vl,vh)]
        d=[ic[i]/cl for i in sel]
        out[nm]=(max(d) if nm=='rise' else min(d))*1e-6
        out[nm+'_v']=(v0,v1)
    return out
