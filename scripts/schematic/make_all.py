#!/usr/bin/python3 -I
"""Regenerate all demo schematics:  /usr/bin/python3 -I ~/tmagev3/scripts/schematic/make_all.py [example ...]"""
import sys, json, os
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE)); sys.dont_write_bytecode = True
import netlist, templates as T
from svg import Canvas
ROOT = HERE.parents[1]
OUT = ROOT / "runs" / "demo_assets"
CAND = ROOT / "validation" / "r6_research" / "candidates"


def roles_of(**kw):
    return kw


EX = {
 "DA90_golden": dict(path=ROOT/"runs/20261218_110445_demo_DA90_golden/circuit.sp", subckt="diffamp_basic", tech="SAED90 (n12/p12, TT, 1.2 V)",
     roles={"vbias":"bias_voltage","vdd":"supply_pos","vinn":"input_neg","vinp":"input_pos","vout":"output","vss":"supply_neg"},
     cfg=dict(vdd="vdd", vss="vss", out="vout", cl="1p", vbias_text="0.5 V DC"), run=ROOT/"runs/20261218_110445_demo_DA90_golden"),
 "TSO90": dict(path=ROOT/"circuits/tso/tso1_90.inc", subckt="tso1_90", tech="SAED90 (n12/p12, 1.2 V), two-stage Miller",
     roles={"vinp":"input_pos","vinn":"input_neg","vout":"output","vdd":"supply_pos","vss":"supply_neg"},
     cfg=dict(vdd="vdd", vss="vss", out="vout", cl="1p")),
 "FCO90": dict(path=ROOT/"circuits/fco/fcpm_90.inc", subckt="fcpm_90", tech="SAED90 (n12/p12, 1.2 V), folded cascode",
     roles={"vinp":"input_pos","vinn":"input_neg","vout":"output","vdd":"supply_pos","vss":"supply_neg"},
     cfg=dict(vdd="vdd", vss="vss", out="vout", cl="1p")),
 "JKU5T_IHP": dict(path=ROOT/"scripts/demo/foreign/jku5t_ihp.sp", subckt="ota5t", tech="IHP SG13G2, 5T OTA (hand transcription of the core)",
     roles={"vdd":"supply_pos","vss":"supply_neg","ibias_20u":"bias_current","vinp":"input_pos","vinn":"input_neg","vout":"output"},
     cfg=dict(vdd="vdd", vss="vss", out="vout", cl="50f", ibias_text="20u")),
 "BAICO_FC_PTM130": dict(path=CAND/"baico_foldedcascode_ptm130/folded_cascode_ota.cir", subckt="folded_cascode_ota", tech="PTM130 (3.3 V), folded cascode",
     roles={"gnd":"supply_neg","ibias":"bias_current","vdd":"supply_pos","vin":"input_neg","vip":"input_pos","vout":"output"},
     params=CAND/"baico_foldedcascode_ptm130/sizing_example.json",
     cfg=dict(vdd="vdd", vss="gnd", out="vout", cl="6p", ibias_text="100u")),
 "KBURP_FC_SKY130": dict(path=CAND/"kburp_foldedcascode_sky130/full_fc_diffamp.spice", subckt="fc_diffamp", tech="SKY130, folded cascode (fc_diffamp; biasgen not drawn)",
     roles={"Vbn":"bias_voltage","VN":"supply_neg","VP":"supply_pos","Vout":"output","V1":"input_pos","V2":"input_neg"}, unit=1e-6,
     cfg=dict(vdd="VP", vss="VN", out="Vout", cl="1p")),
 "LPCAS_FC_GF180": dict(path=CAND/"lpcas_fcota_gf180/TTGF0P3_LPCAS_FC_OTA.spice", subckt=None, tech="GF180 3.3 V, folded cascode (flat top level, pads other than ua[0..3] omitted)",
     roles={"ua[0]":"input_neg","ua[1]":"input_pos","ua[2]":"bias_voltage","ua[3]":"output","VAPWR":"supply_pos","VGND":"supply_neg"},
     cfg=dict(vdd="VAPWR", vss="VGND", out="ua[3]", cl="50p", display={"ua[0]":"ua[0] (vinn)","ua[1]":"ua[1] (vinp)","ua[2]":"ua[2] (vbias)","ua[3]":"ua[3] (vout)"})),
}


def build(name, e):
    d = OUT / name; d.mkdir(parents=True, exist_ok=True)
    params = json.load(open(e["params"])) if e.get("params") else None
    A = netlist.analyse(e["path"], e["subckt"], e["roles"], params, e.get("unit", 1.0))
    t = A["topo"]
    c = Canvas()
    cfg = dict(e["cfg"]); cfg.setdefault("display", {})
    cfg["out"] = cfg["out"].lower(); 
    cfg["display"] = {k.lower(): v for k, v in cfg["display"].items()}
    cfg["display"].update({p.lower(): p for p in e["roles"]})
    ptype = None
    if not t:
        c.text(20, 22, name, 14, "#14307a", "start", True)
        c.text(20, 60, "topology not recognised by engine/topo.classify - devices listed below", 11)
        ctx = T.Ctx(c, A, False, cfg); T.other_box(ctx, 90)
        c.save(d / "circuit.svg"); return name, "UNCLASSIFIED", c.warnings()
    pair0 = [g for g in A["groups"] if g["name"] == t["pair"][0]][0]
    flip = pair0["type"] == "p"
    ctx = T.Ctx(c, A, flip, cfg)
    T.title(ctx, "%s  [%s]" % (name, t["type"]), e["tech"])
    (T.layout_fco if t["type"] == "fco" else T.layout_ota)(ctx)
    T.other_box(ctx, 545)
    c.save(d / "circuit.svg")
    return name, t["type"] + (" PMOS-in" if flip else " NMOS-in"), c.warnings()


def testbenches(name, e):
    import testbench
    run = e.get("run")
    if not run:
        print(name, "no run folder: circuit only"); return
    for t in ("ac_loop", "tran_slew", "cmrr", "psrr", "offset", "power_area"):
        f = Path(run) / "work" / "cand0" / (t + "_agent.sp")
        if not f.exists():
            print(name, t, "deck missing"); continue
        c = Canvas()
        und = testbench.draw_testbench(c, f, e["roles"], name, t)
        c.save(OUT / name / ("testbench_%s.svg" % t))
        print(name, t, "undrawn:", und, c.warnings())


SCEN = {"DA90_golden": "da90_golden", "TSO90": "tso90", "FCO90": "fco90", "JKU5T_IHP": "jku5t_ihp", "BAICO_FC_PTM130": "baico_fc_ptm130",
        "KBURP_FC_SKY130": "kburp_sky130", "LPCAS_FC_GF180": "lpcas_gf180"}


def latest_run(name):
    """Newest demo-page run of this example that has testbench decks (best for the drawing: the real deck values)."""
    sid = SCEN.get(name)
    if not sid: return None
    cands = sorted((ROOT / "runs").glob(f"*_demo_{sid}"), reverse=True)
    for r in cands:
        if list((r / "work/cand0").glob("*_agent.sp")): return r
    return None


for _n, _e in EX.items():
    _r = latest_run(_n)
    if _r: _e["run"] = _r


if __name__ == "__main__":
    sel = sys.argv[1:] or list(EX)
    for n in sel:
        try:
            print(build(n, EX[n])); testbenches(n, EX[n])
        except Exception as ex:
            import traceback; traceback.print_exc(); print(n, "FAILED", ex)
