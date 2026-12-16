#!/usr/bin/env python3
"""Phase 0 analysis (docs/51 criterion, applied as written). Reads runs/*f0v1* / *f0v2*, writes summary.json + summary.md."""
import glob, json, re, sys
from pathlib import Path
ROOT = Path("/home/hym/tmagev3")
sys.path[:0] = [str(ROOT / "engine"), str(ROOT / "scripts")]
import methods as M, plan_schema as PS  # noqa
from score_golden import parse_op  # noqa

CIRC = ['TSO90', 'FCO90', 'tso1_90', 'tso2_90', 'fcpm_90', 'fcpml_90']
MODELS = ['qwen3-8b', 'qwen3-4b-instruct']
VARS = {'V1': 'f0v1', 'V2': 'f0v2'}
GREF = {'FCO90': 62.04, 'fcpml_90': 81.79}
AREAS = {"vcm": [("ac_loop", "vcm"), ("power_area", "vcm")], "flo": [("ac_loop", "flo"), ("cmrr", "flo"), ("psrr", "flo")],
         "servo": [("ac_loop", "servo"), ("cmrr", "servo"), ("psrr", "servo"), ("power_area", "servo")],
         "slew_vl_vh": [("tran_slew", "vl"), ("tran_slew", "vh")]}
TEST_AREAS = {"ac_loop": ["vcm", "flo", "servo"], "cmrr": ["flo", "servo"], "psrr": ["flo", "servo"], "power_area": ["vcm", "servo"], "tran_slew": ["slew_vl_vh"]}
PROBED = ("cmrr", "psrr", "ac_loop", "power_area")


def metrics(diag, rundir):
    m = {a['test_id']: a['measures'] for a in diag['analyses']}
    ac, cm, ts, of, pw = (m.get(k, {}) for k in ('ac_loop', 'cmrr', 'tran_slew', 'offset', 'power_area'))
    sl, lim = ts.get('slewrate'), ts.get('sr_lim')
    g = lambda x, s=1: (x / s if isinstance(x, (int, float)) else None)
    d = dict(gain=ac.get('gain'), ugf_MHz=g(ac.get('ugf'), 1e6), pm=ac.get('phase_margin'), cmrr=cm.get('cmrr'), psrr=cm.get('psrr'),
             slew_ratio=(sl / lim if sl and lim else None), pair_steer=ts.get('pair_steer'), vos_mV=g(of.get('vos'), 1e-3), power_uW=g(pw.get('power'), 1e-6))
    ns = set()
    for t in PROBED:
        f = Path(rundir) / "work/cand0" / f"{t}_agent.lis"
        if f.exists():
            try:
                for k, dd in parse_op(f.read_text(errors="replace")).items():
                    if str(k[0]).lower().endswith("xd") and str(dd.get("region", "")).lower().startswith(("linear", "cutoff", "subth")):
                        ns.add(f"{k[1]}:{dd.get('region')}")
            except Exception as e:
                ns.add("parse_error:" + str(e)[:30])
    d['not_saturated'] = sorted(ns)
    d['agent_default'] = sorted(a['test_id'] for a in diag['analyses'] if a.get('source') != 'agent_plan')
    return d


def plans_of(rundir, card):
    """per round: last parseable reply -> {tid: {raw params, omitted, sugg, differs, in_range, why}}"""
    sug, rg = M.suggestions(card), M.ranges(card)
    byr = {}
    for f in sorted(glob.glob(str(Path(rundir) / "logs/llm/*agent_plan*.json"))):
        j = json.load(open(f))
        mm = re.search(r"_r(\d+)_a(\d+)", f)
        rnd = int(mm.group(1))
        pl, err, _ = PS.parse_plans(j.get('response', ''))
        if err or not pl:
            byr.setdefault(rnd, {}).setdefault('_parse_errors', []).append((err or 'empty')[:120])
            continue
        byr.setdefault(rnd, {})['plans'] = pl
    out = {}
    for rnd, d in sorted(byr.items()):
        r = {"parse_errors": d.get('_parse_errors', []), "tests": {}}
        for tid, p in (d.get('plans') or {}).items():
            if tid not in M.METHODS:
                continue
            raw = p.get('params') if isinstance(p.get('params'), dict) else {}
            exp = PS.PARAMS[M.METHODS[tid]]
            t = {"raw": raw, "omitted": [k for k in exp if k not in raw], "why": str(p.get('why', '')), "method": p.get('method'), "params": {}}
            for k in exp:
                s = sug[k]
                if k in raw:
                    v = raw[k]
                    if k == 'servo':
                        diff = bool(v) != bool(s) if isinstance(v, bool) else None
                        inr = isinstance(v, bool)
                    else:
                        try:
                            fv = float(v)
                            diff = abs(fv - s) > 0.01 * abs(s) if s else fv != s
                            lo, hi = rg[k]
                            inr = lo - 1e-9 <= fv <= hi + 1e-9
                        except (TypeError, ValueError):
                            diff, inr = None, False
                else:
                    diff, inr = None, None
                t["params"][k] = {"value": raw.get(k), "suggestion": s, "omitted": k not in raw, "differs_gt1pct": diff, "in_range": inr}
            r["tests"][tid] = t
        out[rnd] = r
    return out


