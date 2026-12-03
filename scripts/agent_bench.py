#!/usr/bin/env python3
"""Agent bench: 3 differently drawn diff amps x 3 sizings (W scale, L, nf), all six tests planned by the model (engine/agent.py),
decks built by engine/methods.py, judged by validators + textbook check (+ golden values for the golden circuit only).
Usage: source config/env.sh; python3 scripts/agent_bench.py <outdir> <host-url> <model> [tag] [circuit,circuit..] [sizing,sizing..]"""
import json, math, re, sys, time
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "engine")); sys.path.insert(0, str(ROOT / "scripts"))
import agent, cardgen, llm, methods as M, sim, textbook as TB  # noqa: E402

CIRCUITS = {"TSO90": (ROOT / "knowledge/golden90/circuits/TSO90.json", [None]), "FCO90": (ROOT / "knowledge/golden90/circuits/FCO90.json", [None]),
            "DA90": (ROOT / "knowledge/golden90/circuits/DA90.json", [0.5]),
            "DAX90": (ROOT / "knowledge/da_variants/DAX90.json", [0.5, 0.45]),
            "DAP90": (ROOT / "knowledge/da_variants/DAP90.json", [0.7]),
            "DAI90": (ROOT / "knowledge/da_variants/DAI90.json", [None])}
SIZINGS = {"S1": (1.0, 0.3, 2), "S2": (0.5, 0.6, 1), "S3": (1.5, 0.4, 4), "N": (1.0, None, None)}      # (W scale, L um, nf); None keeps the netlist value
ONE_STAGE = ("DA90", "DAX90", "DAP90", "DAI90")


def random_sizing(circuit, k):
    """Seeded random sizing R<k>: all W scaled; one-stage amplifiers also get a random L and nf (all devices equal), larger circuits keep L and nf."""
    import random
    rng = random.Random(f"{circuit}-{k}")
    ws = round(rng.uniform(0.6, 1.6) if circuit in ONE_STAGE else rng.uniform(0.7, 1.4), 2)
    if circuit in ONE_STAGE:
        return (ws, rng.choice([0.3, 0.4, 0.5, 0.6]), rng.choice([1, 2, 3, 4]))
    return (ws, None, None)
TESTS = ["ac_loop", "cmrr", "psrr", "tran_slew", "offset", "power_area"]
KEY = {"ac_loop": ["gain", "bw", "ugf", "phase_margin"], "cmrr": ["cmrr"], "psrr": ["psrr"], "tran_slew": ["slewrate"], "offset": ["vos"], "power_area": ["power"]}
LIB = ".lib '/opt/synopsys/edk/SAED90nm_PDK_10222017/hspice/SAED90nm.lib' TT_12"


def size_dut(text, ws, l, nf):
    out = []
    for ln in text.splitlines():
        if re.match(r"\s*m\w*\s", ln, re.I):
            ln = re.sub(r"\bw=([\d.]+)u", lambda m: f"w={float(m.group(1)) * ws:g}u", ln, flags=re.I)
            if l is not None: ln = re.sub(r"\bl=[\d.]+u", f"l={l:g}u", ln, flags=re.I)
            if nf is not None: ln = re.sub(r"\bnf=\d+", f"nf={nf}", ln, flags=re.I)
        out.append(ln)
    return "\n".join(out) + "\n"


class Log:
    def __init__(self): self.lines = []
    def info(self, m, **k): self.lines.append(m); print("   ", m[:200], flush=True)
    warn = error = info
    def sim_output(self, *a): pass
    def llm_call(self, *a): pass


def icmr_for(card, dut_path, vbias, work):
    orig = cardgen.search_bias
    def fixed(S, A, devs, mbn, lg):
        for p in S.pins:
            if A.roles.get(p) == "bias_voltage":
                S.vbias[p] = vbias
        return dict(S.vbias)
    if vbias is not None:
        cardgen.search_bias = fixed
    try:
        c = cardgen.generate_card(str(dut_path), subckt=card["subckt"], vdd=1.2, vss=0.0, cl=1e-12, card_id="bench", work=str(work), out_dir=str(work), simulate=True)
    finally:
        cardgen.search_bias = orig
    return c.get("icmr")


def sizing_of(name, size):
    return random_sizing(name, int(size[1:])) if size.startswith("R") else SIZINGS[size]


