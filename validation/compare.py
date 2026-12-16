#!/usr/bin/env python3
"""Compare matrix runs against the references (manual HSPICE decks; DA-lab golden method for the DA90 sizings).

Usage: python3 validation/compare.py <matrix_dir> [<matrix_dir> ...]   (V3 and V2 matrix folders; each run folder is found next to it)
Pass rule per metric: gain/PSRR/CMRR within 1 dB, phase margin within 3 deg, bw/ugf/power within 5 %, vos within 0.5 mV,
slew within 10 % of EITHER the 20-80 % slope or the peak dV/dt reference (the method is reported).
"""
import json, re, sys
from pathlib import Path
HERE = Path(__file__).resolve().parent
MAN = json.loads((HERE / "manual_tb" / "results.json").read_text())
KEYS = ["gain", "bw", "ugf", "phase_margin", "cmrr", "psrr", "slewrate", "vos", "power"]
LAB = {"gain": "ad_db", "bw": "bw3db_hz", "ugf": "ugf_hz", "phase_margin": "pm_deg", "cmrr": "cmrr_db", "psrr": "psrr_db", "vos": "vos_v", "power": "p_w"}
MANK = {"gain": "gain", "bw": "bw", "ugf": "ugf", "phase_margin": "pm", "cmrr": "cmrr", "psrr": "psrr", "vos": "vos", "power": "pwr"}


def refs(matrix, circuit):
    if circuit.startswith("DA90_"):
        lab = json.loads((matrix / "references.json").read_text()).get(circuit, {}).get("metrics", {})
        r = {k: lab.get(v) for k, v in LAB.items()}
        r["slew"] = {"lab_pos": (lab.get("sr_pos") or 0) * 1e6}
        if circuit == "DA90_golden":
            r["slew"].update(pk=MAN["DA90_golden"]["srpk"], s2080=MAN["DA90_golden"]["sr2080"])
        return r
    m = MAN.get(circuit, {})
    r = {k: m.get(v) for k, v in MANK.items()}
    r["slew"] = {"pk": m.get("srpk"), "s2080": m.get("sr2080")}
    return r


def ok(k, v, ref):
    if v is None or ref is None:
        return None
    if k in ("gain", "cmrr", "psrr"):
        return abs(v - ref) <= 1.0
    if k == "phase_margin":
        return abs(v - ref) <= 3.0
    if k == "vos":
        return abs(v - ref) <= 5e-4
    return abs(v - ref) <= 0.05 * abs(ref)


def slew_ok(v, refd):
    hits = [n for n, r in refd.items() if r and v and abs(v - r) <= 0.10 * abs(r)]
    return (bool(hits), ",".join(hits) or "-")


def sources(run):
    p = run / "report.md"
    t = p.read_text(errors="replace") if p.exists() else ""
    return {m.group(1): m.group(2) for m in re.finditer(r"^\|\s*(ac_loop|cmrr|psrr|tran_slew|offset|power_area)\s*\|\s*([a-z_]+)\s*\|", t, re.M)}


SLEW = {}   # run name -> (manual SR at the run's own step, I_tail/C_tot) from validation/slew_compare*.json (definition of docs/47)
for f in HERE.glob("slew_compare_*.json"):
    for r in json.loads(f.read_text()):
        if r.get("run") and r.get("manual"):
            SLEW[r["run"]] = r


def main():
    out = []
    for md in map(Path, sys.argv[1:]):
        ver = "V2" if "tmage_v2" in str(md.resolve()) else "V3"
        for line in open(md / "matrix.jsonl"):
            row = json.loads(line)
            run = md.parent / row["run"]
            rec = {"ver": ver, "circuit": row["circuit"], "model": row["model"], "rep": row["repeat"], "ok": row["ok"], "s": row["seconds"]}
            vf = run / "stages" / "05_verify.json"
            vals = {}
            if vf.exists():
                runs = json.loads(vf.read_text())["data"].get("runs") or [{}]
                vals = runs[0].get("metrics") or {}
            R = refs(md, row["circuit"])
            res = {}
            for k in KEYS:
                v = vals.get(k)
                if k == "slewrate" and row["run"] in SLEW:   # docs/47: same definition and same step, within 2 %
                    m = SLEW[row["run"]]["manual"]
                    res[k] = (v, (abs(v / m - 1) <= 0.02) if v else None, "manual same step")
                elif k == "slewrate":
                    good, how = slew_ok(v, R["slew"])
                    res[k] = (v, good if v else None, how)
                else:
                    res[k] = (v, ok(k, v, R.get(k)), R.get(k))
            rec["metrics"] = res
            rec["pass"] = sum(1 for x in res.values() if x[1])
            rec["sources"] = sources(run)
            out.append(rec)
    for r in out:
        bad = [k for k, x in r["metrics"].items() if x[1] is False]
        miss = [k for k, x in r["metrics"].items() if x[0] is None]
        src = ",".join(sorted(set(r["sources"].values())))
        print(f"{r['ver']} {r['circuit']:13s} {r['model']:18s} r{r['rep']} {'OK ' if r['ok'] else 'FAIL'} {r['s']:6.0f}s "
              f"{r['pass']}/9 wrong={bad} missing={miss} slew_ref={r['metrics']['slewrate'][2]} src={src}")
    json.dump(out, open(HERE / "compare_last.json", "w"), indent=1, default=str)


if __name__ == "__main__":
    main()
