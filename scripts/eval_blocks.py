#!/usr/bin/env python3
"""Evaluation of the block library and decision N1 (docs/71). Own circuits only (no third-party netlist).

usage: eval_blocks.py OUTDIR [--variants orig,renamed,shuffled,dummy,all] [--llm URL --model qwen3:8b --llm-variants orig,renamed,all] [--only SUBSTR]
Writes OUTDIR/script_<variant>.json (per case results) and prints the metric table (markdown). The labels come from the circuits' cards / known topology
(see corpus()); nothing here is a golden number. Criteria: docs/71 section 3 (written before the run)."""
import json
import os
import random
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "engine")]
import blocks as B  # noqa: E402
import topo as T  # noqa: E402
import topoclass as TC  # noqa: E402
import autocard as AC  # noqa: E402

LABEL_OF_CARD = (("fully", "unknown"), ("fdiff", "unknown"), ("diode_loaded", "unknown"), ("single_stage", "5T OTA"), ("two_stage", "two-stage Miller"), ("folded_cascode", "folded cascode"),
                 ("telescopic", "telescopic"), ("symmetrical", "symmetrical OTA"), ("01_DA", "5T OTA"), ("03_TSO", "two-stage Miller"), ("04_FCO", "folded cascode"))
LABEL_OF_CLASS = {"1s_nmos_mirror": "5T OTA", "1s_pmos_mirror": "5T OTA", "2s_miller": "two-stage Miller", "folded_cascode": "folded cascode", "folded_cascode_pmos": "folded cascode",
                  "1s_nmos_telescopic": "telescopic", "1s_pmos_telescopic": "telescopic"}
ROLE_NAMES = {"input_pos": "inp", "input_neg": "inn", "output": "out", "supply_pos": "vdd", "supply_neg": "vss"}
PREC_KINDS = ("diff_pair", "tail_current_source", "cs_gain_stage", "miller_compensation", "folded_cascode_branch")


def label_from_card(top):
    for k, v in LABEL_OF_CARD:
        if k in str(top):
            return v
    return "unknown"


def roles_from_card(roles, bias_too=True):
    r = {"bias": []}
    for p, role in roles.items():
        if role in ROLE_NAMES:
            r[ROLE_NAMES[role]] = p.lower()
        elif role in ("bias_voltage", "bias_current"):
            r["bias"].append(p.lower())
    return r


def first_subckt(path):
    m = re.search(r"(?im)^\s*\.subckt\s+(\S+)", Path(path).read_text(errors="ignore"))
    return m.group(1).lower() if m else None