def runlog(rundir):
    rounds, probs = {}, {}
    p = Path(rundir) / "logs/run.log"
    if p.exists():
        for l in p.read_text(errors="replace").splitlines():
            mm = re.search(r"\] agent (\w+) round (\d+): (.*)", l)
            if mm and mm.group(1) in M.METHODS:
                t, n, txt = mm.group(1), int(mm.group(2)), mm.group(3)
                rounds[t] = max(rounds.get(t, 0), n)
                if txt != "ok":
                    probs.setdefault(t, []).append(f"r{n}: {txt}")
    return rounds, probs


def load(tag, model):
    rows = []
    for d in sorted(glob.glob(str(ROOT / "runs" / f"v3m_*_*{tag}_{model}_r[0-9]"))):
        mm = re.match(r".*/v3m_\d+_\d+_(.+?)" + tag + "_" + re.escape(model) + r"_r(\d)$", d)
        if not mm or mm.group(1) not in CIRC:
            continue
        if not (Path(d) / "diagnostics.json").exists() or not (Path(d) / "card.json").exists():
            continue
        diag = json.load(open(Path(d) / "diagnostics.json")); card = json.load(open(Path(d) / "card.json"))
        pl = plans_of(d, card); rounds, probs = runlog(d)
        rows.append(dict(circuit=mm.group(1), repeat=int(mm.group(2)), run=Path(d).name, metrics=metrics(diag, d), plans=pl,
                         rounds=rounds, max_round=max(rounds.values()) if rounds else None, validator_problems=probs, suggestions=M.suggestions(card),
                         ranges={k: list(v) for k, v in M.ranges(card).items()}))
    return rows


def v0():
    rj = json.load(open(ROOT / "validation/recs/e14/repeat/repeat.json"))['runs']
    out = {}
    for c in CIRC:
        r = rj[c][0]
        m = dict(r['metrics']); m.pop('card_vcm', None)
        m['not_saturated'] = metrics(json.load(open(ROOT / 'runs' / r['run'] / 'diagnostics.json')), ROOT / 'runs' / r['run'])['not_saturated']
        m['max_round'] = max(runlog(ROOT / 'runs' / r['run'])[0].values() or [0])
        out[c] = dict(m=m, run=r['run'], plan_params=r['plan_params'])
    return out


def not_worse(m, b):
    why = []
    for k in ('gain', 'cmrr', 'psrr'):
        if m[k] is None or abs(m[k] - b[k]) > 1.0: why.append(f"{k} {m[k]} vs {b[k]:.3f}")
    for k in ('ugf_MHz', 'pm', 'vos_mV', 'power_uW'):
        if m[k] is None or abs(m[k] - b[k]) > 0.05 * abs(b[k]): why.append(f"{k} {m[k]} vs {b[k]:.4g}")
    sr = m['slew_ratio']
    if sr is None or not (sr >= 0.9 or sr >= b['slew_ratio'] - 1e-9): why.append(f"slew_ratio {sr} vs V0 {b['slew_ratio']:.3f}")
    if m['pair_steer'] is None or m['pair_steer'] > 0.2: why.append(f"pair_steer {m['pair_steer']}")
    if m['not_saturated']: why.append("not saturated " + ",".join(m['not_saturated']))
    if m['agent_default']: why.append("agent_default " + ",".join(m['agent_default']))
    return (not why), why


def area_stats(rows):
    """independence: round-1 values per area, over all runs"""
    out = {}
    for a, lst in AREAS.items():
        tot = given = indep = 0
        vals = []
        for r in rows:
            r1 = (r['plans'].get(1) or {}).get('tests', {})
            for tid, k in lst:
                if tid in r1:
                    tot += 1
                    pp = r1[tid]['params'].get(k)
                    if pp and not pp['omitted']:
                        given += 1
                        if pp['differs_gt1pct']:
                            indep += 1
                        vals.append((r['circuit'], tid, k, pp['value'], pp['suggestion']))
                    elif pp:
                        vals.append((r['circuit'], tid, k, None, pp['suggestion']))
        out[a] = dict(total=tot, given=given, differ=indep, frac_independent=(indep / tot if tot else None), values=vals)
    return out


