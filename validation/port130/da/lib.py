import re,subprocess,os
HDR=".option post=2 measdgt=7\n.temp 25\n.include '/home/hym/tmagev3/knowledge/golden90/common/saed90_tt12.inc'\n"
def run(name,deck,d):
    os.makedirs(d,exist_ok=True)
    p=f"{d}/{name}.sp"; open(p,'w').write(deck)
    subprocess.run(f"source ~/tmagev3/config/env.sh; cd {d}; hspice -i {name}.sp -o {name} >/dev/null 2>&1",shell=True,executable='/bin/bash')
    return open(f"{d}/{name}.lis",errors='ignore').read()
def parse_op(lis):
    # returns dict elem-> dict
    out={}
    lines=lis.split('\n')
    i=0
    while i<len(lines):
        if lines[i].strip().startswith('element') and 'subckt' in lines[i-1] and i+2<len(lines) and 'model' in lines[i+1]:
            names=[x.split(':')[-1] for x in lines[i].split()[1:]]
            j=i+1
            tab={}
            while j<len(lines) and lines[j].strip():
                t=lines[j].split(); k=t[0]; v=t[1:]
                if k=='gam': k='gam eff'; v=t[2:]
                tab[k]=v; j+=1
            for n,nm in enumerate(names):
                out.setdefault(nm,{})
                for k,v in tab.items():
                    if n<len(v): out[nm][k]=v[n]
            i=j
        i+=1
    return out
def num(s):
    s=s.strip(); m={'f':1e-15,'p':1e-12,'n':1e-9,'u':1e-6,'m':1e-3,'k':1e3,'x':1e6,'g':1e9}
    if s[-1] in m and not s[-1].isdigit(): return float(s[:-1])*m[s[-1]]
    return float(s)
def meas(lis):
    d={}
    for mm in re.finditer(r'^\s*([a-z0-9_]+)\s*=\s*([-+0-9.eE]+[a-z]?)\s*(?:targ|trig|$)',lis,re.M):
        pass
    for mm in re.finditer(r'([a-z][a-z0-9_]*)=\s*([-+]?[0-9.]+(?:e[-+]?\d+)?[a-z]?)(?=\s|$)',lis):
        try: d[mm.group(1)]=num(mm.group(2))
        except: pass
    return d
