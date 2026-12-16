import sys, importlib.util, json
def load(path, name):
    sys.path[:0]=[path.rsplit('/engine',1)[0], path.rsplit('/',1)[0]]
    for k in [k for k in sys.modules if k=='engine' or k.startswith('engine.') or k=='cardgen']: del sys.modules[k]
    import engine.autocard as m
    sys.path[:2]=[]; return m
old = load('/home/hym/tmagev3/validation/after_e11e13/w3/old/engine/autocard.py','o')
def oldv(pm):
    ub=(pm or {}).get("bias") or {}
    return {"*": old._num(ub.get("vbias_v"))} if old._num(ub.get("vbias_v")) else None
new = load('/home/hym/tmagev3/engine/autocard.py','n')
ports=["vinp","vinn","vout","vdd","vss","vbias","ibias"]
cases=[{"pins":{k:k for k in ports},"bias":{"vbias_v":0.7,"ibias_ua":20}},
       {"pins":{k:k for k in ports[:6]}},{"pins":{k:k for k in ports[:6]},"bias":{"vbias_v":"x"}},None,{}]
for pm in cases:
    po=pm or {}
    pp=[p for p in ports if p in po.get("pins",{})]; ro=old.user_roles(pm,pp) if po.get("pins") else None
    rn=new.user_roles(pm,pp) if po.get("pins") else None
    print(ro==rn, oldv(pm)==new._vbias_user(pm), new._vbias_user(pm))
pm={"pins":{"vinp":"vinp","vinn":"vinn","vout":"vout","vdd":"vdd","vss":"vss","vbias":"vcm1","vbias2":"vcm2"},"bias":{"vbias_v":0.58,"vbias2_v":0.64}}
print(new.user_roles(pm,["vinp","vinn","vout","vdd","vss","vcm1","vcm2"]), new._vbias_user(pm))
