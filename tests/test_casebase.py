"""Case base of old runs and the similar_runs skill (v5.1 Part B). Layer 1: a small fixture tree under a temp dir, no HSPICE, no network."""
import json
import os
import tempfile
import unittest
from pathlib import Path

from common import ROOT, TestCase  # noqa: F401  (sets sys.path)
import casebase as CB
import decisions as DC
import skills as SK


def mkrun(base, rel, tech="saed90", topo="auto:two_stage_OTA_miller", file="a.inc", subckt="tso", group="slew", kind="fail", test="tran_slew", cause="slew_not_current_limited", msg="the step is not current-limited", stopped=None, net="m1 a b c\n"):
    d = Path(base) / rel
    d.mkdir(parents=True)
    (d / "card.json").write_text(json.dumps({"topology": topo, "subckt": subckt, "bias_moves": [{"pin": "ibias", "factor": 2.5, "moved_by": "fine pass"}]}))
    (d / "context.json").write_text(json.dumps({"created": "2026-12-01 10:00:00", "technology": {"id": tech}, "circuit": {"file": file, "subckt": subckt}}))
    (d / "diagnostics.json").write_text(json.dumps({"analyses": [{"test_id": test, "status": "failed", "errors": [msg], "measures": {}}, {"test_id": "ac_loop", "status": "measured", "measures": {"gain": 40.0}}]}))
    (d / "diagnosis.json").write_text(json.dumps({"diagnoses": [{"group": group, "kind": kind, "tests": [test], "trigger": [msg], "chosen": cause, "script_top1": cause}]}))
    (d / "circuit.sp").write_text(net)
    if stopped:
        (d / "report_data.json").write_text(json.dumps({"stopped": {"text": stopped}}))
    return d


def tree():
    t = tempfile.mkdtemp(prefix="v51sim_cb_")
    mkrun(t, "r1", file="a.inc", subckt="tso")
    mkrun(t, "r1_dup", file="a.inc", subckt="tso")                                   # identical row, different run: merged
    mkrun(t, "r2", file="b.inc", subckt="fco", topo="auto:folded_cascode_OTA", tech="sky130", group="sat", kind="warn", test="ac_loop", cause="sat_wrong_vcm", msg="margin 90 mV", net="x\n")
    mkrun(t, "r3", file="c.inc", subckt="tso", tech="gf180", net="y\n")
    mkrun(t, "web_foreign/rf", file="f.inc", subckt="tso")                            # foreign: never read
    mkrun(t, "jku_run/r4", file="j.inc", subckt="tso")                                # foreign by name
    mkrun(t, "v5_report_check/main_saed90_t2", file="e.inc", subckt="t2", net="e\n")  # evaluation set: holdout
    mkrun(t, "r5stop", file="s.inc", subckt="tso", stopped="precheck failed", net="s\n")
    return Path(t)


class Builder(TestCase):
    def setUp(self):
        self.t = tree()
        self.out = self.t / "cases.jsonl"
        self.stats = CB.build(self.t, self.out)
        self.rows = [json.loads(l) for l in self.out.read_text().splitlines()]

    def test_scan_dedupe_foreign(self):
        runs = {r["run"] for r in self.rows}
        self.assertFalse(any("foreign" in r or "jku" in r for r in runs))
        slew = [r for r in self.rows if r["circuit_id"] == "a.inc:tso" and r["check"] == "slew"]
        self.assertEqual(len(slew), 1)
        self.assertEqual(slew[0]["n_runs"], 2)
        self.assertEqual(slew[0]["topology"], "tso")
        self.assertEqual(len({r["case_id"] for r in self.rows}), len(self.rows))
        self.assertIn("ibias x2.5", slew[0]["changed"])
        self.assertTrue(any(r["outcome"] == "stopped" for r in self.rows))

    def test_holdout_marking(self):
        ev = [r for r in self.rows if r["circuit_id"] == "e.inc:t2"]
        self.assertTrue(ev and all(r["holdout"] for r in ev))
        self.assertFalse(any(r["holdout"] for r in self.rows if r["circuit_id"] == "b.inc:fco"))

    def test_holdout_query(self):
        allr = CB.query("tso", "saed90", "tran_slew", holdout=False, cases=self.rows)
        self.assertTrue(allr)
        got = CB.query("t2", "saed90", "tran_slew", holdout=True, cases=self.rows)
        self.assertFalse(any(r["holdout"] for _, r in got))
        cur = CB.query("tso", "saed90", "tran_slew", cur_id="a.inc:tso", holdout=False, cases=self.rows)
        self.assertFalse(any(r["circuit_id"] == "a.inc:tso" for _, r in cur))
        sha = CB.query("tso", "saed90", "tran_slew", cur_sha=slew_sha(self.rows), holdout=False, cases=self.rows)
        self.assertFalse(any(r["circuit_id"] == "a.inc:tso" for _, r in sha))

    def test_ranking(self):
        got = CB.query("tso", "saed90", "tran_slew", cause="slew_not_current_limited", holdout=False, cases=self.rows)
        self.assertEqual(got[0][1]["circuit_id"], "a.inc:tso")
        self.assertEqual(got[0][0], 4 + 2 + 3 + 3)           # topology + pdk + test + cause
        self.assertTrue(all(got[i][0] >= got[i + 1][0] for i in range(len(got) - 1)))
        self.assertEqual([r["circuit_id"] for _, r in CB.query("tso", "gf180", "tran_slew", holdout=False, cases=self.rows)][0], "c.inc:tso")   # pdk breaks the tie
        grp = CB.query("fco", "sky130", "sat", holdout=False, cases=self.rows)       # group match scores 2 instead of 3
        self.assertEqual(grp[0][0], 4 + 2 + 2)
        self.assertEqual(CB.query("tso", "saed90", "nonexistent_check", holdout=False, cases=self.rows), [])   # the check must match
        self.assertLessEqual(len(CB.query("tso", "saed90", "tran_slew", holdout=False, cases=self.rows)), 3)


