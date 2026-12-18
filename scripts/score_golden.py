#!/usr/bin/env python3
"""Two-layer judge for Golden90 batch runs (plan docs/33 section 3.1). No LLM, standard library only.

Usage:
  python3 scripts/score_golden.py <batch dir> [out.md]       score every candidate found below <batch dir>
  python3 scripts/score_golden.py --selftest <golden dir>    check parser + formulas on simulated golden decks
                                                              (<golden dir> holds 01_DA/ 03_TSO/ 04_FCO/ with tb_*.lis)

Layer 1 (golden): metric value vs knowledge/golden90/circuits/<ID>.json (key, golden, tol). A metric that came from a
script draft (fallback / filled test) is counted as 'draft', never as the model's.
Layer 2 (textbook): first-order formula evaluated with the candidate's own operating point (.lis table of its deck),
band = within 15 % or 1.5 dB. Class: pass/agree correct, fail/agree setup error, fail/disagree measurement error,
pass/disagree reported only, no .op table -> no_op, formula not available -> not_covered.

Layout understood: <out>/[<config>/<model>/]<TOPO>/rep<k>/work/cand<i>/{result.json,<test>.sp,<test>.lis}
"""
import csv
import json
import math
import re
import sys
from collections import OrderedDict, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CARDS = ROOT / "knowledge" / "golden90" / "circuits"
METRICS = ["gain", "bw", "ugf", "phase_margin", "cmrr", "psrr", "slewrate", "vos", "power"]
TEST_OF = {"gain": "ac_loop", "bw": "ac_loop", "ugf": "ac_loop", "phase_margin": "ac_loop", "cmrr": "cmrr", "psrr": "psrr",
           "slewrate": "tran_slew", "vos": "offset", "power": "power_area"}
BAND_REL, BAND_DB = 0.15, 1.5
SUFFIX = {"a": 1e-18, "f": 1e-15, "p": 1e-12, "n": 1e-9, "u": 1e-6, "m": 1e-3, "k": 1e3, "x": 1e6, "meg": 1e6, "g": 1e9, "t": 1e12}


def load_cards():
    return {p.stem: json.loads(p.read_text()) for p in sorted(CARDS.glob("*.json"))}


def num(tok):
    """HSPICE / SPICE number with suffix ('1.2m', '2.2357917x', '1meg', '1pF') -> float, None if not a number."""
    m = re.match(r"^([-+]?(?:\d+\.?\d*|\.\d+)(?:e[-+]?\d+)?)\s*(meg|[afpnumkxgt])?[a-z]*$", str(tok).strip().lower())
    if not m:
        return None
    return float(m.group(1)) * SUFFIX.get(m.group(2) or "", 1.0)


# ---------- .lis operating-point parser ----------
def parse_op(lis_text):
    """{(instance, element): {param: float, 'region': str}} from the '**** mosfets' table (first occurrence)."""
    devs = OrderedDict()
    lines = lis_text.splitlines()
    i = 0
    while i < len(lines) and "**** mosfets" not in lines[i]:
        i += 1
    i += 1
    insts, names, cur, seen = [], [], [], set()
    skip = False
    while i < len(lines):
        ln = lines[i]
        i += 1
        st = ln.strip()
        if st.startswith("*") and "mosfets" not in st:
            break
        if not st:
            continue
        m = re.match(r"^(gam eff|\w+)\s*(.*)$", st)
        if not m:
            continue
        label, rest = m.group(1), m.group(2).split()
        # N1 (S3fix): the first table only. A model that prints a second block after it (PSP: "PSP official released Operation Point Output
        # Information" with its own vds/vth/gm rows, PMOS vds with the opposite sign) must not overwrite block 1: a label repeated inside one
        # column group, or the "PSP official" header, starts a second block that is skipped up to the next `subckt` row (the next column group).
        if label == "subckt":
            skip = False
        if st.lower().startswith("psp official") or (label not in ("subckt", "element") and label in seen):
            skip = True   # second block of the same column group: ignored up to the next `subckt` row (the next column group of the first table)
        if skip:
            continue
        if label in ("subckt", "element"):
            seen = set()
        else:
            seen.add(label)
        if label == "subckt":
            insts, names, cur = rest, [], []
        elif label == "element":
            names = [t.split(":", 1)[-1] for t in rest]
            insts_row = insts + [""] * (len(names) - len(insts)) if len(insts) < len(names) else insts
            cur = [(insts_row[k], names[k]) for k in range(len(names))]
            for key in cur:
                devs.setdefault(key, {})
        elif cur and len(rest) == len(cur):
            for key, tok in zip(cur, rest):
                if label == "region":
                    devs[key]["region"] = tok
                elif label == "model":
                    devs[key]["model"] = tok
                else:
                    v = num(tok)
                    if v is not None:
                        devs[key][label.replace(" ", "_")] = v
    return devs