def corpus():
    cs = []

    def add(cid, group, path, subckt, roles, topo, polarity=True):
        cs.append({"id": cid, "group": group, "path": str(path), "subckt": subckt, "roles": roles, "topo": topo, "polarity": polarity})
    import glob
    for f in sorted(glob.glob(str(ROOT / "circuits/*/*.card.json"))):
        c = json.load(open(f))
        add("circuits/" + Path(f).stem.replace(".card", ""), "circuits", ROOT / c["dut_file"], c["subckt"], roles_from_card(c["roles"]), label_from_card(c["topology"]))
    for f in sorted(glob.glob(str(ROOT / "knowledge/golden90/circuits/*.json")) + glob.glob(str(ROOT / "knowledge/da_variants/*.json"))):
        c = json.load(open(f))
        add("golden90/" + Path(f).stem, "golden90", ROOT / c["dut_file"], c["subckt"], roles_from_card(c["roles"]), label_from_card(c["topology"]))
    for d in sorted(glob.glob(str(ROOT / "knowledge/golden_da/1*"))):
        p = Path(d) / "dut.inc"
        txt = p.read_text(errors="ignore")
        m = dict((a.lower(), b) for a, b in re.findall(r"(\w+)=(input_pos|input_neg|output|supply_pos|supply_neg|bias_voltage|bias_current)", txt[:2500]))
        add("golden_da/" + Path(d).name, "golden_da", p, first_subckt(p), roles_from_card(m), None)   # topology label by topoclass below
    for pdk in ("saed90", "sky130", "ptm130", "gf180"):
        for topo, lab, sub, bias in (("da", "5T OTA", "diffamp_basic", ["vbias"]), ("tso", "two-stage Miller", "tso", ["ibias"]), ("fco", "folded cascode", "fco_sedra", [])):
            p = ROOT / "validation/xpdk" / pdk / (topo + ".sp")
            if p.exists():
                add("xpdk/%s_%s" % (pdk, topo), "xpdk", p, sub, {"inp": "vinp", "inn": "vinn", "out": "vout", "vdd": "vdd", "vss": "vss", "bias": bias}, lab)
    fdir = Path(os.environ.get("UNSEEN_DIR", "~/tmagev3/validation/unseen_1218")) / "faults"
    for p in sorted(fdir.glob("F?_t?_*.sp")):
        if p.stem.endswith("_tb"):
            continue
        fid, topo, pdk = p.stem.split("_")
        r = {"inp": "inp", "inn": "inn", "out": "out", "vdd": "vdd", "vss": "vss", "bias": ["ibias"] if topo == "t3" else []}
        if fid == "F1":
            r["inp"], r["inn"] = "inn", "inp"
        add("faults/" + p.stem, "faults", p, first_subckt(p), r, "two-stage Miller" if topo == "t3" else "folded cascode")
    exp = json.load(open(ROOT / "knowledge/topo_tests/expected.json"))["cases"]
    for c in exp:
        p = ROOT / c["path"]
        cid = c["expect"]["class_id"]
        sub = first_subckt(p)
        txt = p.read_text()
        ports = (re.search(r"(?im)^\s*\.subckt\s+\S+\s+(.*)$", txt).group(1)).split()
        r = {"vdd": "vdd" if "vdd" in ports else None, "vss": "vss" if "vss" in ports else None, "out": "vout" if "vout" in ports else None}
        if c["expect"].get("supported") and "vinp" in ports:
            r.update(inp="vinp", inn="vinn")
        else:
            r = {}
        add("topo_tests/" + c["id"], "topo_tests", p, None, r or None, LABEL_OF_CLASS.get(cid, "unknown"), polarity=False)
    for c in cs:
        if c["roles"] is not None:   # bias GT = every port that has no other role
            try:
                txt = Path(c["path"]).read_text(errors="ignore")
                mm = re.search(r"(?im)^\s*\.subckt\s+%s\s+([^=\n]*)" % re.escape(c["subckt"] or ""), txt) if c["subckt"] else re.search(r"(?im)^\s*\.subckt\s+\S+\s+([^=\n]*)", txt)
                ports = [x.lower() for x in mm.group(1).split()] if mm else []
                main = {c["roles"].get(k) for k in ("inp", "inn", "out", "vdd", "vss")}
                c["roles"]["bias"] = [x for x in ports if x not in main] if c["roles"].get("inp") else c["roles"].get("bias", [])
            except Exception:
                pass
    for c in cs:
        if c["topo"] is None:
            try:
                c["topo"] = LABEL_OF_CLASS.get(TC.classify(c["path"], c["subckt"])["class_id"], "unknown")
            except Exception:
                c["topo"] = "unknown"
    return cs