def slew_sha(rows):
    return [r for r in rows if r["circuit_id"] == "a.inc:tso" and r["check"] == "slew"][0]["netlist_sha"]


class Skill(TestCase):
    def setUp(self):
        self.t = tree()
        self.cases = self.t / "cases.jsonl"
        CB.build(self.t, self.cases)
        self.old = {k: os.environ.get(k) for k in ("TMAGE_CASES", "TMAGE_SIMRUNS", "TMAGE_HOLDOUT")}
        os.environ["TMAGE_CASES"] = str(self.cases)
        os.environ.pop("TMAGE_SIMRUNS", None)
        os.environ.pop("TMAGE_HOLDOUT", None)

    def tearDown(self):
        for k, v in self.old.items():
            os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)

    def test_skill_output_and_cite(self):
        env = SK.SkillEnv(card={"topology": "auto:two_stage_OTA_miller"}, tech="saed90")
        r = SK.call(env, "similar_runs", {"check": "tran_slew"})
        self.assertTrue(r["cases"])
        cid = r["cases"][0]["case_id"]
        self.assertTrue(r["cases"][0]["line"].startswith(cid))
        menu = [{"id": "param_fixable", "default": True}, {"id": "structural_card"}]
        ok, why, _ = DC.validate_answer({"pick": "structural_card", "cites": [cid], "why": "an old run"}, menu, {}, [], [{"name": "similar_runs", "result": r}])
        self.assertTrue(ok, why)
        ok, why, _ = DC.validate_answer({"pick": "structural_card", "cites": ["Kffffff"], "why": "an old run"}, menu, {}, [], [{"name": "similar_runs", "result": r}])
        self.assertFalse(ok)

    def test_current_circuit_is_never_returned(self):
        run = self.t / "r1"
        env = SK.SkillEnv(card={"topology": "tso"}, tech="saed90", run=run)
        r = SK.call(env, "similar_runs", {"check": "tran_slew"})
        got = {c["case_id"] for c in r["cases"]}
        mine = {x["case_id"] for x in map(json.loads, self.cases.read_text().splitlines()) if x["circuit_id"] == "a.inc:tso"}
        self.assertFalse(got & mine)

    def test_switch_off_and_upfront(self):
        os.environ["TMAGE_SIMRUNS"] = "0"
        self.assertNotIn("similar_runs", SK.upfront_names("D4"))
        self.assertNotIn("similar_runs", SK.decision_skills("D4"))
        self.assertEqual(SK.call(SK.SkillEnv(card={"topology": "tso"}, tech="saed90"), "similar_runs", {"check": "tran_slew"})["cases"], [])
        os.environ["TMAGE_SIMRUNS"] = "1"
        self.assertNotIn("similar_runs", SK.upfront_names("D4"))   # D4 is off by default (v5.1 evaluation, docs/69); R1 keeps the skill
        os.environ["TMAGE_SIMRUNS_D4"] = "1"
        try:
            self.assertIn("similar_runs", SK.upfront_names("D4"))
            self.assertIn("similar_runs", SK.decision_skills("D4"))
        finally:
            del os.environ["TMAGE_SIMRUNS_D4"]
        self.assertIn("similar_runs", SK.decision_skills("R1"))

    def test_empty_base(self):
        os.environ["TMAGE_CASES"] = str(self.t / "missing.jsonl")
        r = SK.call(SK.SkillEnv(card={"topology": "tso"}, tech="saed90"), "similar_runs", {"check": "tran_slew"})
        self.assertEqual(r["cases"], [])
        empty = Path(tempfile.mkdtemp(prefix="v51sim_cb_"))
        self.assertEqual(CB.build(empty, empty / "c.jsonl")["rows"], 0)
        self.assertEqual(CB.load(empty / "c.jsonl"), [])


if __name__ == "__main__":
    unittest.main()