def main():
    base = v0()
    res = dict(v0={c: base[c]['m'] for c in CIRC}, groups={})
    for mod in MODELS:
        for V, tag in VARS.items():
            rows = load(tag, mod)
            for r in rows:
                r['not_worse'], r['not_worse_why'] = not_worse(r['metrics'], base[r['circuit']]['m'])
                # which areas the model moved (any value in any round-final params differing >1 %)
                moved = set()
                for rnd, d in r['plans'].items():
                    for tid, t in d['tests'].items():
                        for k, pp in t['params'].items():
                            if pp['differs_gt1pct']:
                                for a, lst in AREAS.items():
                                    if (tid, k) in lst: moved.add(a)
                r['areas_moved'] = sorted(moved)
            per_rep = {}
            for rep in (1, 2, 3):
                rr = [r for r in rows if r['repeat'] == rep]
                per_rep[rep] = dict(n=len(rr), not_worse=sum(r['not_worse'] for r in rr), ok=len(rr) == 6 and sum(r['not_worse'] for r in rr) >= 5)
            areas = area_stats(rows)
            for a in AREAS:  # area-attributed: a circuit-run only counts against the area if the model moved that area
                pr = {}
                for rep in (1, 2, 3):
                    rr = [r for r in rows if r['repeat'] == rep]
                    pr[rep] = sum(1 for r in rr if r['not_worse'] or a not in r['areas_moved'])
                areas[a]['attributed_not_worse_per_repeat'] = pr
                areas[a]['independent'] = bool(areas[a]['frac_independent'] is not None and areas[a]['frac_independent'] >= 0.5)
                areas[a]['not_worse_literal'] = all(v['ok'] for v in per_rep.values()) and len(per_rep) == 3
                areas[a]['not_worse_attributed'] = all(v >= 5 for v in pr.values()) and all(per_rep[x]['n'] == 6 for x in per_rep)
                areas[a]['verdict_literal'] = "LLM-capable" if areas[a]['independent'] and areas[a]['not_worse_literal'] else "script area"
                areas[a]['verdict_attributed'] = "LLM-capable" if areas[a]['independent'] and areas[a]['not_worse_attributed'] else "script area"
            # improvements over V0 misses
            imp = []
            for r in rows:
                m, c = r['metrics'], r['circuit']
                if c in GREF and m['gain'] is not None:
                    d0, d1 = abs(base[c]['m']['gain'] - GREF[c]), abs(m['gain'] - GREF[c])
                    if d1 < d0 - 1e-6: imp.append(dict(run=r['run'], circuit=c, repeat=r['repeat'], what=f"gain {m['gain']:.2f} (V0 {base[c]['m']['gain']:.2f}, ref {GREF[c]})"))
                if c in ('TSO90', 'fcpm_90') and m['slew_ratio'] and m['slew_ratio'] >= 0.9:
                    imp.append(dict(run=r['run'], circuit=c, repeat=r['repeat'], what=f"slew ratio {m['slew_ratio']:.3f} (V0 {base[c]['m']['slew_ratio']:.3f})"))
            om = sum(1 for r in rows for d in r['plans'].values() for t in d['tests'].values() for p in t['params'].values() if p['omitted'])
            tv = sum(1 for r in rows for d in r['plans'].values() for t in d['tests'].values() for p in t['params'].values())
            res['groups'][f"{mod}/{V}"] = dict(model=mod, variant=V, n_runs=len(rows), per_repeat=per_rep, areas=areas, improvements=imp,
                                                total_rounds=sum(r['max_round'] or 0 for r in rows), mean_max_round=(sum(r['max_round'] or 0 for r in rows) / len(rows) if rows else None),
                                                omitted_params=om, param_slots=tv, nw_total=sum(r['not_worse'] for r in rows), runs=rows)
    # V2 vs V1
    for mod in MODELS:
        a, b = res['groups'][f"{mod}/V1"], res['groups'][f"{mod}/V2"]
        key = lambda g: {(r['circuit'], r['repeat']): r for r in g['runs']}
        ka, kb = key(a), key(b)
        worse = [k for k in ka if k in kb and ka[k]['not_worse'] and not kb[k]['not_worse']]
        res.setdefault('v2_vs_v1', {})[mod] = dict(nw_v1=a['nw_total'], nw_v2=b['nw_total'], rounds_v1=a['total_rounds'], rounds_v2=b['total_rounds'], v1_pass_v2_fail=worse,
                                                    helps=bool(a['n_runs'] and b['n_runs'] and (b['nw_total'] > a['nw_total'] or b['total_rounds'] < a['total_rounds']) and not worse))
    json.dump(res, open(ROOT / "validation/llm_f0/summary.json", "w"), indent=1, default=str)
    write_md(res, base)