def pick(devs, names):
    """First instance that holds every device in `names`; returns {name: params} or None."""
    insts = OrderedDict()
    for (inst, name), d in devs.items():
        insts.setdefault(inst, {})[name.lower()] = d
    for inst, dd in insts.items():
        if all(n in dd for n in names):
            return dd
    return None


def deck_value(sp_text, node, kinds, default):
    """Value of the first source/capacitor on `node` (kind letter 'v' or 'c') in the deck; default if absent."""
    for ln in (sp_text or "").splitlines():
        t = ln.strip().lower().split()
        if len(t) >= 4 and t[0][0] in kinds:
            if t[0][0] == "v" and t[1] == node and t[2] in ("0", "gnd"):
                toks = t[3:]
                if toks and toks[0] == "dc":
                    toks = toks[1:]
                v = num(toks[0]) if toks else None
                if v is not None:
                    return v
            if t[0][0] == "c" and node in (t[1], t[2]) and ({t[1], t[2]} - {node}) <= {"0", "gnd", "vss"}:
                v = num(t[3])
                if v is not None:
                    return v
    return default


def dut_value(card, pattern, default):
    try:
        txt = (ROOT / card["dut_file"]).read_text().lower()
    except OSError:
        return default
    m = re.search(pattern, txt, re.M)
    return (num(m.group(1)) if m else None) or default


# ---------- textbook formulas (each returns predicted value in the metric's golden unit, or None) ----------
def db(x):
    return 20 * math.log10(x) if x > 0 else None


def book_da(metric, D, ctx):
    need = ["m0", "m6", "m4", "m2"]
    d = pick(D, need)
    if d is None:
        return None
    gm, rout = d["m6"]["gm"], 1.0 / (d["m6"]["gds"] + d["m4"]["gds"])
    ctot = ctx["cl"] + d["m6"]["cdtot"] + d["m4"]["cdtot"]
    if metric == "gain":
        return db(gm * rout)
    if metric == "ugf":
        return gm / (2 * math.pi * ctot)
    if metric == "bw":
        return 1.0 / (2 * math.pi * rout * ctot)
    if metric == "slewrate":
        return abs(d["m2"]["id"]) / ctot / 1e6          # V/us
    if metric == "power":
        return ctx["vdd"] * abs(d["m2"]["id"])
    return None


def book_tso(metric, D, ctx):
    d = pick(D, ["m1", "m2", "m3", "m4", "m5", "m6", "m7", "m8"])
    if d is None:
        return None
    cc = ctx["cc"]
    r1, r2 = 1.0 / (d["m2"]["gds"] + d["m4"]["gds"]), 1.0 / (d["m6"]["gds"] + d["m7"]["gds"])
    gm1, gm2 = d["m1"]["gm"], d["m6"]["gm"]
    if metric == "gain":
        return db(gm1 * r1 * gm2 * r2)
    if metric == "ugf":
        return gm1 / (2 * math.pi * cc)
    if metric == "bw":
        return 1.0 / (2 * math.pi * r1 * cc * gm2 * r2)
    if metric == "slewrate":
        return abs(d["m5"]["id"]) / cc / 1e6
    if metric == "power":
        return ctx["vdd"] * (abs(d["m8"]["id"]) + abs(d["m5"]["id"]) + abs(d["m7"]["id"]))
    return None


