import os, re, subprocess, json, glob
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ENV = "source /home/hym/tmage/config/env.sh"
SUF = {'f':1e-15,'p':1e-12,'n':1e-9,'u':1e-6,'m':1e-3,'k':1e3,'x':1e6,'meg':1e6,'g':1e9,'t':1e12,'a':1e-18}
def num(s):
    s=s.strip()
    if s.lower() in ('failed','nan'): return None
    m=re.match(r'^([-+]?\d*\.?\d+(?:[eE][-+]?\d+)?)(meg|[fpnumkxgta])?$',s,re.I)
    if not m: return None
    v=float(m.group(1)); 
    if m.group(2): v*=SUF[m.group(2).lower()]
    return v
def run(deck, workdir=None):
    d=os.path.dirname(os.path.abspath(deck)); b=os.path.splitext(os.path.basename(deck))[0]
    for f in glob.glob(os.path.join(d,b+'.*')):
        if not f.endswith('.sp'): os.remove(f)
    r=subprocess.run(['bash','-c',f'{ENV} >/dev/null 2>&1; cd {d} && hspice -i {b}.sp -o {b} > {b}.stdout 2>&1'],capture_output=True,text=True)
    return parse(d,b)
def parse_meas(path):
    out={}
    if not os.path.exists(path): return out
    toks=[]
    for ln in open(path):
        if ln.startswith('$') or ln.upper().startswith('.TITLE'): continue
        toks+=ln.split()
    # header names first until tokens that look numeric appear in equal count
    n=len(toks)//2
    names=toks[:n]; vals=toks[n:]
    return {a:num(b) for a,b in zip(names,vals)}
def parse_op(lis):
    devs={}
    if not os.path.exists(lis): return devs
    L=open(lis,errors='ignore').read().split('\n')
    i=0
    while i<len(L):
        if L[i].startswith(' element') :
            # block
            names=L[i].split()[1:]
            sub=L[i-1].split()[1:] if L[i-1].startswith(' subckt') else ['']*len(names)
            rows={}; j=i+1
            while j<len(L) and L[j].strip():
                p=L[j].strip().split()
                key=L[j][:9].strip()
                if L[j].startswith('  gam eff'): key='gam eff'; p=L[j][10:].split()
                else: key=p[0]; p=p[1:]
                rows[key]=p; j+=1
            if 'region' not in rows: i=j; continue
            sub=sub+['']*len(names)
            for k,nm in enumerate(names):
                full=(sub[k]+'.' if sub[k] and sub[k]!='x' else '')+nm.split(':')[-1]
                d={}
                for key,p in rows.items():
                    if k<len(p): d[key]=p[k] if key in('region','model') else num(p[k])
                devs[full]=d
            i=j
        else: i+=1
    return devs
def parse(d,b):
    res={}
    for ext in ('mt0','ms0','ma0'):
        for f in sorted(glob.glob(os.path.join(d,f'{b}.{ext}*'))):
            res.update({k:v for k,v in parse_meas(f).items() if k not in('temper','alter#','tnom')})
    return {'meas':res,'op':parse_op(os.path.join(d,b+'.lis')),'lis_err':open(os.path.join(d,b+'.lis'),errors='ignore').read().count('error') if os.path.exists(os.path.join(d,b+'.lis')) else -1}
