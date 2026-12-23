"""Cross-family voting (engine/vote.py, docs/72): combine rules, provenance, dropped votes, one voter = single-model path. Layer 1, fake LLM only."""
import json
import tempfile
from pathlib import Path

from common import ROOT, TestCase  # noqa: F401
import decisions as DC
import skills as SK
import vote as VT

MENU = [{"id": "a", "label": "A", "values": {"v": 0.5}, "default": True}, {"id": "b", "label": "B", "values": {"v": 0.9}}, {"id": "c", "label": "C", "values": {"v": 1.2}}]
EV = {"icmr": [0.1, 0.62]}


def ans(pick, cites=("evidence.icmr",), why="ok"):
    return {"text": json.dumps({"pick": pick, "cites": list(cites), "why": why}), "tool_calls": [], "ms": 1, "prompt_tokens": 10, "output_tokens": 5}


def by_model(table):
    """fake chat keyed by model: value = reply dict, or an Exception to raise."""
    seen = []

    def f(url, model, msgs, tools=None, **k):
        seen.append((model, url))
        r = table[model]
        if isinstance(r, Exception):
            raise r
        return r
    f.seen = seen
    return f


def voters(*ms, w=None):
    return [{"model": m, "url": "http://h%d:1" % (i % 2), "weight": (w or {}).get(m, 1.0), "key": m} for i, m in enumerate(ms)]


def dec(table, vs, **kw):
    d = DC.Decider(SK.SkillEnv(card={"topology": "tso"}), run=tempfile.mkdtemp(), url="http://h0:1", model=vs[0]["model"] if vs else "m", chat=by_model(table), use_skills=False, voters=vs, **kw)
    return d


class Combine(TestCase):
    def v(self, final, w=1.0, valid=True):
        return {"valid": valid, "final": final, "weight": w, "model": "m"}

    def test_unanimous(self):
        c = VT.combine([self.v("b"), self.v("b"), self.v("b")], "a")
        self.assertEqual((c["mode"], c["final"], c["share"]), ("unanimous", "b", 1.0))

    def test_majority_two_to_one(self):
        c = VT.combine([self.v("b"), self.v("b"), self.v("a")], "a")
        self.assertEqual((c["mode"], c["final"]), ("majority", "b"))

    def test_two_voters_disagree_is_tie(self):
        c = VT.combine([self.v("b"), self.v("a")], "a")
        self.assertEqual((c["mode"], c["final"]), ("tie", "a"))

    def test_weights_decide_but_low_share_is_tie(self):
        self.assertEqual(VT.combine([self.v("b", 0.9), self.v("a", 0.3)], "a")["mode"], "majority")   # share 0.75
        self.assertEqual(VT.combine([self.v("b", 0.9), self.v("a", 0.7)], "a")["mode"], "tie")        # share 0.5625 < 0.6

    def test_invalid_votes_dropped(self):
        c = VT.combine([self.v("b"), self.v("a", valid=False), self.v("a", valid=False)], "a")
        self.assertEqual((c["mode"], c["n_valid"], c["n_dropped"]), ("single", 1, 2))
        self.assertEqual(VT.combine([self.v("a", valid=False)], "a")["mode"], "none")


class Weights(TestCase):
    def test_parse_voters_zero_weight_dropped(self):
        w = {"source": "t", "weights": {"m1@h1:11434": 0.0, "m2@h2:11434": 0.8}}
        vs = VT.parse_voters("m1@http://h1:11434,m2@http://h2:11434,m3@http://h3:11434", weights=w)
        self.assertEqual([(v["model"], v["weight"]) for v in vs], [("m2", 0.8), ("m3", 1.0)])

    def test_weights_file_has_source(self):
        w = VT.load_weights()
        self.assertTrue(w["source"])

    def test_env_default_off(self):
        self.assertFalse(VT.enabled())
        self.assertEqual(VT.configured_voters(), [])


