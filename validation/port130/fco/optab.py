import re,sys
def parse(lis):
    T={}; L=open(lis).read().split('\n')
    def num(s):
        s=s.strip(); m=re.match(r'^(-?[\d.]+(?:e[+-]?\d+)?)([a-zA-Z]?)$',s)
        if not m: return s
        sc={'f':1e-15,'p':1e-12,'n':1e-9,'u':1e-6,'m':1e-3,'k':1e3,'x':1e6,'g':1e9,'':1}
        return float(m.group(1))*sc[m.group(2)]
    i=0
    while i<len(L):
        if L[i].startswith(' element') and i+2<len(L) and L[i+2].startswith(' region'):
            names=[x.split(':')[-1] for x in L[i].split()[1:]]
            j=i+1; blk={}
            while j<len(L) and L[j].strip():
                p=L[j].split()
                if p and p[0] in('model','region','id','vgs','vds','vdsat','gm','gds','vth','gmbs','vbs'):
                    blk[p[0]]=p[1:]
                j+=1
            for k,n in enumerate(names):
                if 'region' in blk and len(blk['region'])>k:
                    d={key:(blk[key][k].split(':')[-1] if key=='model' else blk[key][k] if key=='region' else num(blk[key][k])) for key in blk if len(blk[key])>k}
                    T[n]=d
            i=j
        else: i+=1
    return T
def table(lis,margin=0.05):
    T=parse(lis); out=[];bad=[]
    for n,d in T.items():
        if d['model'].startswith('n12') or d['model'].startswith('p12'):
            vds=abs(d['vds']); vdsat=abs(d['vdsat']); m=vds-vdsat
            ok = d['region'].startswith('Sat') and m>margin
            out.append((n,d['region'],d['id'],d['vgs'],d['vds'],d['vdsat'],m,d['gm'],d['gds'],ok))
            if not ok: bad.append(n)
    return out,bad
if __name__=="__main__":
    o,b=table(sys.argv[1])
    for r in o: print("%-5s %-10s id=%8.2fu vgs=%7.3f vds=%7.3f vdsat=%6.3f marg=%7.3f gm=%7.1fu gds=%7.2fu %s"%(r[0],r[1],r[2]*1e6,r[3],r[4],r[5],r[6],r[7]*1e6,r[8]*1e6,'ok' if r[9] else 'BAD'))
    print("BAD:",b)