def gt_blocks(c):
    """ground-truth blocks from topo.classify (card-role based) and autocard.textbook_roles; ({kind, devices}, ...) or None when no GT exists"""
    if not c["roles"]:
        return None
    rr = {}
    for k, role in (("inp", "input_pos"), ("inn", "input_neg"), ("out", "output"), ("vdd", "supply_pos"), ("vss", "supply_neg")):
        if c["roles"].get(k):
            rr[c["roles"][k]] = role
    card = {"roles": rr, "dut_file": c["path"], "subckt": c["subckt"]}
    try:
        t = T.classify(card)
    except Exception:
        t = None
    if not t:
        return None
    out = [("diff_pair", set(t["pair"])), ("tail_current_source", {t["tail"]})]
    ty = t["type"]
    if ty == "tso":
        out.append(("cs_gain_stage", {t["stage2"]}))
        devs, pas = T._netlist(card)
        caps = [p["name"].lower() for p in pas if str(p.get("kind") or p["name"][:1]).lower() == "c" and abs(float(p["value"] if not isinstance(p["value"], str) else 0) - t["cc"]) <= 1e-6 * abs(t["cc"]) ] \
            if all(not isinstance(p["value"], str) for p in pas) else [p["name"].lower() for p in pas if str(p.get("kind") or p["name"][:1]).lower() == "c"]
        if caps:
            out.append(("miller_compensation", {caps[0]}))
    elif ty == "fco":
        out += [("folded_cascode_branch", {f}) for f in t["fold"]]
    elif ty == "tel":
        out += [("cascode_device", {x}) for x in t["casc"]]
    elif ty == "ota5t":
        try:
            devs, pas = T._netlist(card)
            card["auto"] = {"devices": devs}
            card["roles"] = rr
            tb = AC.textbook_roles(card)
            if tb:
                out.append(("current_mirror", {tb["load_diode"], tb["load_out"]}))
        except Exception:
            pass
    return [(k, {x.lower() for x in v}) for k, v in out], ty


# ---------------------------------------------------------------- perturbations
EL = "mxrclvid"


def _nodes(tok):
    """index range of node tokens of an element line (tokens already split)"""
    k = tok[0][0].lower()
    if k == "m":
        return list(range(1, 5))
    if k == "x":
        j = next((i for i in range(1, len(tok)) if "=" in tok[i]), len(tok))
        return list(range(1, j - 1))
    if k in "rclvid":
        return [1, 2]
    return []


def _groups(lines):
    """[(is_element, [physical lines])] with '+' continuations attached"""
    out = []
    for ln in lines:
        s = ln.strip()
        if s.startswith("+") and out:
            out[-1][1].append(ln)
        else:
            out.append([bool(s) and s[0].lower() in EL and not s.startswith(("*", ".")), [ln]])
    return out


