"""v5.4 block library (engine/blocks.py), decision N1 (engine/n1.py, decisions.decide_topology), rename / shuffle / dummy invariance (scripts/eval_blocks.perturb). Layer 1."""
import json
import tempfile
import unittest

from common import ROOT, TestCase  # noqa: F401
import blocks as BL
import decisions as DC
import n1
import skills as SK
import eval_blocks as EB

TT = ROOT / "knowledge/topo_tests"


def an(name):
    return BL.analyze(str(TT / name))


def kinds(r):
    return {b["kind"] for b in r["blocks"]}


class Library(TestCase):
    def test_every_kind_has_a_source_with_page_or_label(self):
        for k, s in BL.SOURCES.items():
            self.assertRegex(s, r"p\.\d+|sayfa kontrol edilecek", k)
        for k in BL.LABELS:
            self.assertIn(k, BL.TOPOLOGY_SOURCES)

    def test_5t(self):
        r = an("t01_nmos_5t_mirror.sp")
        self.assertEqual(BL.best_topology(r), "5T OTA")
        self.assertTrue({"diff_pair", "current_mirror", "tail_current_source"} <= kinds(r))
        self.assertEqual({k: r["roles"][0][k] for k in ("inp", "inn", "out", "vdd", "vss")}, {"inp": "vinp", "inn": "vinn", "out": "vout", "vdd": "vdd", "vss": "vss"})

    def test_two_stage_miller_with_nulling_resistor(self):
        r = an("t09_two_stage_miller.sp")
        self.assertEqual(BL.best_topology(r), "two-stage Miller")
        self.assertTrue({"cs_gain_stage", "miller_compensation"} <= kinds(r))
        m = [b for b in r["blocks"] if b["kind"] == "miller_compensation"][0]
        self.assertEqual(sorted(m["devices"]), ["cc", "rz"])
        self.assertEqual(m["element"], "R+C")
        self.assertEqual(r["roles"][0]["bias"][0]["kind"], "bias_current")

    def test_folded_and_telescopic(self):
        f = an("t08_folded_cascode.sp")
        self.assertEqual(BL.best_topology(f), "folded cascode")
        self.assertEqual(sum(1 for b in f["blocks"] if b["kind"] == "folded_cascode_branch"), 2)
        t = an("t06_nmos_telescopic.sp")
        self.assertEqual(BL.best_topology(t), "telescopic")
        self.assertIn("cascode_mirror", kinds(t))

    def test_unknown_is_always_a_candidate_and_wins_outside_the_library(self):
        for n in ("t03_nmos_resistor_load.sp", "t10_fd_resistor_cmfb.sp", "t11_latch_comparator.sp", "t18_not_da_inverter_chain.sp", "t07_nmos_degen_resistor.sp"):
            r = an(n)
            self.assertIn("unknown", [t["label"] for t in r["topologies"]])
            self.assertEqual(BL.best_topology(r), "unknown", n)
            self.assertTrue(all(0.0 <= t["score"] <= 1.0 for t in r["topologies"]))

    def test_foreign_pdk_needs_the_record_or_autodetect(self):
        r = BL.analyze(str(ROOT / "validation/xpdk/sky130/da.sp"))
        self.assertEqual(BL.best_topology(r), "5T OTA")

    def test_find_pairs_internal_flag_is_order_independent(self):
        # defaultdict pollution bug of topoclass.find_pairs: a source-net lookup of an earlier pair made a gate net look like a drain net
        a = BL.analyze(str(ROOT / "knowledge/golden90/10_BIO/dut.inc"))
        self.assertEqual(BL.best_topology(a), "two-stage Miller")


