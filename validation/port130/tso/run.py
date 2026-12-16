import subprocess, re, sys, json, math, os
NAME=sys.argv[1]; VCM=float(sys.argv[2]); CL=1e-12
CC=float(sys.argv[3]); 
INC=f'/home/hym/tmagev3/circuits/tso/{NAME}.inc'
LIB="/home/hym/tmagev3/knowledge/golden90/common/saed90_tt12.inc"
HDR=f".option post=2 measdgt=7\n.temp 25\n.include '{LIB}'\n.include '{INC}'\n"
def hs(tag,body):
    f=f'{NAME}_{tag}.sp'; open(f,'w').write(HDR+body)
    subprocess.run(f'source ~/tmagev3/config/env.sh; hspice -i {f} -o {NAME}_{tag} >/dev/null 2>&1',shell=True,executable='/bin/bash')
    return open(f'{NAME}_{tag}.lis').read()
def meas(lis):
    d={}
    for m in re.finditer(r'^\s*(\w+)\s*=\s*(-?[\d.]+(?:[eE][+-]?\d+)?[a-zA-Z]*)\s',lis,re.M):
        d[m.group(1).lower()]=m.group(2)
    return d
SC={'f':1e-15,'p':1e-12,'n':1e-9,'u':1e-6,'m':1e-3,'k':1e3,'x':1e6,'g':1e9,'a':1e-18}
def num(s):
    s=s.strip()
    if s[-1].isalpha() and s[-1] in SC and not re.search(r'[eE][+-]?\d+$',s): return float(s[:-1])*SC[s[-1]]
    return float(s)
def mres(lis):
    return {k:num(v) for k,v in meas(lis).items() if v and v!='failed'}
def optable(lis):
    ops={}
    secs=lis.split(' **** mosfets')[1]
    blocks=re.split(r'\n\s*subckt',secs)
    for b in blocks:
        lines=b.split('\n')
        els=None;rows={}
        for l in lines:
            if l.strip().startswith('element'): els=[x.split(':')[1] for x in l.split()[1:]]
            elif els and l.strip():
                p=l.split(None,1)
                if p[0]=='model': continue
                if p[0]=='region':
                    vals=re.findall(r'Saturation|Linear|Cutoff|Subth\w*',p[1]); rows['region']=vals
                else:
                    try: rows[p[0]]=[num(x) for x in p[1].split()]
                    except: pass
                if len(rows.get('region',[]))==len(els) and 'cgd' in rows:
                    for i,e in enumerate(els): ops[e]={k:(v[i]) for k,v in rows.items()}
                    els=None;rows={}
    return ops
def op_at(v,tag='op'):
    lis=hs(tag,f"vdd vdd 0 1.2\nvss vss 0 0\nvin vin 0 {v}\nxota vin vout vout vdd vss {NAME}\ncl vout 0 {CL}\n.op\n.dc vin {v} {v} 0.1\n.meas dc vo find v(vout) at={v}\n.end\n")
    return optable(lis), mres(lis).get('vo')
from concurrent.futures import ThreadPoolExecutor
def one(i):
    v=round(i*0.05,3)
    ops,vo=op_at(v,f'icmr{i}')
    bad=[e for e,r in ops.items() if r['region']!='Saturation' or abs(r['vds'])<abs(r['vdsat'])+0.05]
    if vo is None or abs(vo-v)>0.03: bad.append('notfollowing(vo=%s)'%vo)
    return v,bad
if __name__=='__main__':
    with ThreadPoolExecutor(8) as ex: res=list(ex.map(one,range(0,25)))
    for v,b in res: print(v,b)
    json.dump(res,open(f'{NAME}_icmr.json','w'))