def perturb(text, how, seed, rails=None, internal=None):
    """how: set of {renamed, shuffled, dummy} -> (text, netmap, devmap). Deterministic."""
    rnd = random.Random(seed)
    lines = text.splitlines()
    netmap, devmap = {}, {}

    def newname(prefix, pool):
        while True:
            n = prefix + "".join(rnd.choice("abcdefghjkmnpqrstuvwxyz") for _ in range(5))
            if n not in pool:
                pool.add(n)
                return n
    used = set()
    if "renamed" in how:
        for ln in lines:
            s = ln.strip()
            if s.lower().startswith(".subckt"):
                tok = s.split()
                j = next((i for i in range(2, len(tok)) if "=" in tok[i]), len(tok))
                for n in tok[2:j]:
                    netmap.setdefault(n.lower(), None)
            elif s and s[0].lower() in EL and not s.startswith(("*", ".")):
                tok = s.split()
                for i in _nodes(tok):
                    if tok[i].lower() != "0":
                        netmap.setdefault(tok[i].lower(), None)
        for n in sorted(netmap):
            netmap[n] = newname("n", used)
        new = []
        for ln in lines:
            s = ln.strip()
            if s.lower().startswith(".subckt"):
                tok = s.split()
                j = next((i for i in range(2, len(tok)) if "=" in tok[i]), len(tok))
                tok[2:j] = [netmap.get(n.lower(), n) for n in tok[2:j]]
                new.append(" ".join(tok))
            elif s and s[0].lower() in EL and not s.startswith(("*", ".")):
                tok = s.split()
                for i in _nodes(tok):
                    tok[i] = netmap.get(tok[i].lower(), tok[i])
                old = tok[0].lower()
                tok[0] = tok[0][0] + newname("z", used)
                devmap[old] = tok[0].lower()
                new.append(" ".join(tok))
            else:
                new.append(ln)
        lines = new
    else:
        for ln in lines:
            s = ln.strip()
            if s and s[0].lower() in EL and not s.startswith(("*", ".")):
                devmap[s.split()[0].lower()] = s.split()[0].lower()
    if "dummy" in how and rails:
        vdd, vss, internal_net = [netmap.get(x, x) if x else x for x in (rails[0], rails[1], internal)]
        vss = vss or "0"
        tmpl = {}
        for ln in lines:
            s = ln.strip()
            if s and s[0].lower() in "mx" and not s.startswith(("*", ".")):
                tok = s.split()
                j = next((i for i in range(1, len(tok)) if "=" in tok[i]), len(tok))
                mdl = tok[j - 1] if tok[0][0].lower() == "x" else tok[5]
                if not re.search(r"(nfet|pfet|nmos|pmos|^[np]\d\d|nch|pch)", mdl.lower()):
                    continue   # an X line that calls a sub-circuit is not a transistor
                isp = bool(re.search(r"(^p|pfet|pmos|_p)", mdl.lower()))
                tmpl.setdefault("p" if isp else "n", tok)
        add = []
        if "n" in tmpl:
            t = tmpl["n"]
            add.append([t[0][0] + "zdum1", vss, vss, vss, vss] + t[5:])
            if internal_net:
                add.append([t[0][0] + "zdum3", vss, internal_net, vss, vss] + t[5:])
        if "p" in tmpl and vdd:
            t = tmpl["p"]
            add.append([t[0][0] + "zdum2", vdd, vdd, vdd, vdd] + t[5:])
        for k in range(len(lines) - 1, -1, -1):
            if lines[k].strip().lower().startswith(".ends"):
                lines[k:k] = [" ".join(a) for a in add]
                break
    if "shuffled" in how:
        out, buf, insub = [], [], False
        grp = _groups(lines)
        i = 0
        res = []
        while i < len(grp):
            isel, ls = grp[i]
            if isel:
                j = i
                run = []
                while j < len(grp) and grp[j][0]:
                    run.append(grp[j][1])
                    j += 1
                rnd.shuffle(run)
                for r_ in run:
                    res += r_
                i = j
            else:
                res += ls
                i += 1
        lines = res
    return "\n".join(lines) + "\n", netmap, devmap


# ---------------------------------------------------------------- metrics
def jacc(a, b):
    return len(a & b) / float(len(a | b)) if (a | b) else 0.0


def match_blocks(found, gt, devmap):
    """-> (tp_recall, n_gt, tp_prec, n_found_prec): found = res['blocks'], gt = [(kind, set)]"""
    gtm = [(k, {devmap.get(x, x) for x in v}) for k, v in gt]
    rec = 0
    for k, v in gtm:
        if any(b["kind"] == k and jacc(set(b["devices"]), v) >= 0.5 for b in found):
            rec += 1
    pf = [b for b in found if b["kind"] in PREC_KINDS]
    tp = sum(1 for b in pf if any(k == b["kind"] and jacc(set(b["devices"]), v) >= 0.5 for k, v in gtm))
    return rec, len(gtm), tp, len(pf)


def score_roles(c, pred, netmap):
    """per role correct/None"""
    out = {}
    if not c["roles"]:
        return out
    m = lambda n: netmap.get(n, n) if n else n
    for k in ("inp", "inn", "out", "vdd", "vss"):
        gt = c["roles"].get(k)
        if gt is None:
            continue
        if k in ("inp", "inn") and not c["polarity"]:
            continue
        got = pred.get(k) if pred else None
        out[k] = (got == m(gt)) or (k == "vss" and got in (None, "0") and m(gt) in ("0", "gnd"))
    gb = {m(x) for x in c["roles"].get("bias", [])}
    pb = {b["pin"] for b in (pred or {}).get("bias", [])}
    out["bias"] = (len(gb & pb), len(gb), len(pb))
    return out


