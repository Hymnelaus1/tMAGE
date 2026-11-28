#!/usr/bin/env python3
"""make_card.py <netlist> [--subckt NAME] [--vdd 1.2] [--vss 0] [--cl 1e-12] [--ibias 20e-6] [--out FILE]

Generates a circuit card (same format as knowledge/golden90/circuits/*.json) from any user netlist.
Needs HSPICE (source config/env.sh; VPN license) unless --no-sim is given.
"""
import argparse
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "engine"))
import cardgen  # noqa: E402


def main():
    ap = argparse.ArgumentParser(description="Automatic tMAGE circuit card generator")
    ap.add_argument("netlist")
    ap.add_argument("--subckt", default=None, help="sub-circuit to analyse (default: the top one)")
    ap.add_argument("--vdd", type=float, default=1.2, help="positive supply voltage (default 1.2)")
    ap.add_argument("--vss", type=float, default=0.0, help="negative supply voltage (default 0)")
    ap.add_argument("--cl", type=float, default=1e-12, help="load capacitor (default 1p)")
    ap.add_argument("--ibias", type=float, default=20e-6, help="current for bias_current pins (default 20u)")
    ap.add_argument("--id", dest="card_id", default=None, help="card id (default: from the file name)")
    ap.add_argument("--out", default=None, help="output json (default knowledge/cards_auto/<id>.json)")
    ap.add_argument("--work", default=None, help="scratch directory for HSPICE runs")
    ap.add_argument("--no-sim", action="store_true", help="structure analysis only (no HSPICE)")
    a = ap.parse_args()

    out_dir = os.path.join(ROOT, "knowledge", "cards_auto")
    if a.out:
        out_dir = os.path.dirname(os.path.abspath(a.out)) or out_dir
    card = cardgen.generate_card(a.netlist, subckt=a.subckt, vdd=a.vdd, vss=a.vss, cl=a.cl, ibias=a.ibias,
                                 card_id=a.card_id, work=a.work, out_dir=out_dir, simulate=not a.no_sim)
    out = a.out or os.path.join(out_dir, card["id"] + ".json")
    cardgen.write_card(card, out)
    au = card["auto"]
    print("card: %s" % out)
    print("  subckt %s  topology %s  tech %s" % (card["subckt"], card["topology"], au["technology"]))
    print("  roles: " + ", ".join("%s=%s" % (p, card["roles"][p]) for p in card["pins"]))
    print("  bias: %s" % card["bias"])
    print("  icmr: %s  triode at vcm: %s" % (card["icmr"], au["triode_devices_at_vcm"]))
    print("  confidence: %s" % au["confidence"]["overall"])
    for q in au["open_questions"]:
        print("  OPEN: " + q)


if __name__ == "__main__":
    main()