def write_md(res, base):
    L = ["# Phase 0 summary (docs/51 criterion applied as written)", "", "Generated by validation/llm_f0/analyze.py from runs/*f0v1*, *f0v2*.", ""]
    L += ["## Run counts / not-worse per repeat (run-level, literal criterion: >= 5/6 circuits in EACH repeat)", "",
          "| model | variant | runs | r1 | r2 | r3 | not-worse total | rounds total | omitted params / slots |", "|---|---|---|---|---|---|---|---|---|"]
    for k, g in res['groups'].items():
        pr = g['per_repeat']
        L.append(f"| {g['model']} | {g['variant']} | {g['n_runs']} | " + " | ".join(f"{pr[i]['not_worse']}/{pr[i]['n']}" for i in (1, 2, 3)) + f" | {g['nw_total']} | {g['total_rounds']} | {g['omitted_params']}/{g['param_slots']} |")
    L += ["", "## Verdict per parameter area (independence from V1 round-1 values)", "",
          "| model | variant | area | given | differ >1 % | frac of slots | independent | not-worse literal | not-worse attributed | verdict literal | verdict attributed |", "|---|---|---|---|---|---|---|---|---|---|---|"]
    for k, g in res['groups'].items():
        if g['variant'] != 'V1' and g['variant'] != 'V2':
            continue
        for a, d in g['areas'].items():
            L.append(f"| {g['model']} | {g['variant']} | {a} | {d['given']}/{d['total']} | {d['differ']} | {0 if d['frac_independent'] is None else d['frac_independent']:.2f} | {d['independent']} | {d['not_worse_literal']} | {d['not_worse_attributed']} | {d['verdict_literal']} | {d['verdict_attributed']} |")
    L += ["", "(The criterion defines independence on V1; the V2 rows show the same statistic for V2 for information only.)", "", "## V2 vs V1 (memory helps?)", ""]
    for mod, d in res['v2_vs_v1'].items():
        L.append(f"- {mod}: not-worse V1 {d['nw_v1']} -> V2 {d['nw_v2']}; rounds V1 {d['rounds_v1']} -> V2 {d['rounds_v2']}; V1-pass/V2-fail: {d['v1_pass_v2_fail']}; helps = {d['helps']}")
    L += ["", "## Improvements over V0 misses (listed separately)", ""]
    for k, g in res['groups'].items():
        L.append(f"- {k}: " + ("; ".join(f"{i['circuit']} r{i['repeat']} {i['what']}" for i in g['improvements']) or "none"))
    L += ["", "## Per-run table", "", "| group | circuit | rep | rounds | not-worse | failures | gain | ugf | pm | cmrr | psrr | slew | steer | power | areas moved |", "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    f = lambda x, n=2: "-" if x is None else f"{x:.{n}f}"
    for k, g in res['groups'].items():
        for r in g['runs']:
            m = r['metrics']
            L.append(f"| {k} | {r['circuit']} | {r['repeat']} | {r['max_round']} | {r['not_worse']} | {'; '.join(r['not_worse_why'])[:110]} | {f(m['gain'])} | {f(m['ugf_MHz'],1)} | {f(m['pm'],1)} | {f(m['cmrr'],1)} | {f(m['psrr'],1)} | {f(m['slew_ratio'],3)} | {f(m['pair_steer'],3)} | {f(m['power_uW'],1)} | {','.join(r['areas_moved'])} |")
    L += ["", "## Model choices that differed from the suggestion (round 1) with 'why'", ""]
    for k, g in res['groups'].items():
        L.append(f"### {k}")
        for r in g['runs']:
            r1 = (r['plans'].get(1) or {}).get('tests', {})
            for tid, t in r1.items():
                ch = [f"{p}={v['value']} (sugg {v['suggestion']})" for p, v in t['params'].items() if v['differs_gt1pct'] or v['omitted']]
                ch = [("OMIT " if '=None' in c else "") + c for c in ch]
                if ch:
                    L.append(f"- {r['circuit']} r{r['repeat']} {tid}: {', '.join(ch)} -- why: {t['why'][:150]}")
    L += ["", "V0 baseline metrics (validation/recs/e14/repeat/repeat.json, first run of each circuit):", "", "```", json.dumps({c: res['v0'][c] for c in CIRC}, indent=0)[:3000], "```"]
    open(ROOT / "validation/llm_f0/summary.md", "w").write("\n".join(L) + "\n")


if __name__ == "__main__":
    main()
