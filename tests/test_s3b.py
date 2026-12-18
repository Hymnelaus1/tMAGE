"""S3b placeholders (to be written after S3b lands): per-edge SR and limit, step window, rail fallback. All skipped on purpose; see tests/REPORT.md."""
import unittest


class S3bToDo(unittest.TestCase):
    def _todo(self):
        self.skipTest("S3b not landed in the tested tree (tag tech-S3a); write after S3b")

    def test_step_outside_output_range_is_clipped_to_icmr_and_output_window(self):
        self._todo()

    def test_asymmetric_edge_lpcas_like_reports_each_edge_with_its_own_limit(self):
        self._todo()

    def test_rail_fallback_trigger_and_reuse_of_cout(self):
        self._todo()

    def test_tso_negative_edge_limit_is_i1_minus_iss_over_cl(self):
        self._todo()


if __name__ == "__main__":
    unittest.main()
