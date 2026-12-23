"""Tiered test runner (see tests/README_TESTS.md).
usage: tiers.py mini | smoke [--no-hspice] | cat NAME | list | milestone TAG [--run]
Prints one summary line per tier. Exit 1 on a failure, an uncategorised module, or a reference mismatch."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
import run_tests  # noqa: E402

CFG = json.loads((HERE / "tiers.json").read_text())
CATS = CFG["categories"]
PY = "/usr/bin/python3"


def check_categories():
    """Every test module (L1 list and every tests/test_*.py except test_hspice) is in exactly one category; no unknown names."""
    seen, problems = {}, []
    for c, ms in CATS.items():
        for m in ms:
            seen.setdefault(m, []).append(c)
    for m, cs in seen.items():
        if len(cs) > 1:
            problems.append("%s is in several categories: %s" % (m, cs))
        if not (HERE / (m + ".py")).exists():
            problems.append("%s in tiers.json has no file" % m)
    want = set(run_tests.L1) | {p.stem for p in HERE.glob("test_*.py")} - set(run_tests.L2)
    for m in sorted(want - set(seen)):
        problems.append("%s is not in any category of tests/tiers.json (add it)" % m)
    return problems


def run_modules(mods):
    t0 = time.time()
    rows, bad = run_tests.run(mods, False)
    s = (sum(r[1] for r in rows), sum(r[2] for r in rows), sum(r[5] for r in rows), sum(r[3] for r in rows), time.time() - t0)
    return rows, s


def line(name, s, extra=""):
    print("%-10s cases %d  pass %d  fail %d  xfail %d  seconds %.1f%s" % ((name,) + s + ((("  " + extra) if extra else ""),)))


def slowest(rows, n=5):
    return "slowest: " + ", ".join("%s %.1fs" % (r[0], r[6]) for r in sorted(rows, key=lambda r: -r[6])[:n])


def smoke_hspice():
    """One script-mode (no LLM) HSPICE run of DA90_golden; its tests block is compared with the stored reference by regress27.compare rules."""
    sys.path.insert(0, str(ROOT / "validation/diag"))
    import regress27 as r
    with tempfile.TemporaryDirectory() as td:
        out = Path(td) / "new"; (out / "nollm").mkdir(parents=True)
        refd = Path(td) / "ref"; (refd / "nollm").mkdir(parents=True)
        shutil.copy(CFG["smoke_reference"], refd / "nollm")
        t0 = time.time()
        p = subprocess.run([PY, "-I", str(ROOT / "validation/e2e_v1/run_saed.py"), "DA90_golden", r.DEAD, "none", str(out / "nollm")],
                           cwd=ROOT, capture_output=True, text=True, timeout=1800, env=os.environ)
        f = out / "nollm/DA90_golden.record.json"
        if not f.exists():
            return False, "no record (rc %d): %s" % (p.returncode, (p.stderr or p.stdout)[-300:]), time.time() - t0
        rec = json.loads(f.read_text())
        if not rec.get("tests"):
            err = [e for e in rec.get("errors", []) if "Run error" in e] or rec.get("errors") or [rec.get("exception", "no tests block")]
            return False, "run produced no tests (HSPICE/licence/VPN?): %s" % str(err[0])[:200], time.time() - t0
        r.WANT = {"DA90_golden"}   # collect.py (as regress27) adds the status string; only this circuit is compared
        nc, nm, diffs = r.compare(r.collect(refd), r.collect(out))
    msg = "DA90_golden compare: metrics %d, differences %d" % (nm, len(diffs))
    for n, t in diffs:
        msg += "\n    %s" % t
    return (not diffs and nc == 1 and nm > 0), msg, time.time() - t0


def main(a):
    if not a or a[0] not in ("mini", "smoke", "cat", "list", "milestone"):
        print(__doc__); return 2
    probs = check_categories()
    for p in probs:
        print("CATEGORY CHECK FAILED:", p)
    fail = bool(probs)
    if a[0] == "list":
        for c, ms in CATS.items():
            print("%-8s %s" % (c, " ".join(ms)))
        print("mini     " + " ".join(CFG["mini"]))
    elif a[0] == "mini":
        rows, s = run_modules(CFG["mini"]); line("mini", s); fail |= bool(s[2])
    elif a[0] == "cat":
        if len(a) < 2 or a[1] not in CATS:
            print("category one of:", ", ".join(CATS)); return 2
        rows, s = run_modules(CATS[a[1]]); line("cat " + a[1], s, slowest(rows, 3)); fail |= bool(s[2])
    elif a[0] == "smoke":
        mods = [m for c in CATS.values() for m in c]
        rows, s = run_modules(mods); line("smoke-L1", s, slowest(rows)); fail |= bool(s[2])
        if "--no-hspice" not in a:
            ok, msg, sec = smoke_hspice()
            print("%-10s %s  %s  seconds %.1f" % ("smoke-sim", "OK" if ok else "FAIL", msg, sec)); fail |= not ok
    elif a[0] == "milestone":
        if len(a) < 2:
            print("usage: milestone TAG [--run]"); return 2
        tag = a[1]
        cmds = ["bash ~/tmagev3/runs/evening_regress.sh %s" % tag]
        for c in CFG["faults"]:
            cmds.append("%s -I validation/diag/run_case.py %s http://127.0.0.1:9 none runs/%s/nollm   (at most 1 HSPICE job at a time)" % (PY, c, tag))
        for c in cmds:
            print(c)
        if "--run" in a:
            t0 = time.time()
            for c in cmds:
                rc = subprocess.run(c.split("   (")[0], shell=True, cwd=ROOT).returncode
                fail |= rc != 0
            print("%-10s commands %d  fail %d  seconds %.1f" % ("milestone", len(cmds), int(fail), time.time() - t0))
        else:
            print("(not run; add --run)")
    return 1 if fail else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
