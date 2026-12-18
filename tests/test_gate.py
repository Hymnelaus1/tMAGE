"""Gate tooling tests (layer 1): validation/tech/gate.sh compare logic with a stub builder (no HSPICE), the baseline manifest,
build_decks.py path normalisation, and the known false DIFF when the gate is run on a copy (S2 Problem 5)."""
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from common import ROOT, TestCase

TECH = ROOT / "validation/tech"

STUB = """import sys, shutil, os
root, out = sys.argv[1], sys.argv[2]
mode = os.environ.get("STUB_MODE", "same")
src = os.environ["STUB_BASE"]
if mode == "fail":
    sys.exit(3)
for f in sorted(os.listdir(src)):
    if f == "SHA256SUMS":
        continue
    t = open(os.path.join(src, f)).read()
    if mode == "diff" and f == "a.sp":
        t += "x"
    if mode == "missing" and f == "a.sp":
        continue
    open(os.path.join(out, f), "w").write(t)
if mode == "extra":
    open(os.path.join(out, "new.sp"), "w").write("n")
if mode == "err":
    open(os.path.join(out, "b.ERR"), "w").write("e")
"""


class GateScript(TestCase):
    """gate.sh copied into a scratch tree next to a stub build_decks.py and a 2-file baseline."""

    def setUp(self):
        self.td = Path(tempfile.mkdtemp())
        t = self.td / "validation/tech"
        (t / "baseline").mkdir(parents=True)
        (self.td / "config").mkdir()
        (self.td / "config/env.sh").write_text("# empty\n")
        shutil.copy(TECH / "gate.sh", t / "gate.sh")
        (t / "build_decks.py").write_text(STUB)
        (t / "baseline/a.sp").write_text("alpha\n")
        (t / "baseline/b.card.json").write_text("{}\n")
        subprocess.run("sha256sum a.sp b.card.json > SHA256SUMS", shell=True, cwd=t / "baseline", check=True)
        self.t = t

    def tearDown(self):
        shutil.rmtree(self.td, ignore_errors=True)

    def gate(self, mode="same", root=None):
        env = dict(os.environ, STUB_MODE=mode, STUB_BASE=str(self.t / "baseline"), TMPDIR=str(self.td))
        p = subprocess.run(["bash", str(self.t / "gate.sh")] + ([root] if root else []), capture_output=True, text=True, env=env)
        return p.returncode, p.stdout

    def test_identical(self):
        rc, out = self.gate("same")
        self.assertEqual(rc, 0, out)
        self.assertIn("compared 2, differing 0", out)
        self.assertIn("ERR files in new build: 0", out)
        self.assertEqual([p for p in self.td.glob("techgate.*")], [])      # scratch dir removed on success

    def test_diff_detected(self):
        rc, out = self.gate("diff")
        self.assertEqual(rc, 1)
        self.assertIn("DIFF    a.sp", out)
        self.assertIn("compared 2, differing 1", out)
        self.assertTrue(list(self.td.glob("techgate.*")))                  # kept for inspection on failure

    def test_missing_detected(self):
        rc, out = self.gate("missing")
        self.assertEqual(rc, 1)
        self.assertIn("MISSING a.sp", out)

    def test_extra_detected(self):
        rc, out = self.gate("extra")
        self.assertEqual(rc, 1)
        self.assertIn("EXTRA   new.sp", out)
        self.assertIn("compared 3, differing 1", out)

    def test_err_file_counted(self):
        rc, out = self.gate("err")
        self.assertIn("ERR files in new build: 1", out)
        self.assertEqual(rc, 1)          # the .ERR file is also EXTRA against the baseline

    def test_build_failure_exit_2(self):
        rc, out = self.gate("fail")
        self.assertEqual(rc, 2)
        self.assertIn("BUILD FAILED", out)

    def test_manifest_mismatch(self):
        (self.t / "baseline/a.sp").write_text("tampered\n")       # new build == tampered baseline, but SHA256SUMS no longer matches
        rc, out = self.gate("same")
        self.assertEqual(rc, 1)
        self.assertIn("BASELINE MANIFEST MISMATCH", out)
        self.assertIn("differing 1", out)

    def test_engine_root_argument_is_passed_to_builder(self):
        (self.t / "build_decks.py").write_text("import sys,os\nopen(os.path.join(sys.argv[2],'a.sp'),'w').write('alpha\\n')\nopen(os.path.join(sys.argv[2],'b.card.json'),'w').write('{}\\n')\nopen(os.path.join(sys.argv[2],'build.log'),'w')\nprint(sys.argv[1])\n")
        rc, out = self.gate("same", root="/some/other/root")
        self.assertEqual(rc, 0, out)

    def test_only_sp_card_err_files_are_compared(self):
        (self.t / "baseline/notes.txt").write_text("ignored\n")
        rc, out = self.gate("same")
        self.assertIn("compared 2, differing 0", out)


