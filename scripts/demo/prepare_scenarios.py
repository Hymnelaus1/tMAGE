#!/usr/bin/env python3
"""Write the scenario inputs of the demo.
Third-party netlists (GF180 LPCAS, SKY130 kburp, IHP JKU, PTM130 BAIcO) are NOT tracked: they go to runs/demo_scenarios/<id>/ (gitignored).
Inputs are the same as validation/system_1218/partB_run.py (REPORT.md section 1).  SAED90 scenarios are tracked in scripts/demo/scenarios/.
usage: prepare_scenarios.py            write the netlists + the foreign scenario JSON files (keeps 'expected'/'status' of existing files)
       prepare_scenarios.py --cards    also build the forced card of the scenarios that need one (needs the HSPICE licence)"""
import json, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "runs/demo_scenarios"
CAND = ROOT / "validation/r6_research/candidates"
R6 = ROOT / "validation/r6_pdk"


def lpcas():
    return dict(text=(R6 / "gf180/lpcas_fc_ota_hspice.sp").read_text(), subckt="lpcas_fc_ota", pins={"vinn": "vinn", "vinp": "vinp", "vbias": "vbias", "vout": "vout", "vdd": "vdd", "vss": "vss"}, bias={"vbias_v": 0.81})


def baico():
    sz = json.loads((CAND / "baico_foldedcascode_ptm130/sizing_example.json").read_text())
    hdr = "* design variables from sizing_example.json (user supplies the sizes)\n.param " + " ".join("%s=%g" % (k, v) for k, v in sz.items()) + "\n"
    t = hdr + (CAND / "baico_foldedcascode_ptm130/folded_cascode_ota.cir").read_text()
    t2 = t.replace(".subckt folded_cascode_ota gnd ibias vdd vin vip vout", ".subckt folded_cascode_ota gnd vdd vin vip vout\nIb vdd ibias DC 100u")
    assert t2 != t
    return dict(text=t2, subckt="folded_cascode_ota", pins={"vinn": "vin", "vinp": "vip", "vout": "vout", "vdd": "vdd", "vss": "gnd"}, bias={})


def kburp():
    src = (CAND / "kburp_foldedcascode_sky130/full_fc_diffamp.spice").read_text().splitlines()
    top = ".subckt fc_top Vbn V1 V2 VP VN Vout\nXbg Vbp VP Vcp Vcn VN Vbn biasgen\nXamp Vbn Vcn VN Vcp VP Vbp Vout V1 V2 fc_diffamp\n.ends\n"
    return dict(text=top + "\n".join(src[:111]) + "\n", subckt="fc_top", pins={"vinp": "V1", "vinn": "V2", "vout": "Vout", "vdd": "VP", "vss": "VN", "vbias": "Vbn"}, bias={"vbias_v": 0.7})


def jku5t():
    return dict(text=(ROOT / "scripts/demo/foreign/jku5t_ihp.sp").read_text(), subckt="ota5t",
                pins={"vinp": "vinp", "vinn": "vinn", "vout": "vout", "vdd": "vdd", "vss": "vss", "ibias": "ibias_20u"}, bias={"ibias_ua": 20.0})


FOREIGN = [
    ("kburp_sky130", "SKY130", "sky130", "FCO", "1.8", 1.0, kburp, 3, "kburp_foldedcascode_sky130 (katlanmis kaskod, magic netlist)"),
    ("jku5t_ihp", "IHP SG13G2", "ihp", "DA", "1.5", 0.05, jku5t, 4, "JKU 5T OTA (elle aktarilan cekirdek)"),
    ("lpcas_gf180", "GF180MCU", "gf180", "FCO", "3.3", 50.0, lpcas, 5, "LPCAS katlanmis kaskod OTA"),
    ("baico_fc_ptm130", "PTM130", "ptm130", "FCO", "3.3", 6.0, baico, 6, "BAIcO katlanmis kaskod OTA (duz varyant)"),
]


def main():
    for id_, label, tech, topo, vdd, cl, fn, order, desc in FOREIGN:
        d = OUT / id_; d.mkdir(parents=True, exist_ok=True)
        s = fn(); (d / "circuit.sp").write_text(s["text"])
        f = OUT / (id_ + ".json")
        old = json.loads(f.read_text()) if f.exists() else {}
        rec = dict(id=id_, order=order, pdk_label=label, title=desc, tech=tech, topo=topo, subckt=s["subckt"], netlist_file=str(d / "circuit.sp"),
                   pins=s["pins"], bias=s["bias"], vdd=vdd, cl_pf=cl, pdk="")
        for k in ("forced_card", "expected", "status", "status_reason_tr", "talking_point_tr", "saved_run", "mode"):
            if k in old: rec[k] = old[k]
        f.write_text(json.dumps(rec, indent=1, ensure_ascii=False)); print("wrote", f)
    if "--cards" in sys.argv:
        make_cards()


def make_cards():
    """The forced card = the system-test workaround (partB_run.py --force-card): build the card as autocard.build does, skip reject_reasons(),
    pass it as job['golden_card'] (the hook cached UI cards use).  Not an engine change.  Needs HSPICE."""
    sys.path[:0] = [str(ROOT / "engine"), str(ROOT / "app")]
    import server, handoff, autocard, cardgen, tech as techmod
    for f in sorted(OUT.glob("*.json")):
        s = json.loads(f.read_text())
        if not s.get("force_card"): continue
        wd = OUT / s["id"] / "work"; wd.mkdir(exist_ok=True)
        text = Path(s["netlist_file"]).read_text()
        parsed = server.parse_netlist(text)
        pin_map = {"subckt": s["subckt"], "pins": s["pins"], "bias": s["bias"]}
        sub = next(x for x in parsed["subckts"] if x["name"] == s["subckt"])
        roles = autocard.user_roles(pin_map, sub["ports"])
        ub = s["bias"]
        card = cardgen.generate_card(str(Path(s["netlist_file"])), subckt=s["subckt"], user_roles=roles, vdd=float(s["vdd"]), tech_rec=techmod.require(s["tech"]),
                                     corner="TT", pdk=None, cl=s["cl_pf"] * 1e-12, ibias=(ub.get("ibias_ua") or 0) * 1e-6 or None, card_id="AUTO",
                                     work=str(wd), out_dir=str(wd), vbias_user=autocard._vbias_user(pin_map))
        rr = autocard.reject_reasons(card); card["agent"] = True; card["metrics"] = {}
        t_ = autocard.textbook_roles(card) if str(card["topology"]).startswith("auto:single_stage") else None
        if t_: card["textbook"] = t_
        cf = OUT / s["id"] / "card_forced.json"; cf.write_text(json.dumps(card, default=str, indent=1))
        s["forced_card"] = str(cf); s["forced_past"] = rr; f.write_text(json.dumps(s, indent=1, ensure_ascii=False)); print("card", f.name, "rejects:", rr)


if __name__ == "__main__":
    main()
