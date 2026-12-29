"""Complementary input pair (v5.7 WP10): the record appears for complementary circuits only."""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "engine"))
import blocks as B  # noqa: E402
import cardgen  # noqa: E402
import topoclass as TC  # noqa: E402


def _p(name):
    return os.path.join(ROOT, "knowledge", "topo_tests", name + ".sp")


def test_complementary_detected():
    for name in ("t12_rail_to_rail", "t19_complementary_cascode_tail"):
        assert set(TC.classify(_p(name))["complementary_input"]) == {"nmos", "pmos"}
        assert "complementary_input" in [b["kind"] for b in B.analyze(_p(name))["blocks"]]


def test_others_untouched():
    for name in ("t01_nmos_5t_mirror", "t09_two_stage_miller", "t08_folded_cascode"):
        assert "complementary_input" not in TC.classify(_p(name))
        assert "complementary_input" not in [b["kind"] for b in B.analyze(_p(name))["blocks"]]


def test_either_pair_range():
    rows = [{"v": v, "fails_m": f} for v, f in ((0.0, ["mn1"]), (0.5, []), (1.0, ["mp1"]), (1.2, ["mp1", "mx"]))]
    assert cardgen.either_pair_range(rows, [{"mn1"}, {"mp1"}]) == [0.0, 1.0]
    bad = [dict(v=v / 10.0, fails_m=["mn1", "mp1", "mx"]) for v in range(3)]   # M-132: no VCM keeps one pair group saturated (rodovalho)
    assert cardgen.either_pair_range(bad, [{"mn1"}, {"mp1"}]) is None
    assert cardgen.either_pair_range([], [{"mn1"}, {"mp1"}]) is None