class Perturbation(TestCase):
    FILES = ["t01_nmos_5t_mirror.sp", "t09_two_stage_miller.sp", "t08_folded_cascode.sp", "t06_nmos_telescopic.sp", "t03_nmos_resistor_load.sp"]

    def variant(self, name, how, seed=7):
        p = TT / name
        txt = p.read_text()
        G, _ = BL.load_graph(str(p))
        rails = (sorted(G.sup_pos)[0], sorted(G.sup_neg)[0])
        nets = sorted(n for n in ({m.d for m in G.mos} | {m.g for m in G.mos}) if n not in G.pinset and n not in G.sup)
        t, nm, dm = EB.perturb(txt, how, seed, rails, nets[0] if nets else None)
        d = tempfile.mkdtemp()
        f = d + "/x.sp"
        open(f, "w").write(t)
        return BL.analyze(f), nm

    def test_renamed_shuffled_dummy_keep_topology_and_roles(self):
        for n in self.FILES:
            base = an(n)
            for how in ({"renamed"}, {"shuffled"}, {"dummy"}, {"renamed", "dummy", "shuffled"}):
                r, nm = self.variant(n, how)
                self.assertEqual(BL.best_topology(r), BL.best_topology(base), (n, how))
                for k in ("inp", "inn", "out", "vdd", "vss"):
                    self.assertEqual(r["roles"][0][k], nm.get(base["roles"][0][k], base["roles"][0][k]), (n, how, k))

    def test_rename_leaves_no_original_name(self):
        _, nm = self.variant("t01_nmos_5t_mirror.sp", {"renamed"})
        self.assertNotIn("vinp", nm.values())
        self.assertTrue(all(v.startswith("n") for v in nm.values()))


R5 = None


def result5():
    return an("t01_nmos_5t_mirror.sp")


class FakeChat:
    def __init__(self, *replies):
        self.replies, self.seen = list(replies), []

    def __call__(self, url, model, msgs, tools=None, **k):
        self.seen.append(msgs)
        return {"text": json.dumps(self.replies.pop(0)), "tool_calls": [], "ms": 1, "prompt_tokens": 100, "output_tokens": 20}


def run_n1(reply, verify=None, res=None, G=None):
    d = DC.Decider(SK.SkillEnv(card={"roles": {}}), run=tempfile.mkdtemp(), url="u", model="m", chat=FakeChat(reply), use_skills=False, use_lessons=False)
    res = res or result5()
    return n1.decide(d, res, G=G, verify=verify)


class Menu(TestCase):
    def test_menu_rows(self):
        rows = n1.build_menu(result5())
        ids = [r["id"] for r in rows]
        self.assertEqual(ids[0], "h1")
        self.assertIn("h3", ids)   # swapped polarity
        self.assertTrue(any(r["values"]["topology"] == "unknown" for r in rows))
        self.assertEqual(rows[0]["values"]["topology"], "5T OTA")
        full = DC.with_ask(rows)
        self.assertEqual(full[-1]["id"], "ask_user")
        self.assertEqual(DC.default_of(full), "h1")

    def test_no_pair_no_menu(self):
        self.assertEqual(n1.build_menu(an("t18_not_da_inverter_chain.sp")), [])
        rec, row = run_n1({"pick": "h1", "cites": [], "why": "x"}, res=an("t18_not_da_inverter_chain.sp"))
        self.assertEqual(rec["provenance"], "script_default")
        self.assertIsNone(row)


