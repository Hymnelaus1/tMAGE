import sys, json, os
root, outdir = sys.argv[1], sys.argv[2]
sys.path.insert(0, os.path.join(root, 'engine')); sys.path.insert(0, root)
import cardgen
R='/home/hym/tmagev3/'
C={'FCO90':('knowledge/golden90/04_FCO/dut.inc','fco_sedra',None),
 'fcpm_90':('circuits/fco/fcpm_90.inc',None,None),
 'tso1_90':('circuits/tso/tso1_90.inc',None,None),
 'tso2_90':('circuits/tso/tso2_90.inc',None,None),
 'TSO90':('knowledge/golden90/03_TSO/dut.inc','tso',20e-6),
 'amp_90':('circuits/da130/amp_90.inc','amp_90',None),
 'DA90':('knowledge/golden90/01_DA/dut.inc','diffamp_basic',None)}
names = sys.argv[3:] or list(C)
for n in names:
    f,sub,ib=C[n]; wd=os.path.join(outdir,n); os.makedirs(wd,exist_ok=True)
    try:
        card=cardgen.generate_card(R+f,subckt=sub,ibias=ib,card_id=n,work=wd,out_dir=wd)
    except Exception as e:
        print(n,'ERR',repr(e)); continue
    json.dump(card,open(os.path.join(outdir,n+'.card.json'),'w'),indent=1,sort_keys=True)
    print(n,card['bias']['vcm'],card['icmr'],card['auto'].get('vcm_track_range'),card['topology'],flush=True)
