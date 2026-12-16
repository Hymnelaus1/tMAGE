import sys,json,glob
eng=sys.argv[1]; sys.path.insert(0,eng+'/engine'); import methods as M
R='/home/hym/tmagev3/'
fs=sorted(glob.glob(R+'knowledge/golden90/circuits/*.json')+glob.glob(R+'knowledge/da_variants/*.json')+glob.glob(R+'circuits/*/*.card.json'))
out={}
for f in fs:
    c=json.load(open(f))
    try:
        t=M._topo_type(c); s=M.suggestions(c); p=M.resolve('tran_slew',{},c); b=M.build('tran_slew',c,c['subckt'],p)
        out[f.replace(R,'')]=dict(t=t,s=s,b=repr(b))
    except Exception as e: out[f.replace(R,'')]=dict(err=repr(e))
json.dump(out,sys.stdout,indent=1,sort_keys=True)
