import re,sys,glob
def regs(f):
    out={};names=None;sub=None
    for l in open(f,errors='ignore'):
        if l.startswith(' subckt') : sub=l.split()[1:]
        elif l.startswith(' element'): names=l.split()[1:]
        elif l.startswith(' region') and names:
            r=re.findall(r"(Saturation|Linear|Cutoff|Subthresh\w*)",l)
            for s,n,x in zip(sub,names,r): out[s+'.'+n.split(':')[1]]=x
    return out
if __name__=="__main__":
  for f in sorted(glob.glob(sys.argv[1]+"/tb_*.lis")):
    r=regs(f)
    if not r: print(f,"no .op/mosfet table");continue
    bad={k:v for k,v in r.items() if v!='Saturation'}
    print(f,len(r),"devices; non-sat:",bad)