def book_fco(metric, D, ctx):
    d = pick(D, ["mq%d" % k for k in range(1, 11)] + ["mb0", "mp0", "mpd", "mp4"])
    if d is None:
        return None
    g = lambda n, k: d[n][k]
    r2_10 = 1.0 / (g("mq2", "gds") + g("mq10", "gds"))
    gm4e, gm6e = g("mq4", "gm") + g("mq4", "gmb"), g("mq6", "gm") + g("mq6", "gmb")
    r_up = gm4e / g("mq4", "gds") * r2_10
    r_dn = gm6e / g("mq6", "gds") / g("mq8", "gds")
    ro = 1.0 / (1.0 / r_up + 1.0 / r_dn)
    gm_eff = g("mq1", "gm") * (1 - (g("mq2", "gds") + g("mq10", "gds")) / gm4e)
    if metric == "gain":
        return db(gm_eff * ro)
    if metric == "ugf":
        return gm_eff / (2 * math.pi * ctx["cl"])
    if metric == "bw":
        return 1.0 / (2 * math.pi * ctx["cl"] * ro)
    if metric == "slewrate":
        return abs(g("mq9", "id")) / ctx["cl"] / 1e6
    if metric == "power":
        return ctx["vdd"] * sum(abs(g(n, "id")) for n in ("mq9", "mq10", "mp0", "mpd", "mp4", "mb0"))
    return None


BOOK = {"DA90": book_da, "TSO90": book_tso, "FCO90": book_fco}


def book_value(topo, card, metric, lis_text, sp_text):
    """(status, predicted). status: no_op | not_covered | ok"""
    if metric not in ("gain", "bw", "ugf", "slewrate", "power"):
        return "not_covered", None
    D = parse_op(lis_text or "")
    if not D:
        return "no_op", None
    out = next((p for p, r in card["roles"].items() if r == "output"), "vout")
    vp = next((p for p, r in card["roles"].items() if r == "supply_pos"), "vdd")
    ctx = {"cl": deck_value(sp_text, out, "c", card["bias"]["cl"]), "vdd": deck_value(sp_text, vp, "v", card["bias"]["vdd"]),
           "cc": dut_value(card, r"^cc\s+\S+\s+\S+\s+(\S+)", 1e-12)}
    try:
        p = BOOK[topo](metric, D, ctx)
    except (KeyError, ZeroDivisionError, ValueError):
        return "no_op", None
    return ("ok", p) if p is not None else ("no_op", None)


def book_agree(metric, pred, val):
    if metric == "gain":
        return abs(pred - val) <= BAND_DB
    return abs(pred - val) <= BAND_REL * abs(pred)


# ---------- golden check ----------
def to_golden_unit(metric, v):
    return v / 1e6 if metric == "slewrate" else v          # tMAGE V/s -> card V/us


def golden_pass(card, metric, v):
    m = card["metrics"][metric]
    g, tol = m["golden"], m["tol"]
    gv = to_golden_unit(metric, v)
    if "abs" in tol:
        return abs(gv - g) <= tol["abs"]
    return abs(gv - g) <= tol["rel"] * abs(g)


def classify(gp, bstat, bag):
    if gp is None:
        return "missing"
    if bstat == "no_op":
        return "no_op"
    if bstat == "not_covered":
        return "not_covered"
    if gp and bag:
        return "correct"
    if (not gp) and bag:
        return "setup_error"
    if (not gp) and (not bag):
        return "measurement_error"
    return "pass_disagree"


def read(p):
    try:
        return Path(p).read_text(errors="replace")
    except OSError:
        return ""


