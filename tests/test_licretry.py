"""v5.9a: licence retry and simulations that did not run (engine/sim.py, engine/cardgen.py). Layer 1: a fake hspice, no pauses."""
import json
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from common import ROOT, TestCase  # noqa: F401
import agent as AG
import cardgen as G
import moreana as MA
import pipeline as P
import sim

FAKE = r'''#!/bin/sh
base="$4"; n=$(cat "$base.count.tmp" 2>/dev/null || cat "$HOME/$base.n" 2>/dev/null || echo 0); n=$((n+1)); echo $n > "$HOME/$base.n"
if [ "$n" -le "$FAKE_FAILS" ]; then
  echo "lic: Unable to checkout (hspice)" > "$base.lis"; echo "lic: Unable to checkout (hspice)"; exit 2
fi
printf 'title\n***** job concluded\n' > "$base.lis"
printf "\$DATA1 SOURCE='HSPICE'\n.TITLE 't'\n ad_plain temper alter#\n 4.0000e+01 25.0 1\n" > "$base.ma0"
'''


class Fake(TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.d = Path(t.name)
        self.wd = self.d / "cand0"
        self.wd.mkdir()
        (self.d / "hspice").write_text(FAKE)
        (self.d / "hspice").chmod(0o755)
        (self.d / "env.sh").write_text(f'export PATH="{self.d}:/usr/bin:/bin"\n')
        (self.wd / "x.sp").write_text("title\n.end\n")
        self.log, self.pauses = [], []
        for obj, name, val in ((sim, "_sleep", self.pauses.append), (sim, "on_event", self.log.append), (sim, "ENV_SH", self.d / "env.sh"),
                               (G, "ENV_SH", str(self.d / "env.sh"))):
            p = patch.object(obj, name, val)
            p.start()
            self.addCleanup(p.stop)

    def env(self, fails):
        return patch.dict(os.environ, {"FAKE_FAILS": str(fails), "HOME": str(self.d), "PATH": f"{self.d}:/usr/bin:/bin"})


class Sim(Fake):
    def test_fails_once_then_works(self):
        with self.env(0):
            normal = sim.run_hspice(self.wd, "x.sp")
            want = (sim.read_measures(self.wd, "x"), (self.wd / "x.lis").read_text())
        (self.d / "x.n").unlink()
        self.assertEqual(self.log, [])
        with self.env(1):
            r = sim.run_hspice(self.wd, "x.sp")
        self.assertEqual((r["rc"], r["stdout"]), (normal["rc"], normal["stdout"]))
        self.assertEqual((sim.read_measures(self.wd, "x"), (self.wd / "x.lis").read_text()), want)
        self.assertEqual(self.pauses, [sim.RETRY_PAUSES[0]])
        self.assertEqual(len(self.log), 1)
        self.assertIn("retry 1 of 3", self.log[0])
        self.assertEqual(sim.failure_lines(self.d), [])

    def test_fails_always(self):
        with self.env(99), self.assertRaises(P.LicenseError) as c:
            try:
                sim.run_hspice(self.wd, "x.sp")
            except Exception:                      # an optional-measurement handler must not swallow it
                self.fail("swallowed")
        for word in ("Unable to checkout", "Problem:", "Cause:", "Options:", "'x'"):
            self.assertIn(word, str(c.exception))
        self.assertEqual(self.pauses, list(sim.RETRY_PAUSES))
        self.assertEqual(len(self.log), 3)
        self.assertFalse((self.wd / "x.lis").exists())

    def test_success_with_a_first_server_message_is_not_a_failure(self):
        self.assertIsNone(sim.license_failure(0, "", "lic: Unable to checkout from server 1\n***** job concluded\n"))
        self.assertIsNone(sim.license_failure(1, "", "**error** unknown model\n"))

    def test_probe_step(self):
        """The observation that was lost silently: ad_plain of the psrr probe."""
        ag = AG.Agent.__new__(AG.Agent)
        ag.pl = SimpleNamespace(assemble=lambda *a: "title\n.end\n")
        ag.card, ag.subckt, ag.pred = {}, "x", {"done": 1}
        ag.scales = lambda *a: None
        with patch.object(AG.M, "build_probe", return_value=("", "")), patch.object(AG.M, "op_nodes", return_value={"out_d": 0.6}):
            with self.env(1):
                self.assertEqual(ag.probe(self.wd, "psrr", {"vcm": 0.6}), {"ad_plain": 40.0, "dc_out_plain": 0.6})
            (self.d / "psrr_probe.n").unlink()
            with self.env(99), self.assertRaises(sim.LicenseError):
                ag.probe(self.wd, "psrr", {"vcm": 0.6})

    def test_optional_analyses_do_not_swallow(self):
        with patch.object(MA.M, "applicable", return_value=(True, "")), patch.object(MA, "run_rejection", side_effect=sim.LicenseError("x")), \
                self.assertRaises(sim.LicenseError):
            MA.run_all(SimpleNamespace(card={"x": 1}), None, self.wd, {}, ["rejection"])

    def test_timeout_and_missing_command_are_reported(self):
        import subprocess
        with patch.object(sim.subprocess, "run", side_effect=subprocess.TimeoutExpired("hspice", 5)):
            self.assertEqual(sim.run_hspice(self.wd, "x.sp", timeout=5)["rc"], -1)
        with patch.object(sim.subprocess, "run", side_effect=FileNotFoundError):
            self.assertEqual(sim.run_hspice(self.wd, "x.sp")["rc"], -2)
        lines = sim.failure_lines(self.d)
        self.assertEqual(len(lines), 2)
        self.assertIn("TIMEOUT (5 s) in the test simulation 'x' (cand0)", lines[0])
        self.assertIn("not found", lines[1])


class Card(Fake):
    def test_once_then_works_and_always(self):
        with self.env(1):
            self.assertIn("job concluded", G.run_hspice(str(self.wd), "c", "title\n.end\n", check_mos=False))
        self.assertEqual(len(self.log), 1)
        with self.env(99), self.assertRaises(sim.LicenseError):
            G.run_hspice(str(self.wd), "d", "title\n.end\n", check_mos=False)
        self.assertEqual(self.pauses, [sim.RETRY_PAUSES[0]] + list(sim.RETRY_PAUSES))

    def test_missing_command_is_reported(self):
        (self.d / "hspice").unlink()
        with patch.dict(os.environ, {"PATH": "/usr/bin:/bin"}), self.assertRaises(G.SimError):
            G.run_hspice(str(self.wd), "c", "title\n.end\n")
        self.assertIn("command not found", sim.failure_lines(self.d)[0])


if __name__ == "__main__":
    unittest.main()
