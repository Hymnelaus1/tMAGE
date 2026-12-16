import sys, json, logging
sys.path[:0]=["/home/hym/tmagev3","/home/hym/tmagev3/engine"]
from engine import autocard
class L:
    def info(s,*a,**k): print("LOG",a[0][:100])
    def __getattr__(s,n): return lambda *a,**k: None
txt=open("/home/hym/tmagev3/circuits/fco/fcpml_90.inc").read()
ctx={"technology":{"id":"saed90","vdd":"1.2"},"circuit":{"ports":["vinp","vinn","vout","vdd","vss","vcm1","vcm2"],"subckt":"fcpml_90"},"params":{}}
pm={"subckt":"fcpml_90","pins":{"vinp":"vinp","vinn":"vinn","vout":"vout","vdd":"vdd","vss":"vss","vbias":"vcm1","vbias2":"vcm2"},"bias":{"vbias_v":0.58,"vbias2_v":0.64}}
card=autocard.build(ctx,"/home/hym/tmagev3/validation/after_e11e13/w3/run",L(),pm)
print(json.dumps({k:card.get(k) for k in ("roles","bias","bias_source","icmr","topology")},indent=1))