class Decision(TestCase):
    OK = {"pick": "h1", "cites": ["evidence.topology_scores"], "why": "the script best row fits the blocks"}

    def test_agree(self):
        rec, row = run_n1(self.OK)
        self.assertEqual((rec["provenance"], rec["final_id"], row["values"]["topology"]), ("llm_agree", "h1", "5T OTA"))

    def test_role_pick_with_passing_verification(self):
        rec, row = run_n1({"pick": "h3", "cites": ["evidence.topology_scores"], "why": "swapped inputs"}, verify=lambda r: (True, {"ac_sign": "confirmed"}))
        self.assertEqual((rec["provenance"], rec["final_id"], row["values"]["inp"]), ("llm_pick", "h3", "vinn"))

    def test_label_only_deviation_is_kept_at_the_script_label(self):
        rec, row = run_n1({"pick": "h5", "cites": ["evidence.topology_scores"], "why": "no cs stage"}, verify=lambda r: (True, {"ac_sign": "confirmed"}))
        self.assertEqual((rec["provenance"], rec["final_id"], row["values"]["topology"]), ("llm_rejected", "h1", "5T OTA"))

    def test_pick_failing_verification_falls_back_to_default(self):
        rec, row = run_n1({"pick": "h3", "cites": ["evidence.topology_scores"], "why": "swap"}, verify=lambda r: (False, {"ac_sign": "flip"}))
        self.assertEqual((rec["provenance"], rec["final_id"], row["id"]), ("llm_rejected", "h1", "h1"))

    def test_id_outside_the_menu_rejected(self):
        rec, row = run_n1({"pick": "h9", "cites": [], "why": "x"})
        self.assertEqual((rec["provenance"], rec["final_id"]), ("llm_rejected", "h1"))

    def test_ask_user_stops(self):
        rec, row = run_n1({"pick": "ask_user", "cites": [], "why": "unclear"})
        self.assertEqual(rec["provenance"], "llm_ask_user")
        self.assertTrue(rec["stop"])

    def test_names_ok(self):
        uni = {"m1", "tail", "d1"}
        self.assertFalse(n1.names_ok("the pair m1 and net tail", "only h1 here", uni)[0])
        self.assertTrue(n1.names_ok("the pair m1", "devices m1 m2", uni)[0])
        self.assertTrue(n1.names_ok("a normal sentence about gain", "x", uni)[0])

    def test_invented_name_in_why_rejected(self):
        old = n1.MAX_EVIDENCE_DEVICES
        n1.MAX_EVIDENCE_DEVICES = 0   # no device list in the evidence: nets such as 'tail' appear nowhere
        try:
            G, _ = BL.load_graph(str(TT / "t01_nmos_5t_mirror.sp"))
            rec, _ = run_n1({"pick": "h1", "cites": ["evidence.topology_scores"], "why": "net tail carries the current"}, G=G)
        finally:
            n1.MAX_EVIDENCE_DEVICES = old
        self.assertEqual(rec["provenance"], "llm_rejected")
        self.assertIn("not in the menu", rec["reason"])

    def test_d1_wiring(self):
        d = DC.Decider(SK.SkillEnv(card={"roles": {}}), run=tempfile.mkdtemp(), url="u", model="m", chat=FakeChat(self.OK), use_skills=False, use_lessons=False)
        rec, row = DC.decide_topology(d, result5())
        self.assertEqual(rec["decision"], "N1")
        self.assertEqual(row["values"]["topology"], "5T OTA")

    def test_system_prompt_budget(self):
        self.assertLessEqual(DC.est_tokens(DC.SYSTEM), DC.SYSTEM_TOKEN_BUDGET)
        self.assertIn("N1", DC.SYSTEM)


class Verify(TestCase):
    def card(self, triode=(), verdict="confirmed"):
        return {"auto": {"triode_devices_at_vcm": list(triode), "devices_never_saturated": [], "ac_sign_check": {"verdict": verdict}}, "bias": {"vcm": 0.6}}

    def row(self):
        return n1.build_menu(result5())[0]

    def test_ok(self):
        ok, d = n1.verify_pick(result5(), self.row(), lambda roles: self.card())
        self.assertTrue(ok)
        self.assertEqual(d["ac_sign"], "confirmed")

    def test_pair_in_triode_fails(self):
        ok, d = n1.verify_pick(result5(), self.row(), lambda roles: self.card(triode=["m1"]))
        self.assertFalse(ok)
        self.assertEqual(d["pair_triode"], ["m1"])

    def test_mirror_in_triode_fails(self):
        ok, d = n1.verify_pick(result5(), self.row(), lambda roles: self.card(triode=["mp1"]))
        self.assertFalse(ok)
        self.assertTrue(d["mirror_triode"])

    def test_polarity_flip_fails(self):
        self.assertFalse(n1.verify_pick(result5(), self.row(), lambda roles: self.card(verdict="flip"))[0])

    def test_card_error_fails(self):
        def boom(roles):
            raise ValueError("Problem: x")
        ok, d = n1.verify_pick(result5(), self.row(), boom)
        self.assertFalse(ok)
        self.assertIn("Problem", d["error"])

    def test_user_roles_mapping(self):
        r = n1.user_roles_of(self.row())
        self.assertEqual(r["vinp"], "input_pos")
        self.assertEqual(r["vout"], "output")