def run_variant(cases, variant, outdir, only=None):
    how = {"orig": set(), "renamed": {"renamed"}, "shuffled": {"shuffled"}, "dummy": {"dummy"}, "all": {"renamed", "dummy", "shuffled"}}[variant]
    res = []
    vdir = Path("/tmp/v54blocks_eval") / variant
    vdir.mkdir(parents=True, exist_ok=True)
    for ci, c in enumerate(cases):
        if only and only not in c["id"]:
            continue
        path, netmap, devmap = c["path"], {}, {}
        rails = internal = None
        if how:
            txt = Path(c["path"]).read_text(errors="ignore")
            try:
                G, _ = B.load_graph(c["path"], c["subckt"])
                rails = (sorted(G.sup_pos)[0] if G.sup_pos else None, sorted(G.sup_neg)[0] if G.sup_neg else "0")
                nets = {m.d for m in G.mos} | {m.g for m in G.mos}
                internal = sorted(n for n in nets if n not in G.pinset and n not in G.sup and n != "0")
                internal = internal[0] if internal else None
            except Exception:
                pass
            ntxt, netmap, devmap = perturb(txt, how, 1000 + ci, rails, internal)
            path = str(vdir / (c["id"].replace("/", "_") + ".sp"))
            Path(path).write_text(ntxt)
            # relative includes of the original directory
            d = str(Path(c["path"]).parent)
            ntxt2 = re.sub(r"(?im)^(\s*\.inc(?:lude)?\s+['\"]?)(?!/)([^'\"\s]+)", lambda m: m.group(1) + os.path.join(d, m.group(2)), ntxt)
            Path(path).write_text(ntxt2)
        t0 = time.time()
        try:
            r = B.analyze(path, c["subckt"])
            err = None
        except Exception as e:
            r, err = None, "%s: %s" % (type(e).__name__, e)
        dt = time.time() - t0
        row = {"id": c["id"], "group": c["group"], "gt_topo": c["topo"], "err": err, "seconds": round(dt, 3), "path": path}
        if r:
            top = r["topologies"][0]
            row.update(pred_topo=top["label"], pred_score=top["score"], scores={t["label"]: t["score"] for t in r["topologies"]})
            pr = r["roles"][0] if r["roles"] else None
            row["roles_pred"] = {k: pr[k] for k in ("inp", "inn", "out", "vdd", "vss")} if pr else None
            row["roles_ok"] = score_roles(c, pr, netmap)
            g = gt_blocks(c)
            if g and {"ota5t": "5T OTA", "tso": "two-stage Miller", "fco": "folded cascode", "tel": "telescopic", "sym": "symmetrical OTA"}.get(g[1]) != c["topo"]:
                g = None   # topo.classify (card-role based) and the label disagree: no block ground truth for this case
            if g:
                gt, ty = g
                row["gt_type"] = ty
                row["blocks"] = list(match_blocks(r["blocks"], gt, devmap))
            row["coverage"] = r["coverage"]
        else:
            row["pred_topo"] = "error"
        res.append(row)
    Path(outdir).mkdir(parents=True, exist_ok=True)
    (Path(outdir) / ("script_%s.json" % variant)).write_text(json.dumps(res, indent=1))
    return res