def source_of(res, tid):
    t = (res.get("tests") or {}).get(tid) or {}
    if t.get("fallback"):
        return "draft"
    if t.get("source"):
        return "model" if t["source"] == "model" else "draft"
    f = res.get("filled") or {}
    if any(re.sub(r"[^\w\-]+", "_", str(x)).strip("_") == tid for k in ("stimulus", "measure") for x in f.get(k, [])):
        return "draft"
    return "model"


def score_candidate(topo, card, res, wd):
    rows = []
    for metric in METRICS:
        tid = TEST_OF[metric]
        t = (res.get("tests") or {}).get(tid)
        val = ((t or {}).get("measures") or {}).get(metric)
        row = {"metric": metric, "test": tid, "source": source_of(res, tid) if t else "none", "value": val,
               "golden": card["metrics"][metric]["golden"], "golden_pass": None, "book_status": "", "book_pred": None, "class": "missing"}
        if val is not None:
            row["golden_pass"] = golden_pass(card, metric, val)
            bstat, pred = book_value(topo, card, metric, read(Path(wd) / f"{tid}.lis"), read(Path(wd) / f"{tid}.sp"))
            row["book_status"], row["book_pred"] = bstat, pred
            bag = book_agree(metric, pred, to_golden_unit(metric, val)) if pred is not None else None
            row["class"] = classify(row["golden_pass"], bstat, bag)
            if bstat == "ok":
                row["book_status"] = "agree" if bag else "disagree"
        rows.append(row)
    return rows


# ---------- batch walk ----------
def walk(batch):
    batch = Path(batch)
    cards = load_cards()
    out = []
    for rf in sorted(batch.glob("**/work/cand*/result.json")):
        rel = rf.relative_to(batch).parts
        topo = next((p for p in rel if p in cards), None)
        if not topo:
            continue
        k = rel.index(topo)
        pre = rel[:k]
        config, model = (pre[0], pre[1]) if len(pre) >= 2 else ("-", pre[0] if pre else "-")
        rep = rel[k + 1]
        try:
            res = json.loads(rf.read_text())
        except ValueError:
            continue
        runroot = rf.parent.parent.parent
        out.append({"config": config, "model": model, "topo": topo, "rep": rep, "cand": res.get("candidate"), "res": res, "wd": rf.parent,
                    "rows": score_candidate(topo, cards[topo], res, rf.parent), "run": runroot})
    return out


def run_clean(run):
    vf = Path(run) / "stages" / "05_verify.json"
    if not vf.exists():
        return None
    try:
        d = json.loads(vf.read_text())["data"]
    except (ValueError, KeyError):
        return None
    n = len(d.get("runs", []))
    cl = d.get("clusters") or []
    return bool(d.get("winner") is not None and cl and n and len(cl[0]) * 2 > n)


def fmt(x):
    return "" if x is None else (f"{x:.6g}" if isinstance(x, float) else str(x))


