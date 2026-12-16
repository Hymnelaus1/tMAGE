import sys; sys.path.insert(0,'.')
import measure,mk
k=sys.argv[1]; mk.write_all(k); v=mk.cfg.V[k]
lo,hi,st=map(float,sys.argv[2:5])
pts,good=measure.icmr(k,v,lo,hi,st)
for p in pts: print(p)