NESTED_DEF = """* synthetic: sub-subckt defined inside its parent (header, nested definition, then the parent body), magic / xschem style
.subckt amp inm inp out avdd avss ibias
.subckt amp_slice inm inp o avdd avss bn
X0 ypp inm tl avss n12 w=2u l=0.2u
X1 ypm inp tl avss n12 w=2u l=0.2u
X2 ypp ypp avdd avdd p12 w=2u l=0.2u
X3 ypm ypp avdd avdd p12 w=2u l=0.2u
X4 tl bn avss avss n12 w=2u l=0.2u
X5 o ypm avdd avdd p12 w=4u l=0.2u
X6 o bn avss avss n12 w=4u l=0.2u
.ends
Xamp_slice_0 inm inp out avdd avss ibias amp_slice
X9 ibias ibias avss avss n12 w=2u l=0.2u
.ends
"""
PASS_GATED = """* synthetic: Iref reaches the diode only through a pass transistor whose gate is the enable pin EN
.subckt pg inp inn out vdd vss iref en
mp0 iref en vg vss n12 w=2u l=0.5u
m1 vg vg vss vss n12 w=4u l=0.5u
m2 tail vg vss vss n12 w=8u l=0.5u
m3 d1 inp tail vss n12 w=4u l=0.2u
m4 out inn tail vss n12 w=4u l=0.2u
m5 d1 d1 vdd vdd p12 w=4u l=0.2u
m6 out d1 vdd vdd p12 w=4u l=0.2u
.ends
"""


class ExtraRobustness(TestCase):
    """docs/71 E1, E2 (unseen benchmark findings, synthetic netlists written here)"""

    def test_e1_nested_subckt_definition_is_flattened_with_hierarchical_names(self):
        r = BL.analyze(NESTED_DEF, "amp")
        self.assertEqual(r["devices"], 8)
        self.assertEqual(BL.best_topology(r), "two-stage Miller")
        pair = [b for b in r["blocks"] if b["kind"] == "diff_pair"][0]["devices"]
        self.assertTrue(all(d.startswith("xamp_slice_0.") for d in pair), pair)
        self.assertEqual(r["roles"][0]["out"], "out")

    def test_e1_parent_body_after_nested_definition_is_not_lost(self):
        import cardgen
        d = tempfile.mkdtemp()
        open(d + "/n.sp", "w").write(NESTED_DEF)
        nl = cardgen.parse_netlist(d + "/n.sp")
        self.assertEqual(len(nl.subckts["amp"].elems), 2)
        self.assertEqual(len(nl.subckts["amp_slice"].elems), 7)

    def test_e2_pass_gated_bias_pin(self):
        import cardgen
        d = tempfile.mkdtemp()
        open(d + "/p.sp", "w").write(PASS_GATED)
        nl = cardgen.parse_netlist(d + "/p.sp")
        mos = cardgen.flatten(nl, "pg")[0]
        self.assertEqual([m.name for m in cardgen.current_pin_diodes(mos, [], "iref")], ["m1"])
        r = BL.analyze(PASS_GATED, "pg")
        kinds_ = {b["pin"]: b["kind"] for b in r["roles"][0]["bias"]}
        self.assertEqual(kinds_["iref"], "bias_current")
        self.assertEqual(kinds_["en"], "bias_voltage")


if __name__ == "__main__":
    unittest.main()


