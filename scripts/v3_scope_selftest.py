#!/usr/bin/env python3
"""Exercise actual candidate orchestration with mocked LLM and simulator."""
import copy
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / 'engine'), str(ROOT / 'scripts')]
import pipeline
import handoff
from analysis_scope import AnalysisScope
from v3_regression import Replay, DEFAULT_HISTORY, DEFAULT_OUTPUT, object_at

VALUES = {'ac_loop': dict(gain=36.5, bw=2e6, ugf=1e8, phase_margin=86), 'cmrr': dict(cmrr=74),
          'psrr': dict(psrr=36.5), 'tran_slew': dict(slewrate=1.5e8), 'offset': dict(vos=-.004), 'power_area': dict(power=.0002)}


class ScopeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.replay = Replay(DEFAULT_HISTORY, object_at(DEFAULT_OUTPUT), self.temp.name)
        self.pl = self.replay.pipeline()
        self.pl.ctx['rag']['detdecks'] = 'off'
        self.calls, self.sims = [], []

    def chat(self, url, model, messages, **kwargs):
        payload = next(json.loads(m['content']) for m in messages if m['role'] == 'user' and m['content'].startswith('{'))
        tests = payload['tests']
        self.assertEqual(len(tests), 1)
        tid = tests[0]['id']
        stage = 'measure' if 'testbenches' in payload else 'stimulus'
        self.calls.append((stage, tid))
        sc = AnalysisScope(tid, (tid,), tuple(self.pl.analyses[tid]['metrics']))
        drafts = self.pl.drafts(sc)
        key = 'measurements' if stage == 'measure' else 'testbenches'
        entries = copy.deepcopy(drafts['draft_' + key])
        if stage == 'measure':
            for entry in entries:
                entry['expect'] = {'min': -1e12, 'max': 1e12, 'unit': ''}
        return dict(text=json.dumps({key: entries}), ms=1, prompt_tokens=500, output_tokens=300, done_reason='stop')

    def simulate(self, wd, name, **kwargs):
        tid = Path(name).stem
        self.sims.append(tid)
        (Path(wd) / (tid + '.lis')).write_text('mock successful simulation')
        return dict(rc=0, stdout='', ms=1, base=tid)

    def measurements(self, wd, name, with_failed=False):
        vals = dict(VALUES[name.replace('_taslak', '')])
        return (vals, []) if with_failed else vals

    def run_candidate(self, pl=None):
        with patch.object(pipeline.llm, 'chat', self.chat), patch.object(pipeline, 'license_reachable', return_value=True), \
             patch.object(pipeline.sim, 'run_hspice', self.simulate), patch.object(pipeline.sim, 'read_measures', self.measurements), \
             patch.object(pipeline.sim, 'lis_problems', return_value=dict(errors=[], warnings=[], license='mock')):
            return (pl or self.pl).candidate(0)

    def test_six_independent_analyses_and_resume(self):
        result = self.run_candidate()
        self.assertTrue(result['rules_passed'], result['issues'])
        self.assertEqual(len(result['tests']), 6)
        self.assertEqual(len(self.calls), 12)
        self.assertEqual(len(self.sims), 6)
        self.calls.clear(); self.sims.clear()
        resumed = pipeline.Pipeline(self.pl.run)
        resumed.ctx['rag']['detdecks'] = 'off'
        self.run_candidate(resumed)
        self.assertEqual(self.calls, [])
        self.assertEqual(self.sims, [])

    def test_changed_artifact_reruns_only_one_simulation(self):
        self.run_candidate()
        path = self.pl.run / 'work/cand0/ac_loop.sp'
        path.write_text(path.read_text() + '\n* changed\n')
        self.calls.clear(); self.sims.clear()
        self.run_candidate()
        self.assertEqual(self.calls, [])
        self.assertEqual(self.sims, ['ac_loop'])

    def test_failed_stage_can_resume_without_recursive_loop(self):
        sc = AnalysisScope('offset', ('offset',), ('vos',))
        with patch.object(pipeline.llm, 'chat', side_effect=OSError('offline')), patch.object(pipeline.time, 'sleep'):
            failed = self.pl.raw_analysis(0, sc, .2)
        self.assertTrue(failed['issues'])
        result = self.run_candidate()
        self.assertTrue(result['rules_passed'], result['issues'])

    def test_unreachable_license_publishes_failed_status(self):
        with patch.object(pipeline, 'license_reachable', return_value=False), patch.object(pipeline.llm, 'chat') as chat:
            self.assertFalse(self.pl.go())
        chat.assert_not_called()
        status = json.loads((self.pl.run / 'logs/status.json').read_text())
        self.assertEqual(status['state'], 'failed')
        self.assertIn('license', status['error'].lower())

    def test_agent_resume_preserves_completed_methods(self):
        import agent
        self.pl.ctx['rag']['detdecks'] = 'agent'
        wd = self.pl.run / 'work/cand0'
        wd.mkdir(parents=True)
        def fake_agent(instance, ci, directory, ids, model):
            out = {}
            for tid in ids:
                (directory / (tid + '_agent.sp')).write_text('* mock deck\n.end\n')
                result = dict(source='agent_plan', plan={}, rounds=1, history=[],
                              final=dict(vals=VALUES[tid], problems=[], obs={}))
                instance.pl._agent_result_callback(tid, result)
                out[tid] = result
            return out
        with patch.object(agent.Agent, 'run', autospec=True, side_effect=fake_agent) as run:
            self.pl.run_agent_tests(0, wd, {}, [], {})
            self.assertEqual(run.call_count, 1)
            resumed = pipeline.Pipeline(self.pl.run)
            resumed.ctx['rag']['detdecks'] = 'agent'
            resumed.run_agent_tests(0, wd, {}, [], {})
            self.assertEqual(run.call_count, 1)

    def test_mixed_agent_and_raw_ownership(self):
        self.pl.ctx['rag']['detdecks'] = 'agent'
        self.pl.analyses['cl_gain'] = dict(id='cl_gain', metrics=['cl_gain'])
        fake_raw = dict(test_ids=['cl_gain'], attempts=1, issues=[], rules=[], failure_code=None, history=[], artifacts={},
                        metrics={'cl_gain': 0}, tests={'cl_gain': {'source': 'model'}},
                        stimulus={'testbenches': []}, measure={'measurements': []}, filled={})
        scenario = {'tests': [dict(id=t, analysis_id=t) for t in self.pl.analyses]}
        with patch.object(handoff, 'load_stage', return_value=scenario), patch.object(self.pl, 'raw_analysis', return_value=fake_raw) as raw, \
             patch.object(self.pl, 'run_tests', return_value=({'gain':36}, [], {'ac_loop': {'source':'agent_plan'}})) as agent:
            result = self.pl.candidate(0)
        self.assertEqual(raw.call_count, 1)
        self.assertEqual(raw.call_args.args[1].analysis_id, 'cl_gain')
        self.assertEqual(agent.call_count, 1)
        self.assertIn('cl_gain', result['tests'])


if __name__ == '__main__':
    unittest.main(verbosity=2)
