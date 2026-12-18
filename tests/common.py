"""Shared helpers of the tMAGE tech-independence tests (layer 1 needs no HSPICE).
Run with /usr/bin/python3 -I (isolated mode: the paths below are inserted explicitly)."""
import json
import os
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FIX = ROOT / "tests" / "fixtures"
for p in (ROOT / "engine", ROOT / "scripts"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))


def fixture(name):
    return (FIX / name).read_text()


# ---------------------------------------------------------------- hand-made HSPICE listing pieces
def captab(entries, unit_rows=3, header=True):
    """A `.lis` fragment with the captab table. entries: list of (level, node, 'value-with-suffix') e.g. (0, 'out', '2.1421p')."""
    out = [" maximum nodal capacitance=   2.142E-12         on node     0:out             ", ""]
    if header:
        out += ["    nodal  capacitance table ", "", "    node    =    cap      node    =    cap      node    =    cap", ""]
    row = []
    for k, (lv, node, val) in enumerate(entries):
        row.append(f"{lv}:{node:<8}= {val:>9}")
        if len(row) == unit_rows:
            out.append(" +" + " ".join(row))
            row = []
    if row:
        out.append(" +" + " ".join(row))
    out += ["", " **** voltage sources", ""]
    return "\n".join(out) + "\n"


def optable(rows, per_block=6):
    """A `.lis` `**** mosfets` table. rows: list of dict(inst, element, vds, vdsat, vth, gm, id, region='Saturation').
    Names are written as given (the caller applies the HSPICE cut-offs it wants to test)."""
    out = ["", " **** mosfets", ""]
    for k in range(0, len(rows), per_block):
        blk = rows[k:k + per_block]
        w = lambda items: " ".join(f"{str(x):<12}" for x in items)
        out += ["", " subckt   " + w([r["inst"] for r in blk]), " element  " + w(["1:" + r["element"] for r in blk]),
                " model    " + w(["0:m.1"] * len(blk)), " region   " + w([r.get("region", "Saturation") for r in blk])]
        for lab in ("id", "vgs", "vds", "vbs", "vth", "vdsat", "gm"):
            out.append(f"  {lab:<8}" + w([repr(float(r.get(lab, 0.0))) if lab != "vgs" and lab != "vbs" else "0." for r in blk]))
    out += ["", "", "          ***** job concluded", ""]
    return "\n".join(out)


def stats(n_mos):
    return f"  ******  Circuit Statistics  ******\n  # jfets       =       0 # mosfets    =       {n_mos} # U elements  =       0\n"


# ---------------------------------------------------------------- HSPICE availability (layer 2)
def hspice_env_ok():
    try:
        import sim
        return Path(sim.ENV_SH).exists() and shutil.which("hspice", path=sim.hspice_env().get("PATH")) is not None
    except Exception:
        return False


def run_hspice_retry(workdir, name, tries=2):
    """sim.run_hspice with the layer-2 rule: on a licence failure retry once, then skip the test. Returns the result dict."""
    import sim
    for k in range(tries):
        r = sim.run_hspice(workdir, name)
        lic = "Unable to checkout" in r["stdout"] or "license" in r["stdout"].lower() and r["rc"] not in (0, None) and not (Path(workdir) / (Path(name).stem + ".lis")).exists()
        if not lic:
            return r
    raise unittest.SkipTest("HSPICE licence not available after one retry (VPN?)")


def need_hspice(cls):
    """Class decorator: skip the whole class when HSPICE or the licence cannot be used (checked once)."""
    if os.environ.get("TMAGE_TESTS_NO_HSPICE"):
        return unittest.skip("TMAGE_TESTS_NO_HSPICE set")(cls)
    if not hspice_env_ok():
        return unittest.skip("hspice not installed / config/env.sh missing")(cls)
    return cls


class TestCase(unittest.TestCase):
    pass