class Round2Rules(TestCase):
    """docs/71 part 5: two-stage with a folded-cascode first stage, three-stage, 5T with a cascoded load, missing model message (own netlists, inline)."""
    FC2 = """.subckt fc2 vbn vbp vbc vbn2 ibs vdd vinn vinp vout vss
mtail tail vbn vss vss n12 w=8u l=0.3u nf=2
m1 n1 vinp tail vss n12 w=4u l=0.3u nf=2
m2 n2 vinn tail vss n12 w=4u l=0.3u nf=2
mf1 n1 vbp vdd vdd p12 w=12u l=0.3u nf=2
mf2 n2 vbp vdd vdd p12 w=12u l=0.3u nf=2
mpc1 n3 vbc n1 vdd p12 w=12u l=0.3u nf=2
mpc2 o1 vbc n2 vdd p12 w=12u l=0.3u nf=2
mnc1 n3 vbn2 n5 vss n12 w=4u l=0.3u nf=2
mnc2 o1 vbn2 n6 vss n12 w=4u l=0.3u nf=2
mnb1 n5 n3 vss vss n12 w=4u l=0.3u nf=2
mnb2 n6 n3 vss vss n12 w=4u l=0.3u nf=2
m6 vout o1 vdd vdd p12 w=32u l=0.5u nf=8
m7 vout ibs vss vss n12 w=16u l=0.5u nf=8
cc o1 vout 1p
.ends fc2
"""
    THREE = FC2.replace("m6 vout o1 vdd vdd p12 w=32u l=0.5u nf=8\nm7 vout ibs vss vss n12 w=16u l=0.5u nf=8\ncc o1 vout 1p\n",
                        "m6 o2 o1 vdd vdd p12 w=32u l=0.5u nf=8\nm7 o2 ibs vss vss n12 w=16u l=0.5u nf=8\nm8 vout o2 vss vss n12 w=32u l=0.5u nf=8\nm9 vout ibs2 vdd vdd p12 w=32u l=0.5u nf=8\ncc o1 o2 1p\ncc2 o2 vout 1p\n").replace("ibs vdd", "ibs ibs2 vdd")
    WILSON = """.subckt wl vb vdd vinn vinp vout vss
mtail tail vb vss vss n12 w=8u l=0.5u nf=2
m1 d1 vinp tail vss n12 w=8u l=0.5u nf=2
m2 vout vinn tail vss n12 w=8u l=0.5u nf=2
mp1 d1 d1 vdd vdd p12 w=8u l=0.5u nf=2
mp2 x d1 vdd vdd p12 w=8u l=0.5u nf=2
mpc vout vb x vdd p12 w=8u l=0.5u nf=2
.ends wl
"""

    def _an(self, text):
        d = tempfile.mkdtemp(prefix="v54ext2_t_")
        p = d + "/c.sp"
        open(p, "w").write(text)
        return BL.analyze(p)

    def test_two_stage_with_folded_cascode_first_stage(self):
        r = self._an(self.FC2)
        self.assertEqual(BL.best_topology(r), "two-stage Miller")
        self.assertEqual(r["topology_evidence"]["first_stage"], "folded cascode")

    def test_three_stage_is_its_own_class(self):
        r = self._an(self.THREE)
        self.assertEqual(BL.best_topology(r), "three-stage (nested Miller)")
        self.assertIn("three-stage (nested Miller)", BL.TOPOLOGY_SOURCES)

    def test_cascoded_mirror_load_is_not_5t(self):
        r = self._an(self.WILSON)
        self.assertNotEqual(BL.best_topology(r), "5T OTA")
        self.assertFalse(r["topology_evidence"]["plain_mirror_load"])

    def test_unknown_model_gives_problem_cause_options(self):
        d = tempfile.mkdtemp(prefix="v54ext2_t_")
        p = d + "/c.sp"
        open(p, "w").write(".subckt a i1 i2 o vdd vss\nX1 o i1 vss vss mystery_nfet w=1 l=1\nX2 o i2 vss vss mystery_nfet w=1 l=1\n.ends a\n")
        with self.assertRaises(ValueError) as cm:
            BL.analyze(p)
        msg = str(cm.exception)
        for k in ("Problem:", "Cause:", "Options:", "mystery_nfet"):
            self.assertIn(k, msg)