def prepare(name, size, out):
    cpath, vbs = CIRCUITS[name]
    cache = out / f"{name}_{size}" / "card.json"
    if cache.exists():
        return json.load(open(cache)), cache.parent, None
    card = json.load(open(cpath)); src = (ROOT / card["dut_file"]).read_text()
    d = out / f"{name}_{size}"; d.mkdir(parents=True, exist_ok=True)
    dut = d / "dut.inc"; dut.write_text(size_dut(src, *sizing_of(name, size)))
    best = None
    for vb in vbs:
        try:
            ic = icmr_for(card, dut, vb, d / f"cg_{vb}")
        except Exception as e:
            print("   icmr failed", vb, str(e)[:100]); continue
        if ic and ic[1] > ic[0] and (best is None or ic[1] - ic[0] > best[1][1] - best[1][0]):
            best = (vb, ic)
    if not best:
        return None, d, None
    vb, ic = best
    card = dict(card, dut_file=str(dut))
    if card["bias"].get("ibias"):   # current bias scales with W/L of the sized devices so that the operating point stays comparable
        ws, l, nf = sizing_of(name, size)
        card["bias"] = dict(card["bias"], ibias=card["bias"]["ibias"] * ws * (0.3 / l if l else 1.0) * (nf / 2 if nf else 1.0))
    card["icmr"] = [round(ic[0] + 0.01, 2), round(ic[1] - 0.01, 2)]
    card["bias"] = dict(card["bias"], vcm=round((card["icmr"][0] + card["icmr"][1]) / 2, 2), vbias=vb if vb is not None else card["bias"].get("vbias"))
    card["_sizing"] = list(sizing_of(name, size))
    json.dump(card, open(cache, "w"), indent=1)
    return card, d, src


def judge(card, size, R, tid, base_ref):
    return None


def main():
    out, url, model = Path(sys.argv[1]), sys.argv[2], sys.argv[3]
    tag = sys.argv[4] if len(sys.argv) > 4 else "run"
    circuits = sys.argv[5].split(",") if len(sys.argv) > 5 else list(CIRCUITS)
    sizes = sys.argv[6].split(",") if len(sys.argv) > 6 else list(SIZINGS)
    out.mkdir(parents=True, exist_ok=True); allres = []
    for name in circuits:
        for size in sizes:
            print(f"=== {tag} {name} {size} {model}", flush=True)
            card, wd, _ = prepare(name, size, out)
            if not card:
                print("   no usable ICMR, skipped"); allres.append({"circuit": name, "sizing": size, "skipped": "no ICMR"}); continue
            dut = Path(card["dut_file"]).read_text()
            lg = Log()
            class PL:
                pass
            pl = PL(); pl.card = card; pl.circ = {"subckt": card["subckt"]}; pl.url = url; pl.lg = lg
            def assemble(tid, tb, meas, dut=dut):
                d = "\n".join(l for l in dut.splitlines() if not l.strip().lower().startswith(".lib"))
                return f"* {tid}\n{LIB}\n{d}\n{tb}\n{meas}\n.end\n"
            pl.assemble = assemble
            t0 = time.time()
            ag = agent.Agent(pl)
            res = ag.run(0, wd, TESTS, model)
            rec = {"circuit": name, "sizing": size, "model": model, "icmr": card["icmr"], "vcm": card["bias"]["vcm"], "vbias": card["bias"].get("vbias"),
                   "seconds": round(time.time() - t0), "tests": {}}
            # deterministic reference: the same methods with the script defaults (servo from the open-loop gain rule)
            ref = agent.Agent(pl)
            for tid in TESTS:
                R = res[tid]; fin = R["final"]
                row = {"source": R["source"], "rounds": R["rounds"], "plan": R["plan"], "vals": {k: fin["vals"].get(k) for k in KEY[tid]},
                       "problems": fin["problems"], "textbook": fin["obs"].get("textbook")}
                params = {}
                if tid in agent.PROBED:
                    ad = ref.probe(wd, tid, M.resolve(tid, {}, card)).get("ad_plain"); params["servo"] = bool(ad is not None and ad > M.HIGH_GAIN_DB)
                rr = ref.evaluate(wd, tid, params)
                row["ref"] = {k: rr["vals"].get(k) for k in KEY[tid]}
                rec["tests"][tid] = row
            allres.append(rec)
            json.dump(allres, open(out / f"bench_{tag}.json", "w"), indent=1)
    print("finished", flush=True)

main()
