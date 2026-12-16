import json,glob,os,re,sys
R='/home/hym/tmagev3/runs/'
w4=[l for l in open(R+'v3_matrix_20261216_212127after_e11e13_qwen3-8b/matrix.jsonl')]
new=glob.glob(R+'v3_matrix_*e14rep_qwen3-8b/matrix.jsonl')[0]
rows=[json.loads(l) for l in w4]+[json.loads(l) for l in open(new)]
CIRC=['TSO90','FCO90','tso1_90','tso2_90','fcpm_90','fcpml_90']
GREF={'FCO90':62.04,'fcpm_90':74.27,'tso1_90':86.17,'tso2_90':83.77,'TSO90':84.98,'fcpml_90':81.79}
def meas(r):
    m={a['test_id']:a['measures'] for a in r['diagnostics']['analyses']}
    ac=m.get('ac_loop',{});cm=m.get('cmrr',{});ts=m.get('tran_slew',{});of=m.get('offset',{});pw=m.get('power_area',{})
    sl,lim=ts.get('slewrate'),ts.get('sr_lim')
    g=lambda x,s=1:(x/s if isinstance(x,(int,float)) else None)
    return dict(gain=ac.get('gain'),ugf_MHz=g(ac.get('ugf'),1e6),pm=ac.get('phase_margin'),cmrr=cm.get('cmrr'),psrr=cm.get('psrr'),
      slew_ratio=(sl/lim if sl and lim else None),pair_steer=ts.get('pair_steer'),vos_mV=g(of.get('vos'),1e-3),power_uW=g(pw.get('power'),1e-6))
def plan(run):
    d=R+run+'/'
    vcm=None
    f1=sorted(glob.glob(d+'logs/llm/*agent_plan*.json'))[0]
    j=json.load(open(f1))
    txt=json.dumps(j)
    m=re.search(r'bias\\\\?":\{\\\\?"vdd\\\\?":[0-9.]+,\\\\?"vss\\\\?":[0-9.]+,\\\\?"vcm\\\\?":([0-9.]+)',txt)
    if m: vcm=float(m.group(1))
    # final plan params: last agent_plan response
    ps={}
    for f in sorted(glob.glob(d+'logs/llm/*agent_plan*.json')):
        try:
            resp=json.load(open(f))['response']; pl=json.loads(resp)['plans']
        except Exception: continue
        for t,p in pl.items(): ps.setdefault(t,{}).update(p.get('params',{}))
    return vcm,ps
out={}
for c in CIRC:
    rs=[r for r in rows if r['circuit']==c]
    runs=[]
    for r in rs:
        m=meas(r); vcm,ps=plan(r['run']); m['card_vcm']=vcm
        runs.append(dict(run=r['run'],ok=r['ok'],metrics=m,plan_params=ps))
    out[c]=runs
summ={}
for c,runs in out.items():
    s={}
    for k in runs[0]['metrics']:
        v=[x['metrics'][k] for x in runs]
        if None in v: s[k]=dict(values=v);continue
        s[k]=dict(values=v,min=min(v),max=max(v),spread=max(v)-min(v))
    if c in GREF:
        s['gain']['ref']=GREF[c];s['gain']['dist_ref']=[abs(x-GREF[c]) for x in s['gain']['values']]
        s['gain']['undecidable']=s['gain']['spread']>min(s['gain']['dist_ref'])
    sr=s['slew_ratio']
    if 'spread' in sr:
        sr['limit']=0.9;sr['dist_limit']=[abs(x-0.9) for x in sr['values']]
        sr['undecidable']=sr['spread']>min(sr['dist_limit'])
    summ[c]=s
json.dump(dict(runs=out,summary=summ),open('/home/hym/tmagev3/validation/recs/e14/repeat/repeat.json','w'),indent=1)
L=['| circuit | metric | r1 (W4) | r2 | r3 | min | max | spread | note |','|---|---|---|---|---|---|---|---|---|']
for c,s in summ.items():
    for k,d in s.items():
        v=d['values'];f=lambda x:'-' if x is None else f'{x:.3f}'
        note=''
        if 'ref' in d: note=f"ref {d['ref']}; dist {', '.join(f'{x:.2f}' for x in d['dist_ref'])}; "+('NOT DECIDABLE from one run' if d['undecidable'] else 'decidable')
        if 'limit' in d: note=f"limit 0.9; dist {', '.join(f'{x:.3f}' for x in d['dist_limit'])}; "+('NOT DECIDABLE from one run' if d['undecidable'] else 'decidable')
        L.append(f"| {c} | {k} | "+' | '.join(f(x) for x in v)+f" | {f(d.get('min'))} | {f(d.get('max'))} | {f(d.get('spread'))} | {note} |")
L+=['','Plan parameters (final per-test params from agent_plan logs) per run:','','| circuit | run | card vcm | plan params |','|---|---|---|---|']
for c,runs in out.items():
    for i,x in enumerate(runs,1):
        L.append(f"| {c} | r{i} | {x['metrics']['card_vcm']} | `{json.dumps(x['plan_params'])}` |")
open('/home/hym/tmagev3/validation/recs/e14/repeat/repeat_table.md','w').write('\n'.join(L)+'\n')
