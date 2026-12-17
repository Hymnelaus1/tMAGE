#!/usr/bin/env python3
"""Offline isolation, restart and provenance checks. No network or simulator."""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / 'app'), str(ROOT / 'engine')]
import server
import da_lab
import da_lab_llm
import log
import provenance
import sim
import agent


class RuntimeTests(unittest.TestCase):
    def test_project_isolation(self):
        self.assertEqual(server.PORT, 8865)
        self.assertEqual(da_lab.PORT, 8866)
        self.assertEqual(da_lab_llm.API, 'http://127.0.0.1:8865')
        self.assertEqual(da_lab.RUNS, ROOT / 'work' / 'da_lab_runs')

    def test_log_restart_preserves_calls(self):
        with tempfile.TemporaryDirectory() as temp:
            first = log.RunLogger(temp).llm_call('stimulus', {'response': 'first'})
            second = log.RunLogger(temp).llm_call('stimulus', {'response': 'second'})
            self.assertNotEqual(first, second)
            self.assertEqual(json.loads((Path(temp) / 'logs' / 'llm' / first).read_text())['response'], 'first')

    def test_failed_simulation_cannot_reuse_measure(self):
        with tempfile.TemporaryDirectory() as temp:
            wd = Path(temp)
            (wd / 'ac.sp').write_text('* deck\n.end\n')
            (wd / 'ac.ma0').write_text('gain\n36.5\n')
            (wd / 'ac.lis').write_text('old successful run')
            with patch.object(sim.subprocess, 'run', side_effect=FileNotFoundError):
                result = sim.run_hspice(wd, 'ac.sp')
            self.assertEqual(result['rc'], -2)
            self.assertEqual(sim.read_measures(wd, 'ac'), {})
            self.assertTrue(sim.lis_problems(wd, 'ac')['errors'])
            self.assertTrue(list((wd / 'sim_attempts').rglob('ac.ma0')))

    def test_source_categories(self):
        tests = {s: {'source': s} for s in ['model', 'agent_plan', 'draft_stimulus', 'agent_default_rail', 'unknown']}
        self.assertEqual(provenance.source_counts(tests), dict(model_written=1, copied_suggestion=0, agent_plan=1, recovered=2, unknown=1))

    def test_resume_preserves_stage_and_result(self):
        with tempfile.TemporaryDirectory() as temp:
            d = Path(temp)
            (d / 'work').mkdir()
            artifact = d / 'work' / 'result.json'
            artifact.write_text('{"saved":true}')
            with patch.object(server.subprocess, 'Popen') as popen, patch.object(server.threading, 'Thread'), patch.object(server, 'glog'):
                popen.return_value.pid = 999999
                result = server.start_run(d, resume=True)
            self.assertTrue(result['ok'])
            self.assertEqual(artifact.read_text(), '{"saved":true}')
            self.assertEqual(json.loads((d / 'logs' / 'status.json').read_text())['pid'], 999999)

    def test_active_run_rejects_second_start(self):
        with tempfile.TemporaryDirectory() as temp:
            d = Path(temp)
            provenance.atomic_json(d / 'logs' / 'status.json', {'state': 'running', 'pid': 42})
            with patch.object(server.os, 'kill'), patch.object(server.subprocess, 'Popen') as popen:
                result = server.start_run(d, resume=True)
            self.assertFalse(result['ok'])
            popen.assert_not_called()

    def test_cancel_rejects_foreign_process(self):
        with tempfile.TemporaryDirectory() as temp:
            d = Path(temp)
            provenance.atomic_json(d / 'logs' / 'status.json', {'state': 'running', 'pid': 42})
            with patch.object(Path, 'read_bytes', return_value=b'python\0other.py\0'), patch.object(server.os, 'killpg') as kill:
                result = server.cancel_run(d)
            self.assertFalse(result['ok'])
            kill.assert_not_called()

    def test_revision_feedback_is_compact(self):
        feedback = agent.revise_messages({}, [], 'old long reply', [{'test': 'tran_slew', 'verdict': ['window']}])[1:]
        self.assertEqual(len(feedback), 1)
        self.assertNotIn('old long reply', feedback[0]['content'])


if __name__ == '__main__':
    unittest.main(verbosity=2)