def summarize(res):
    n = len(res)
    acc = sum(1 for r in res if r["pred_topo"] == r["gt_topo"]) / float(n) if n else 0
    roles = {}
    for r in res:
        for k, v in (r.get("roles_ok") or {}).items():
            if k == "bias":
                continue
            roles.setdefault(k, []).append(bool(v))
    bt = [r["blocks"] for r in res if r.get("blocks")]
    rec = sum(b[0] for b in bt) / float(sum(b[1] for b in bt) or 1)
    prec = sum(b[2] for b in bt) / float(sum(b[3] for b in bt) or 1)
    bias = [r["roles_ok"]["bias"] for r in res if (r.get("roles_ok") or {}).get("bias")]
    btp, bg, bp = sum(b[0] for b in bias), sum(b[1] for b in bias), sum(b[2] for b in bias)
    secs = sorted(r["seconds"] for r in res)
    return {"n": n, "topology_acc": round(acc, 3), "roles": {k: [sum(v), len(v), round(sum(v) / float(len(v)), 3)] for k, v in roles.items()},
            "block_recall": round(rec, 3), "block_precision": round(prec, 3), "bias_recall": round(btp / float(bg or 1), 3), "bias_precision": round(btp / float(bp or 1), 3),
            "median_s": secs[len(secs) // 2] if secs else None, "errors": sum(1 for r in res if r["err"])}


def llm_run(cases_rows, variant, url, model, outdir):
    """script + LLM on the rows of a variant: N1 decision with the real LLM, no HSPICE (the verification of deviations is run separately)"""
    import tempfile
    import decisions as DC
    import skills as SK
    import n1
    out = []
    for r in cases_rows:
        if r.get("err"):
            continue
        G, name = B.load_graph(r["path"], next(c["subckt"] for c in CASES if c["id"] == r["id"]))
        res = B.analyze_graph(G, name)
        env = SK.SkillEnv(card={"roles": {}, "bias_source": {}})
        tmp = tempfile.mkdtemp(prefix="v54blocks_n1_")
        dec = DC.Decider(env, run=tmp, url=url, model=model, use_skills=False, use_lessons=False)
        t0 = time.time()
        try:
            rec, row = n1.decide(dec, res, G=G, verify=None, ask_stops=True)
        except Exception as e:
            out.append({"id": r["id"], "error": repr(e)})
            continue
        o = {"id": r["id"], "variant": variant, "provenance": rec.get("provenance"), "default_id": rec.get("default_id"), "pick": rec.get("llm_pick_id"), "final_id": rec.get("final_id"),
             "reason": rec.get("reason"), "why": rec.get("why"), "cites": rec.get("cites"), "seconds": round(time.time() - t0, 1), "menu": [(m["id"], m["values"]["topology"] if "values" in m and m["values"] else None) for m in rec.get("menu", [])]}
        rows = {m["id"]: m for m in rec.get("menu", [])}
        fm = rows.get(rec.get("final_id"))
        o["final_topo"] = fm["values"]["topology"] if fm and fm.get("values") else None
        o["final_roles"] = {k: fm["values"][k] for k in ("inp", "inn", "out", "vdd", "vss")} if fm and fm.get("values") else None
        if fm is None:   # no menu (no input pair): the script's own answer stands
            o["final_topo"] = r["pred_topo"]
        o["gt_topo"] = r["gt_topo"]
        o["script_topo"] = r["pred_topo"]
        out.append(o)
        print("  ", variant, r["id"], o["provenance"], o["default_id"], "->", o["final_id"], o["final_topo"], "gt", r["gt_topo"], flush=True)
    (Path(outdir) / ("llm_%s.json" % variant)).write_text(json.dumps(out, indent=1))
    return out


CASES = []


def main():
    global CASES
    a = sys.argv[1:]
    outdir = a[0]
    opt = lambda k, d=None: a[a.index(k) + 1] if k in a else d
    variants = opt("--variants", "orig,renamed,shuffled,dummy,all").split(",")
    only = opt("--only")
    CASES = corpus()
    print("cases:", len(CASES), "groups:", {g: sum(1 for c in CASES if c["group"] == g) for g in sorted({c["group"] for c in CASES})})
    allres = {}
    for v in variants:
        allres[v] = run_variant(CASES, v, outdir, only)
        s = summarize(allres[v])
        print("script", v, json.dumps(s))
    if "--llm" in a:
        url, model = opt("--llm"), opt("--model", "qwen3:8b")
        for v in opt("--llm-variants", "orig,renamed,all").split(","):
            rows = allres.get(v) or run_variant(CASES, v, outdir, only)
            o = llm_run(rows, v, url, model, outdir)
            ok = sum(1 for x in o if x.get("final_topo") == x["gt_topo"])
            sc = sum(1 for x in o if x.get("script_topo") == x["gt_topo"])
            print("llm", v, "n", len(o), "final topo acc", round(ok / float(len(o) or 1), 3), "script acc (same cases)", round(sc / float(len(o) or 1), 3),
                  "prov", {p: sum(1 for x in o if x.get("provenance") == p) for p in sorted({x.get("provenance") for x in o})})


if __name__ == "__main__":
    main()