def report(batch, out_md):
    cands = walk(batch)
    groups = defaultdict(list)
    for c in cands:
        groups[(c["config"], c["model"], c["topo"])].append(c)
    runs_seen = {}
    L = [f"# Golden90 score: {batch}", "",
         "Columns: scored = candidates x 9 metrics; pass(model) = within golden tolerance and written by the model; draft = metric from a script draft; "
         "missing = no value; clean = runs with a majority cluster / runs. Classes count model-written metrics only.", "",
         "| config | model | circuit | cand | scored | pass(model) | draft | missing | clean | correct | setup_err | meas_err | pass_disagree | no_op | not_covered |",
         "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    csvrows = []
    tot = defaultdict(lambda: defaultdict(int))
    for key in sorted(groups):
        cs = groups[key]
        cnt = defaultdict(int)
        runs = {}
        for c in cs:
            runs[c["rep"]] = c["run"]
            for r in c["rows"]:
                cnt["scored"] += 1
                if r["value"] is None:
                    cnt["missing"] += 1
                elif r["source"] == "draft":
                    cnt["draft"] += 1
                else:
                    cnt["pass_model"] += 1 if r["golden_pass"] else 0
                    cnt[r["class"]] += 1
                csvrows.append([c["config"], c["model"], c["topo"], c["rep"], c["cand"], c["res"].get("model"), r["metric"], r["test"], r["source"],
                                fmt(r["value"]), fmt(r["golden"]), "" if r["golden_pass"] is None else int(r["golden_pass"]), r["book_status"],
                                fmt(r["book_pred"]), r["class"]])
        clean = [run_clean(p) for p in runs.values()]
        nclean = sum(1 for x in clean if x)
        cnt["clean"], cnt["runs"] = nclean, len(runs)
        L.append(f"| {key[0]} | {key[1]} | {key[2]} | {len(cs)} | {cnt['scored']} | {cnt['pass_model']} | {cnt['draft']} | {cnt['missing']} | {nclean}/{len(runs)} | "
                 f"{cnt['correct']} | {cnt['setup_error']} | {cnt['measurement_error']} | {cnt['pass_disagree']} | {cnt['no_op']} | {cnt['not_covered']} |")
        for k, v in cnt.items():
            tot[(key[0], key[1])][k] += v
    L += ["", "## Per config and model (all circuits)", "", "| config | model | scored | pass(model) | draft | missing | clean runs | setup_err | meas_err |", "|---|---|---|---|---|---|---|---|---|"]
    for k in sorted(tot):
        t = tot[k]
        L.append(f"| {k[0]} | {k[1]} | {t['scored']} | {t['pass_model']} | {t['draft']} | {t['missing']} | {t['clean']}/{t['runs']} | {t['setup_error']} | {t['measurement_error']} |")
    if not cands:
        L += ["", "No candidates found (expected <dir>/[config/model/]<TOPO>/rep*/work/cand*/result.json)."]
    Path(out_md).write_text("\n".join(L) + "\n")
    csv_path = Path(out_md).with_suffix(".csv")
    with open(csv_path, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["config", "model", "circuit", "rep", "cand", "cand_model", "metric", "test", "source", "value", "golden", "golden_pass",
                    "book_status", "book_pred", "class"])
        w.writerows(csvrows)
    print(f"{len(cands)} candidates scored -> {out_md}, {csv_path}")


# ---------- self test on the golden decks ----------
def selftest(gdir):
    cards = load_cards()
    folder = {"DA90": "01_DA", "TSO90": "03_TSO", "FCO90": "04_FCO"}
    ok = True
    print(f"{'circuit':6} {'metric':9} {'golden':>12} {'book':>12} {'dev':>8}  verdict")
    for topo, fd in folder.items():
        card = cards[topo]
        for metric in ("gain", "bw", "ugf", "slewrate", "power"):
            tid = TEST_OF[metric]
            lis, sp = read(Path(gdir) / fd / f"tb_{tid}.lis"), read(Path(gdir) / fd / f"tb_{tid}.sp")
            bstat, pred = book_value(topo, card, metric, lis, sp)
            g = card["metrics"][metric]["golden"]
            if pred is None:
                print(f"{topo:6} {metric:9} {g:12.5g} {'-':>12} {'-':>8}  {bstat}")
                ok = False
                continue
            ag = book_agree(metric, pred, g)
            dev = (pred - g) if metric == "gain" else (pred - g) / abs(g) * 100
            print(f"{topo:6} {metric:9} {g:12.5g} {pred:12.5g} {dev:8.2f}{' dB' if metric == 'gain' else ' %'}  {'agree' if ag else 'DISAGREE'}")
            ok = ok and ag
    print("selftest:", "OK" if ok else "FAILED")
    return 0 if ok else 1


if __name__ == "__main__":
    a = sys.argv[1:]
    if len(a) >= 2 and a[0] == "--selftest":
        sys.exit(selftest(a[1]))
    if not a:
        sys.exit(__doc__)
    report(a[0], a[1] if len(a) > 1 else str(Path(a[0]) / "score_golden.md"))
