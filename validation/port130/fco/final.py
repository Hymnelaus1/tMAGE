import sys,json,math,os
sys.path.insert(0,'.')
import measure,mk,optab
k=sys.argv[1]; v=mk.write_all(k)
R={}
for t in ['tb_op','tb_ac','tb_cmrr','tb_psrr','tb_opm']: measure.sh(k,t)
T=optab.parse(f"{k}/tb_op.lis")
o,bad=optab.table(f"{k}/tb_op.lis")
R['optable']=[dict(zip(['name','region','id','vgs','vds','vdsat','margin','gm','gds','ok'],r)) for r in o]
R['bad']=bad
for t in ['tb_ac','tb_cmrr','tb_psrr','tb_opm']: R.update(measure.meas(f"{k}/{t}.lis"))
# icmr coarse then fine
cf=f"{k}/icmr.json"
if os.path.exists(cf): lo,hi=json.load(open(cf))
else:
    pts,good=measure.icmr(k,v,0.5,1.0,0.05)
    lo0,hi0=good[0],good[-1]
    pts2,good2=measure.icmr(k,v,lo0-0.05,lo0+0.0,0.01)
    pts3,good3=measure.icmr(k,v,hi0,hi0+0.05,0.01)
    allg=sorted(set(good+good2+good3)); lo=min(allg); hi=max(allg)
    json.dump([lo,hi],open(cf,'w'))
R['icmr']=[lo,hi]
t,vo,ic=measure.slew(k,v,lo,hi)
s=measure.sr(t,vo,ic,lo,hi)
R['slew']=s
R['sr_min_vus']=min(s['rise'],abs(s['fall']))
# textbook
g=lambda n,f:T[n][f]
gm1=g('m1','gm'); 
Rup=g('m16','gm')/g('m16','gds')/ (g('m2','gds')+g('m10','gds'))*1.0
ro16=1/g('m16','gds'); Rup=g('m16','gm')*ro16/(g('m2','gds')+g('m10','gds'))
Rdn=g('m8','gm')/g('m8','gds')/g('m6','gds')
Rout=1/(1/Rup+1/Rdn)
A=gm1*Rout
R['tb']=dict(gm1=gm1,Rup=Rup,Rdn=Rdn,Rout=Rout,A=A,A_db=20*math.log10(A),ugf=gm1/(2*math.pi*1e-12),
 Itail=abs(g('m4','id')),Ifold=abs(g('m10','id')),
 SR_tail=abs(g('m4','id'))/1e-12*1e-6,SR_fold=abs(g('m10','id'))/1e-12*1e-6)
json.dump(R,open(f"{k}/result.json","w"),indent=1)
print(json.dumps({x:R[x] for x in R if x not in('optable',)},indent=1))
