#!/usr/bin/env python3
"""Selftest of the pure parts of the DA lab waveforms (app/da_lab_wave.py, how_rows of app/da_lab_llm.py). No HSPICE.

Usage: python3 scripts/da_lab_wave_selftest.py [tMAGE run folder of a DA lab agent check]
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "app"))
import da_lab_llm as llm  # noqa: E402
import da_lab_wave as wave  # noqa: E402

def _default_run():
    """Newest v2 DA lab check run (runs/*_da_lab_chk_*) that has an agent tran_slew deck; None if there is none."""
    for d in sorted((ROOT / "runs").glob("*_da_lab_chk_*"), reverse=True):
        if (d / "work" / "cand0" / "tran_slew_agent.sp").exists():
            return d
    return None


RUN = Path(sys.argv[1]) if len(sys.argv) > 1 else _default_run()
if RUN is None or not (RUN / "work" / "cand0" / "tran_slew_agent.sp").exists():
    print("SKIP: no v2 DA lab run folder with work/cand0/tran_slew_agent.sp under %s (pass one as argument)" % (ROOT / "runs"))
    sys.exit(0)
FAILS = []


def check(name, ok, extra=""):
    print("%s  %s%s" % ("PASS" if ok else "FAIL", name, "" if ok else "  " + str(extra)))
    if not ok:
        FAILS.append(name)


# ---- wave_deck
text = (RUN / "work" / "cand0" / "tran_slew_agent.sp").read_text()
w = wave.wave_deck(text)
prints = [ln for ln in w.splitlines() if ln.startswith(".print")]
joined = " ".join(prints)
check("tran print has output, input and derivative current",
      all(ln.startswith(".print tran ") for ln in prints) and all(s in joined for s in ("v(out)", "v(vin)", "i(vder)")), prints)
check("at most 4 signals per .print line", all(len(ln.split()) - 2 <= 4 for ln in prints), prints)
check(".meas lines unchanged", wave.meas_lines(w) == wave.meas_lines(text))
check("exactly one .end", sum(1 for ln in w.splitlines() if ln.strip().lower() == ".end") == 1)
check("only the option and print lines were added",
      [ln for ln in w.splitlines() if ln not in prints and ln != wave.OPTION_LINE] == text.splitlines())
old = "* t\n.option post=2 ingold=2 measdgt=7\n.print ac v(a)\n+ v(b)\n.probe v(c)\n.ac dec 5 1 1g\n.meas ac g find vdb(y) at=10\n.end\n"
w2 = wave.wave_deck(old)
check("old print/probe/post removed, other options kept",
      "post=2" not in w2 and ".probe" not in w2 and "v(a)" not in w2 and "+ v(b)" not in w2
      and ".option ingold=2 measdgt=7" in w2 and ".print ac vdb(y) vp(y)" in w2, w2)

m = wave.marks(text, {"t20": 5.476e-09, "t80": 7.221e-09, "slewrate": 150600000.0})
check("slew marks: t20 level, window t20..t80, derivative scale",
      any(x["name"] == "t20" and isinstance(x["level"], float) for x in m["markers"])
      and any(x["name"] == "slewrate" and x["from"] == 5.476e-09 and x["to"] == 7.221e-09 for x in m["windows"])
      and m["deriv"] == {"signal": "i(vder)", "div": 1e-15} and m["inputs"] == ["v(vin)"] and m["outputs"] == ["v(out)"], m)

# ---- parse_print_tables (two column blocks of one AC analysis, header repeated inside the second)
SNIP = """ ****** ac analysis tnom=  25.000 temp=  25.000 ******
x

 freq            volt db       volt phase
                    out_d         out_d
  1.0000000e+01  3.650e+01     -2.5e-04
  1.0000000e+02  3.649e+01     -2.5e-03
y
x

 freq            volt db
                    out_c
  1.0000000e+01  -3.8e+01

 freq            volt db
                    out_c
  100            -38.5
y
"""
t = wave.parse_print_tables(SNIP)
joined, errs = wave.assemble_tables(t, {"ac": ["vdb(out_d)", "vp(out_d)", "vdb(out_c)"]})
check("two print blocks parsed and joined",
      len(t) == 2 and not errs and joined["ac"]["rows"] == [[10.0, 36.5, -2.5e-4, -38.0], [100.0, 36.49, -2.5e-3, -38.5]], (t, errs))
check("SI suffixes accepted", abs(wave.number("1.5n") - 1.5e-9) < 1e-20 and wave.number("10meg") == 1e7 and wave.number("out_d") is None)

# ---- decimate
rows = [[i, 0.0 if i < 5000 else 1.0, 0.0] for i in range(20000)]
rows[12345][2] = 7.0
rows[17001][2] = -3.0
d = wave.decimate(rows)
check("decimate keeps global min/max, ends and the edge",
      len(d) < 1500 and max(r[2] for r in d) == 7.0 and min(r[2] for r in d) == -3.0 and d[0] == rows[0] and d[-1] == rows[-1]
      and rows[4999] in d and rows[5000] in d, len(d))

# ---- path guard
for bad in ("/etc", str(ROOT / "runs" / ".." / "app"), str(ROOT / "runs"), "", None):
    try:
        wave.safe_dir(bad, [ROOT / "runs"])
        check("path guard rejects %r" % bad, False)
    except ValueError:
        check("path guard rejects %r" % bad, True)
check("path guard accepts a run folder", wave.safe_dir(str(RUN), [ROOT / "runs"]) == RUN.resolve())

# ---- how_rows
card = json.loads(llm.CARD_PATH.read_text())
run = llm.read_run(RUN)
cand = run["candidates"][0]
how = llm.how_rows(card, cand, None)
check("how_rows gives 9 rows", len(how) == 9 and [r["metric"] for r in how] == llm.METRICS, [r["metric"] for r in how])
by = {r["metric"]: r for r in how}
check("agent decks and .meas lines are attached",
      by["slewrate"]["deck"] == "tran_slew_agent.sp" and by["slewrate"]["deck_found"] and by["slewrate"]["meas_lines"]
      and by["slewrate"]["method"] == "slew_follower" and by["vos"]["textbook"] == "not applicable"
      and by["cmrr"]["textbook"]["metric"] == "cmrr", by["slewrate"])
check("probe decks are collected", "cmrr_probe.sp" in cand["decks"])
check("deck choice", [llm.deck_used("t", x) for x in ({"source": "agent_default_rail"}, {"source": "draft_fallback", "fallback": True},
                                                      {"source": "draft_filled"}, {"source": "agent_default"})]
      == ["t_rail.sp", "t_taslak.sp", "t.sp", "t_agent.sp"])
summ = llm.summarize(card, run, None, None)
check("summarize adds tests and how", len(summ["candidates"][0]["how"]) == 9 and "tran_slew" in summ["candidates"][0]["tests"])

print("%d failed" % len(FAILS))
sys.exit(1 if FAILS else 0)