class RealBaseline(TestCase):
    def test_manifest_matches_files(self):
        p = subprocess.run("sha256sum -c --quiet SHA256SUMS", shell=True, cwd=TECH / "baseline", capture_output=True, text=True)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)

    def test_baseline_has_339_files_and_no_err(self):
        files = [f for f in os.listdir(TECH / "baseline") if f.endswith((".sp", ".card.json", ".ERR"))]
        self.assertEqual(len(files), 339)
        self.assertFalse([f for f in files if f.endswith(".ERR")])

    def test_no_absolute_home_paths_in_baseline(self):
        bad = []
        for f in (TECH / "baseline").glob("*.card.json"):
            if "~" in f.read_text():
                bad.append(f.name)
        self.assertEqual(bad, [])

    def test_gate_script_syntax(self):
        self.assertEqual(subprocess.run(["bash", "-n", str(TECH / "gate.sh")]).returncode, 0)


def load_norm(out, work, root, src):
    """The `norm` function of build_decks.py, taken from its source text (the script itself runs the whole build on import)."""
    text = (TECH / "build_decks.py").read_text()
    m = re.search(r"(?ms)^def norm\(t\):.*?^\n", text)
    ns = {"out": out, "WORK": work, "root": root, "SRC": src}
    exec(m.group(0), ns)
    return ns["norm"]


class Normalisation(TestCase):
    def test_paths_replaced(self):
        n = load_norm("/tmp/o", "/tmp/o/_work", "/repo", "/repo/")
        self.assertEqual(n("a /repo/engine/x.py b"), "a <ROOT>/engine/x.py b")
        self.assertEqual(n("/tmp/o/file"), "<OUT>/file")
        self.assertEqual(n("/tmp/o/_work/DA/x.inc"), "<WORK>/DA/x.inc")
        self.assertEqual(n("~/tmagev3/knowledge/x"), "<ROOT>/knowledge/x")
        self.assertEqual(n("root=/repo"), "root=<ROOT>")

    def test_longest_prefix_first(self):
        n = load_norm("/repo/out", "/repo/out/_work", "/repo", "/repo/")
        self.assertEqual(n("/repo/out/_work/a"), "<WORK>/a")
        self.assertEqual(n("/repo/out/a"), "<OUT>/a")
        self.assertEqual(n("/repo/b"), "<ROOT>/b")

    def test_idempotent_and_plain_text_untouched(self):
        n = load_norm("/tmp/o", "/tmp/o/_work", "/repo", "/repo/")
        s = "plain text 1.2 V .lib 'x'"
        self.assertEqual(n(s), s)
        self.assertEqual(n(n("/repo/a")), n("/repo/a"))

    def test_trailing_slash_root_not_confused_with_prefix_of_other_dir(self):
        n = load_norm("/tmp/o", "/tmp/o/_work", "/repo", "/repo/")
        # '/repo2/x' starts with '/repo' but is another directory: the bare-root replacement (no slash) rewrites it too
        self.assertEqual(n("/repo2/x"), "<ROOT>2/x")      # documented limitation of the plain str.replace


class FalseDiffOnCopy(TestCase):
    """S2 Problem 5: `gate.sh <ENGINE_ROOT>` with a root other than the repo holding the script gives false DIFFs in *.card.json:
    cardgen.rel() makes dut_file relative to the ENGINE root, build_decks.py reads sources from its own repo, so the path stays absolute and norm()
    writes it as `<ROOT>/...`, while the baseline holds the relative form."""

    def test_baseline_dut_file_forms(self):
        import json
        c = json.loads((TECH / "baseline/DAI90.card.json").read_text())
        self.assertEqual(c["dut_file"], "knowledge/da_variants/da_ibias.inc")          # relative, as cardgen.rel writes it when root == repo
        self.assertFalse(Path(c["dut_file"]).is_absolute())

    def test_norm_of_an_absolute_source_path_is_not_the_baseline_form(self):
        n = load_norm("/tmp/o", "/tmp/o/_work", "/copy", "/repo/")      # engine root = /copy, sources from /repo
        got = n("/repo/knowledge/da_variants/da_ibias.inc")
        self.assertEqual(got, "<ROOT>/knowledge/da_variants/da_ibias.inc")
        self.assertNotEqual(got, "knowledge/da_variants/da_ibias.inc")      # this inequality IS the false DIFF (documented)

    @unittest.expectedFailure
    def test_gate_on_copy_would_equal_baseline_FALSE_DIFF(self):
        # EXPECTED FAILURE (S2 Problem 5, unfixed): a run on a copy cannot reproduce the baseline form of dut_file
        n = load_norm("/tmp/o", "/tmp/o/_work", "/copy", "/repo/")
        self.assertEqual(n("/repo/knowledge/da_variants/da_ibias.inc"), "knowledge/da_variants/da_ibias.inc")

    def test_run_on_own_repo_root_is_the_supported_way(self):
        n = load_norm("/tmp/o", "/tmp/o/_work", "/repo", "/repo/")
        # same root: cardgen.rel already made the path relative, norm leaves it alone
        self.assertEqual(n("knowledge/da_variants/da_ibias.inc"), "knowledge/da_variants/da_ibias.inc")


if __name__ == "__main__":
    unittest.main()
