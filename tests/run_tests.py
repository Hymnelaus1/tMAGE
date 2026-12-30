"""Runs the tMAGE tech tests and prints cases / pass / xfail / skip per module.
usage: run_tests.py [--hspice] [module ...]   (layer 1 = every test_*.py except test_hspice.py; --hspice adds layer 2)
Exit code 1 when a test fails, errors, or an expected failure unexpectedly passes."""
import importlib
import sys
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
L1 = ["test_s0c", "test_s1", "test_s2", "test_s3a", "test_gate", "test_s3b", "test_s3fix", "test_laneb", "test_s3da", "test_s3db", "test_s3dc", "test_llm_retry", "test_pwr_servo", "test_diag", "test_docconds", "test_m12_14", "test_m11_llm8", "test_m19", "test_m20", "test_engB", "test_engA", "test_t1t4", "test_skills", "test_decisions", "test_d4", "test_techbrief", "test_r1", "test_casebase", "test_report", "test_v52", "test_v55", "test_v56", "test_m26", "test_recommend", "test_extras", "test_blocks", "test_vote", "test_power_span", "test_v58_gf180", "test_v59_p1", "test_v59_p2"]
L2 = ["test_hspice"]


class Res(unittest.TextTestResult):
    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.ok = 0

    def addSuccess(self, test):
        super().addSuccess(test)
        self.ok += 1


def run(mods, verbose):
    rows, bad = [], 0
    for m in mods:
        suite = unittest.defaultTestLoader.loadTestsFromModule(importlib.import_module(m))
        t0 = time.time()
        r = unittest.TextTestRunner(stream=sys.stderr if verbose else open("/dev/null", "w"), verbosity=2 if verbose else 0, resultclass=Res).run(suite)
        bad_here = len(r.failures) + len(r.errors) + len(r.unexpectedSuccesses)
        for kind, lst in (("FAIL", r.failures), ("ERROR", r.errors)):
            for t, tb in lst:
                print(f"{kind}: {t}\n{tb}", file=sys.stderr)
        for t in r.unexpectedSuccesses:
            print(f"UNEXPECTED SUCCESS (an expected failure now passes, update the test): {t}", file=sys.stderr)
        rows.append((m, r.testsRun, r.ok, len(r.expectedFailures), len(r.skipped), len(r.failures) + len(r.errors) + len(r.unexpectedSuccesses), time.time() - t0))
        bad += bad_here
    return rows, bad


def main(argv):
    hs = "--hspice" in argv
    verbose = "-v" in argv
    names = [a for a in argv if not a.startswith("-")]
    layer1 = names or L1
    out = []
    t0 = time.time()
    rows, bad = run([n for n in layer1 if n not in L2], verbose)
    print("LAYER 1 (no HSPICE)")
    out.append(("layer 1", rows, time.time() - t0, bad))
    hdr = f"{'module':14s}{'cases':>7s}{'pass':>7s}{'xfail':>7s}{'skip':>7s}{'FAIL':>7s}{'sec':>8s}"
    def show(rows):
        print(hdr)
        for m, n, ok, xf, sk, fl, s in rows:
            print(f"{m:14s}{n:7d}{ok:7d}{xf:7d}{sk:7d}{fl:7d}{s:8.1f}")
        print(f"{'total':14s}{sum(r[1] for r in rows):7d}{sum(r[2] for r in rows):7d}{sum(r[3] for r in rows):7d}{sum(r[4] for r in rows):7d}{sum(r[5] for r in rows):7d}{sum(r[6] for r in rows):8.1f}")
    show(rows)
    total_bad = bad
    if hs:
        t1 = time.time()
        rows2, bad2 = run(L2, verbose)
        print("\nLAYER 2 (HSPICE)")
        show(rows2)
        total_bad += bad2
    else:
        print("\nLAYER 2 (HSPICE): not run (use --hspice)")
    print("\nRESULT:", "FAIL" if total_bad else "OK")
    return 1 if total_bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
