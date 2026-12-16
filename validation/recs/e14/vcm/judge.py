import json
d=json.load(open('results.json')); R=d['results']
fcpml_ref=dict(cmrr=134.8,psrr=83.4)
opts=['a1','a2','a3','a4','a5','a6','b']
L=["| circuit | ref gain | "+" | ".join(opts)+" |","|---|---|"+"---|"*len(opts)]
verd={o:{} for o in opts}; det={}
for n in R:
    row=[]
    for o in opts:
        r=R[n][o]; err=r['gain']-r['ref_gain']
        sat=r['nonsat_all3']==0; g=abs(err)<=1.0
        # other metrics: distance to reference (fcpml true ref; others the b-deck as proxy) vs current vcm
        ref=R[n]['b']; cur=R[n]['card_now']
        if n=='fcpml_90': ref=dict(ref,**fcpml_ref)
        bad=[]
        for m,tol in [('ugf',.05),('pm',.05),('cmrr',1.0),('psrr',1.0)]:
            dist=lambda x:abs(x-ref[m])
            if m in('ugf','pm'): ex=dist(r[m])/ref[m]-dist(cur[m])/ref[m]
            else: ex=dist(r[m])-dist(cur[m]) if m in('cmrr','psrr') else 0
            if ex>tol: bad.append(f"{m}{ex:+.2f}")
        ok=g and sat and not bad
        verd[o][n]=(ok,err,bad,sat)
        row.append(f"{r['vcm']:.3f} / {r['gain']:.2f} ({err:+.2f}){'' if sat else ' NONSAT'}{' X' if not ok else ''}")
    L.append(f"| {n} | {R[n]['a1']['ref_gain']} | "+" | ".join(row)+" |")
L+=["","Cell: vcm / gain dB (error vs reference). X = fails the criterion (gain > 1 dB off, or unsaturated, or CMRR/PSRR moved >1 dB / UGF,PM >5 % farther from reference than at the current card vcm).",""]
L+=["| option | passes all six | failing circuits |","|---|---|---|"]
for o in opts:
    f=[n for n in R if not verd[o][n][0]]
    fs=', '.join('%s (%+.2f%s)'%(n,verd[o][n][1],(' '+','.join(verd[o][n][2])) if verd[o][n][2] else '') for n in f)
    L.append('| %s | %s | %s |'%(o,'YES' if not f else 'NO',fs))
L+=["","fcpml_90 detail (ref gain 81.79, CMRR 134.8, PSRR 83.4; UGF/PM 38.2/56.8)","| opt | vcm | gain | CMRR | PSRR | UGF | PM |","|---|---|---|---|---|---|---|"]
for o in opts+['card_now']:
    r=R['fcpml_90'][o]; L.append(f"| {o} | {r['vcm']} | {r['gain']} | {r['cmrr']} | {r['psrr']} | {r['ugf']} | {r['pm']} |")
L+=["","FCO90 detail (ref 62.04; UGF/PM from b deck 115.9/80.1)","| opt | vcm | gain | UGF | PM |","|---|---|---|---|---|"]
for o in opts:
    r=R['FCO90'][o]; L.append(f"| {o} | {r['vcm']} | {r['gain']} | {r['ugf']} | {r['pm']} |")
L+=["","Reference vcm inside the tracking range?","| circuit | tracking range | ref vcm | inside | position f | a6 vcm |","|---|---|---|---|---|---|"]
for n in R:
    t=d['tracking']; k={'FCO90':'fco_sedra','TSO90':'tso'}.get(n,n); t=t[k]; v=d['options'][n]['b']
    L.append(f"| {n} | {t['lo']:.3f}-{t['hi']:.3f} | {v} | {'yes' if t['lo']<=v<=t['hi'] else 'NO'} | {(v-t['lo'])/(t['hi']-t['lo']):.2f} | {d['options'][n]['a6']} |")
open('results_table.md','w').write("\n".join(L)); print("\n".join(L))
