import re
def devs(f):
    D={};names=None;sub=None
    for l in open(f,errors='ignore'):
        if l.startswith(' subckt'): sub=l.split()[1:]
        elif l.startswith(' element'): names=[n.split(':')[1] for n in l.split()[1:]];cur=[{} for _ in names]
        elif names and re.match(r"^\s+(region|id|vgs|vds|vdsat|vod|vth|gm|gds|gmb|cdtot|cgtot|cstot|cgs|cgd|cbtot)\s",l):
            p=l.split(); k=p[0]
            if k=='region': vals=[None]*len(names)
            else: vals=[sv(x) for x in p[1:1+len(names)]]
            for i,n in enumerate(names):
                if k!='region': D.setdefault((sub[i]),{}).setdefault(n,{})[k]=vals[i]
            if k=='cbtot' : pass
    return D
S={'f':1e-15,'a':1e-18,'p':1e-12,'n':1e-9,'u':1e-6,'m':1e-3,'k':1e3,'x':1e6,'g':1e9}
def sv(x):
    m=re.match(r"([-+0-9.e]+?)([afpnumkxg]?)$",x)
    return float(m.group(1))*S.get(m.group(2),1) if m else None
