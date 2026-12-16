"""usage: da_ident.py ENGINE_ROOT OUTDIR  -- builds DA cards (cardgen) and all test decks with the engine under ENGINE_ROOT."""
import sys, os, json, importlib
root, out = os.path.abspath(sys.argv[1]), os.path.abspath(sys.argv[2])
sys.path[:0] = [root + "/engine", root + "/app"]
import cardgen, methods as M, da_lab
R = "/home/hym/tmagev3/"   # circuit sources (identical in both trees; DA files are not engine code)
os.makedirs(out, exist_ok=True)
assert cardgen.__file__.startswith(root) and M.__file__.startswith(root), (cardgen.__file__, M.__file__)
C = {}
for n, sz in {"DA90_golden": {}, "DA90_half": {"w_in": 2, "l_in": 0.6, "nf_in": 1, "w_mir": 4, "l_mir": 0.6, "nf_mir": 1, "w_tail": 4, "l_tail": 0.6, "nf_tail": 1},
              "DA90_small": {"w_in": 1.6, "w_mir": 3.5, "w_tail": 8}}.items():
    f = os.path.join(out, n + ".inc"); open(f, "w").write(da_lab.dut_text(da_lab.clean_params(sz))); C[n] = (f, "diffamp_basic", 20e-6)
C["DA90_dut"] = (R + "knowledge/golden90/01_DA/dut.inc", "diffamp_basic", 20e-6)
for n in ("DAX90", "DAP90", "DAI90"):
    v = json.load(open(R + "knowledge/da_variants/%s.json" % n)); C[n] = (R + v["dut_file"], v["subckt"], (v["bias"].get("ibias") or 20e-6))
C["amp_90"] = (R + "circuits/da130/amp_90.inc", "amp_90", 20e-6)
for n in ("da5_nmos_ref", "da5_pmos_ref", "da5_nmos_res"):
    C[n] = (R + "circuits/da5/%s.inc" % n, None, 20e-6)
for n, (f, sub, ib) in C.items():
    wd = os.path.join(out, n); os.makedirs(wd, exist_ok=True)
    try:
        card = cardgen.generate_card(f, subckt=sub, ibias=ib, card_id=n, work=wd, out_dir=wd)
    except Exception as e:
        open(os.path.join(out, n + ".ERR"), "w").write(repr(e)); print(n, "card ERR", repr(e)); continue
    json.dump(card, open(os.path.join(out, n + ".card.json"), "w"), indent=1, sort_keys=True)
    print(n, card["bias"].get("vcm"), card.get("icmr"), flush=True)
    for tid in M.METHODS:
        try:
            (deck, meas), p = M.build(tid, card, card["subckt"], {})
            txt = "* params %s\n%s\n%s\n" % (json.dumps(p, sort_keys=True, default=str), deck, meas)
        except Exception as e:
            txt = "ERR " + repr(e)
        open(os.path.join(out, "%s__%s.sp" % (n, tid)), "w").write(txt)
