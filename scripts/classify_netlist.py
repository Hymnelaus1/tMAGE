#!/usr/bin/env python3
"""classify_netlist.py <netlist> [--subckt NAME] [--json]   |   classify_netlist.py --all

Prints the differential-amplifier topology class of a netlist (engine/topoclass.py).
--all runs every case of knowledge/topo_tests/expected.json and prints expected vs got.
"""
import argparse
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "engine"))
import topoclass  # noqa: E402

CHECK_KEYS = ["class_id", "supported", "is_da", "input_pair", "load", "tail", "output", "cmfb", "degeneration",
              "stages", "bias", "input_cascode"]


def run_all(verbose=False):
    spec = json.load(open(os.path.join(ROOT, "knowledge", "topo_tests", "expected.json")))
    rows = []
    bad = 0
    for case in spec["cases"]:
        path = os.path.join(ROOT, case["path"])
        try:
            r = topoclass.classify(path, case.get("subckt"))
            err = None
        except Exception as ex:  # report, do not crash the table
            r, err = None, "%s: %s" % (type(ex).__name__, ex)
        diffs = []
        if r is None:
            diffs.append(err)
        else:
            for k, v in case["expect"].items():
                got = r.get(k)
                if got != v:
                    diffs.append("%s: expected %s got %s" % (k, v, got))
        ok = not diffs
        bad += 0 if ok else 1
        exp = case["expect"]
        rows.append((case["id"], exp["class_id"], str(exp["supported"]), r["class_id"] if r else "ERROR",
                     str(r["supported"]) if r else "-", str(r["confidence"]) if r else "-",
                     "PASS" if ok else "FAIL", diffs))
    hdr = ("case", "expected class", "sup", "got class", "sup", "conf", "result")
    w = [max(len(str(x[i])) for x in rows + [hdr]) for i in range(7)]
    line = "  ".join("%-*s" % (w[i], hdr[i]) for i in range(7))
    print(line)
    print("-" * len(line))
    for r in rows:
        print("  ".join("%-*s" % (w[i], r[i]) for i in range(7)))
        for d in r[7]:
            print("      ! " + d)
    print("\n%d/%d passed" % (len(rows) - bad, len(rows)))
    return 1 if bad else 0


def main():
    ap = argparse.ArgumentParser(description="Differential-amplifier topology classifier")
    ap.add_argument("netlist", nargs="?")
    ap.add_argument("--subckt", default=None, help="sub-circuit to classify (default: the top one)")
    ap.add_argument("--json", action="store_true", help="print the full result as JSON")
    ap.add_argument("--all", action="store_true", help="run the whole test set (knowledge/topo_tests/expected.json)")
    a = ap.parse_args()
    if a.all:
        sys.exit(run_all())
    if not a.netlist:
        ap.error("netlist required (or --all)")
    r = topoclass.classify(a.netlist, a.subckt)
    if a.json:
        print(json.dumps(r, indent=1, sort_keys=True, default=str))
    else:
        print(topoclass.format_result(r))


if __name__ == "__main__":
    main()