class Decide(TestCase):
    def test_majority_non_default_pick_passes(self):
        t = {"m0": ans("b"), "m1": ans("b"), "m2": ans("a")}
        r = dec(t, voters("m0", "m1", "m2")).decide("D4:x:class", "q", MENU, EV, vote=True)
        self.assertEqual((r["provenance"], r["final_id"]), ("vote_majority", "b"))
        self.assertEqual(r["vote"]["n_valid"], 3)
        self.assertAlmostEqual(r["vote"]["agreement"], 0.6667, 3)
        self.assertEqual(r["llm_calls"], 3)

    def test_unanimous_default(self):
        t = {m: ans("a") for m in ("m0", "m1", "m2")}
        r = dec(t, voters("m0", "m1", "m2")).decide("D4:x:class", "q", MENU, EV, vote=True)
        self.assertEqual((r["provenance"], r["final_id"]), ("vote_unanimous", "a"))

    def test_split_falls_back_to_default(self):
        t = {"m0": ans("a"), "m1": ans("b"), "m2": ans("c")}
        r = dec(t, voters("m0", "m1", "m2")).decide("D4:x:class", "q", MENU, EV, vote=True)
        self.assertEqual((r["provenance"], r["final_id"]), ("vote_tie_script_default", "a"))

    def test_invalid_vote_dropped_and_check_applies_per_voter(self):
        t = {"m0": ans("b", cites=("L99",)), "m1": ans("b"), "m2": ans("b")}   # m0 cites an unknown lesson -> dropped
        r = dec(t, voters("m0", "m1", "m2")).decide("D4:x:class", "q", MENU, EV, vote=True)
        self.assertEqual((r["provenance"], r["vote"]["n_valid"], r["vote"]["n_dropped"]), ("vote_unanimous", 2, 1))
        t = {m: ans("b") for m in ("m0", "m1", "m2")}   # the script check rejects b for every voter: the vote cannot override it
        r = dec(t, voters("m0", "m1", "m2")).decide("D4:x:class", "q", MENU, EV, vote=True, check=lambda p: (False, {}))
        self.assertEqual((r["provenance"], r["final_id"]), ("llm_rejected", "a"))

    def test_host_down_votes_with_the_rest(self):
        t = {"m0": ans("b"), "m1": OSError("host down"), "m2": ans("b")}
        r = dec(t, voters("m0", "m1", "m2")).decide("D4:x:class", "q", MENU, EV, vote=True)
        self.assertEqual((r["provenance"], r["final_id"], r["vote"]["n_dropped"]), ("vote_unanimous", "b", 1))

    def test_all_down_is_script_default(self):
        t = {m: OSError("down") for m in ("m0", "m1")}
        r = dec(t, voters("m0", "m1")).decide("D4:x:class", "q", MENU, EV, vote=True)
        self.assertEqual((r["provenance"], r["final_id"]), ("script_default", "a"))

    def test_one_valid_vote_equals_single_model_path(self):
        single = DC.Decider(SK.SkillEnv(card={"topology": "tso"}), run=tempfile.mkdtemp(), url="u", model="m0", chat=by_model({"m0": ans("b")}), use_skills=False)
        rs = single.decide("D4:x:class", "q", MENU, EV, vote=True)
        t = {"m0": ans("b"), "m1": OSError("down")}
        rv = dec(t, voters("m0", "m1")).decide("D4:x:class", "q", MENU, EV, vote=True)
        self.assertEqual((rv["provenance"], rv["final_id"], rv["pick_id"]), (rs["provenance"], rs["final_id"], rs["pick_id"]))
        # one configured voter: no vote block, the single path
        r1 = dec({"m0": ans("b")}, voters("m0")).decide("D4:x:class", "q", MENU, EV, vote=True)
        self.assertEqual((r1["provenance"], r1["final_id"], "vote" in r1), ("llm_pick", "b", False))

    def test_vote_flag_off_uses_single_model(self):
        t = {"m0": ans("b"), "m1": ans("a"), "m2": ans("a")}
        f = by_model(t)
        d = DC.Decider(SK.SkillEnv(card={"topology": "tso"}), run=tempfile.mkdtemp(), url="u", model="m0", chat=f, use_skills=False, voters=voters("m0", "m1", "m2"))
        r = d.decide("D3", "q", MENU, EV)   # vote not requested
        self.assertEqual(r["provenance"], "llm_pick")
        self.assertEqual(len(f.seen), 1)

    def test_same_host_runs_one_after_the_other(self):
        import threading
        import time
        active, peak = [0], [0]
        lock = threading.Lock()

        def f(url, model, msgs, tools=None, **k):
            with lock:
                active[0] += 1
                peak[0] = max(peak[0], active[0])
            time.sleep(0.05)
            with lock:
                active[0] -= 1
            return ans("a")
        vs = [{"model": f"m{i}", "url": "http://same:1", "weight": 1.0, "key": f"m{i}"} for i in range(3)]
        d = DC.Decider(SK.SkillEnv(card={"topology": "tso"}), run=tempfile.mkdtemp(), url="u", model="m0", chat=f, use_skills=False, voters=vs)
        d.decide("D4:x:class", "q", MENU, EV, vote=True)
        self.assertEqual(peak[0], 1)
