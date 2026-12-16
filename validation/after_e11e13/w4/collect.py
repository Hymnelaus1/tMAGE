import json,glob,sys
def load(pat):
    out={}
    for f in glob.glob(pat):
        for l in open(f):
            r=json.loads(l); out[(r['circuit'],r['model'])]=r
    return out
def row(r):
    m={}
    for a in r['diagnostics'].get('analyses',[]):
        m[a['test_id']]=a['measures']
    ac=m.get('ac_loop',{});cm=m.get('cmrr',{});ts=m.get('tran_slew',{});of=m.get('offset',{});pw=m.get('power_area',{})
    f=lambda x,s=1,n=2:(round(x/s,n) if isinstance(x,(int,float)) else None)
    sl=ts.get('slewrate');lim=ts.get('sr_lim')
    return dict(ok=r['ok'],gain=f(ac.get('gain')),ugf=f(ac.get('ugf'),1e6),pm=f(ac.get('phase_margin'),1,1),cmrr=f(cm.get('cmrr'),1,1),psrr=f(cm.get('psrr'),1,1),
      sr=f(sl,1e6),lim=f(lim,1e6),ratio=(round(sl/lim,3) if sl and lim else None),steer=f(ts.get('pair_steer'),1,3),vos_mV=f(of.get('vos'),1e-3),pw_uW=f(pw.get('power'),1e-6,1),
      status={t:a for t,a in []})
new=load(sys.argv[1]); old=load(sys.argv[2])
for k,r in sorted(new.items()):
    print('NEW',k[0],json.dumps(row(r)))
    for kk,o in old.items():
        if kk[0]==k[0] and kk[1]==k[1]: print('OLD',k[0],json.dumps(row(o)))
