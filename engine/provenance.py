"""Local reproducibility metadata and per-analysis diagnostic summaries."""
import hashlib
import json
import time
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def digest(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def atomic_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode='w', dir=path.parent, prefix=path.name + '.', delete=False) as f:
        tmp = Path(f.name)
        f.write(json.dumps(value, ensure_ascii=False, indent=2))
    try:
        tmp.replace(path)
    finally:
        if tmp.exists():
            tmp.unlink()


def run_manifest(run):
    run = Path(run)
    context = json.loads((run / 'context.json').read_text())
    hashes = {}
    for folder, pattern in [('engine', '*.py'), ('config', '*prompts*.json'), ('config/prompt_versions', '*.json')]:
        for path in sorted((ROOT / folder).rglob(pattern)):
            hashes[str(path.relative_to(ROOT))] = digest(path)
    circuit = context.get('circuit', {})
    manifest = {'schema_version': 1, 'project': 'tmagev3', 'recorded_at': time.time(),
                'source_hashes': hashes, 'technology': context.get('technology'),
                'circuit_card': circuit.get('card'), 'rag': context.get('rag'), 'llm': context.get('llm'),
                'analyses': context.get('analyses'), 'verification': context.get('verification'),
                'input_hashes': {p.name: digest(p) for p in [run / n for n in ('job.json', 'context.json', 'circuit.sp', 'pin_map.json')] if p.is_file()},
                'model_digest': None, 'simulator_version': None,
                'metadata_notes': ['Model digest and simulator version require runtime evidence.',
                                   'Exact prompts, responses and retrieved snippets are stored in logs/llm.']}
    previous = run / 'manifest.json'
    if previous.exists():
        old = json.loads(previous.read_text())
        if old.get('source_hashes') == hashes and old.get('input_hashes') == manifest['input_hashes']:
            return old
        history = run / 'manifest_history'
        history.mkdir(exist_ok=True)
        previous.replace(history / (str(time.time_ns()) + '.json'))
    atomic_json(previous, manifest)
    return manifest


def source_counts(tests):
    counts = {'model_written': 0, 'agent_plan': 0, 'recovered': 0, 'unknown': 0}
    for test in tests.values():
        source = test.get('source')
        key = 'unknown'
        if source == 'model' and not test.get('fallback'):
            key = 'model_written'
        elif source == 'agent_plan':
            key = 'agent_plan'
        elif test.get('fallback') or str(source).startswith(('draft', 'agent_default', 'skeleton')):
            key = 'recovered'
        counts[key] += 1
    return counts


def analysis_summary(run, candidates):
    run = Path(run)
    rows = []
    for candidate in candidates:
        wd = run / 'work' / ('cand' + str(candidate['candidate']))
        for tid, test in candidate.get('tests', {}).items():
            artifacts = [str(p.relative_to(run)) for p in sorted(wd.glob(tid + '*'))
                         if p.is_file() and p.suffix in ('.sp', '.lis', '.ma0', '.mt0', '.ms0', '.json')]
            source = test.get('source', 'unknown')
            rows.append({'candidate': candidate['candidate'], 'test_id': tid, 'source': source,
                         'status': 'failed' if test.get('errors') else ('measured' if test.get('measures') else 'missing'),
                         'errors': test.get('errors', []), 'warnings': test.get('warnings', []),
                         'recovery_reasons': test.get('recovery_reasons', []),
                         'stimulus_source': test.get('stimulus_source'), 'measurement_source': test.get('measurement_source'),
                         'attempts': test.get('rounds', test.get('attempts')), 'ms': test.get('ms'),
                         'measures': test.get('measures', {}), 'artifacts': artifacts})
        for aid, analysis in candidate.get('analyses', {}).items():
            if not any(tid in candidate.get('tests', {}) for tid in analysis.get('test_ids', [])):
                rows.append({'candidate': candidate['candidate'], 'test_id': aid, 'source': 'none', 'status': 'failed',
                             'errors': analysis.get('issues', []) + analysis.get('rules', []),
                             'attempts': analysis.get('attempts'), 'failure_code': analysis.get('failure_code'),
                             'artifacts': [str(p.relative_to(run)) for p in (run / 'stages' / ('cand' + str(candidate['candidate'])) / aid).glob('*.json')]})
    out = {'schema_version': 1, 'analyses': rows,
           'candidates': [{'candidate': c['candidate'], 'sources': source_counts(c.get('tests', {})),
                           'rules_passed': c.get('rules_passed', False)} for c in candidates]}
    atomic_json(run / 'diagnostics.json', out)
    return out
