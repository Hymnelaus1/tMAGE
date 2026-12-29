"""Local reproducibility metadata and per-analysis diagnostic summaries."""
import hashlib
import json
import time
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
# R4 (docs/57): systematic CMRR / PSRR / Vos are measured and shown but not graded
TEMP_C = 25   # R4: explicit; 25 = HSPICE default, golden decks and card "temp: 25" (planner correction 2026-12-17: 27 shifted DA numbers)
SYSTEMATIC_METRICS = ("cmrr", "psrr", "vos")
SYSTEMATIC_LABEL = f"systematic (no mismatch), TT, {TEMP_C} °C"


def set_temp(temp_c):
    """S1: the nominal temperature comes from the technology record (temp_nom); the SAED90 value 25 stays the module default."""
    global TEMP_C, SYSTEMATIC_LABEL
    TEMP_C = int(temp_c) if float(temp_c) == int(temp_c) else float(temp_c)
    SYSTEMATIC_LABEL = f"systematic (no mismatch), TT, {TEMP_C} °C"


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


COPY_TOL = 0.01   # R3: a given parameter counts as copied when it is within 1 % of the suggestion shown to the model


def _same(a, b):
    if isinstance(a, bool) or isinstance(b, bool):
        return isinstance(a, bool) and isinstance(b, bool) and a == b
    try:
        a, b = float(a), float(b)
    except (TypeError, ValueError):
        return a == b
    return abs(a - b) <= COPY_TOL * max(abs(a), abs(b)) + 1e-12


def is_copy(params, suggested, history=None):
    """True when every parameter the plan gave equals the suggestion (numbers within 1 %, booleans equal).
    Exception: a servo flip that the script itself demanded in an earlier round ('use servo=...') is script feedback, not a model decision."""
    forced = any('use servo=' in str(p) for h in (history or []) for p in h.get('problems', []))
    for k, v in (params or {}).items():
        if k not in suggested:
            return False
        if k == 'servo' and forced:
            continue
        if not _same(v, suggested[k]):
            return False
    return True


def plan_class(test, suggested):
    """'copied_suggestion' | 'agent_plan' (the model deviated) for a test whose source is agent_plan; None otherwise."""
    if test.get('source') != 'agent_plan':
        return None
    params = (test.get('plan') or {}).get('params')
    if params is None or not suggested:
        return 'agent_plan'   # no evidence of a copy: keep the old class
    return 'copied_suggestion' if is_copy(params, suggested, test.get('history')) else 'agent_plan'


def _find(obj, key):
    if isinstance(obj, dict):
        if key in obj and isinstance(obj[key], dict):
            return obj[key]
        for v in obj.values():
            r = _find(v, key)
            if r:
                return r
    return None


def logged_suggestion(run, candidate):
    """The suggestion block the model was shown (first agent_plan call of the candidate); falls back to methods.suggestions(card)."""
    run = Path(run)
    for f in sorted((run / 'logs' / 'llm').glob('*agent_plan_c%s_r1_a*.json' % candidate)):
        try:
            for m in json.loads(f.read_text()).get('messages', []):
                if m.get('role') == 'user':
                    r = _find(json.loads(m['content']), 'suggested')
                    if r:
                        return r
        except (ValueError, KeyError, OSError):
            continue
    try:
        import sys
        sys.path.insert(0, str(ROOT / 'engine'))
        import methods
        return methods.suggestions(json.loads((run / 'card.json').read_text()))
    except Exception:
        return None


def source_counts(tests, suggested=None):
    counts = {'model_written': 0, 'copied_suggestion': 0, 'agent_plan': 0, 'recovered': 0, 'unknown': 0}
    for test in tests.values():
        source = test.get('source')
        key = 'unknown'
        if source == 'model' and not test.get('fallback'):
            key = 'model_written'
        elif source == 'agent_plan':
            key = plan_class(test, suggested)
        elif test.get('fallback') or str(source).startswith(('draft', 'agent_default', 'skeleton')):
            key = 'recovered'
        counts[key] += 1
    return counts


def analysis_summary(run, candidates):
    run = Path(run)
    rows, suggestions = [], {}
    for candidate in candidates:
        wd = run / 'work' / ('cand' + str(candidate['candidate']))
        suggestions[candidate['candidate']] = (logged_suggestion(run, candidate['candidate'])
                                               if any(t.get('source') == 'agent_plan' for t in candidate.get('tests', {}).values()) else None)
        for tid, test in candidate.get('tests', {}).items():
            artifacts = [str(p.relative_to(run)) for p in sorted(wd.glob(tid + '*'))
                         if p.is_file() and p.suffix in ('.sp', '.lis', '.ma0', '.mt0', '.ms0', '.json')]
            source = test.get('source', 'unknown')
            sugg = suggestions[candidate['candidate']]
            rows.append({'candidate': candidate['candidate'], 'test_id': tid, 'source': source, 'provenance': plan_class(test, sugg) or source,
                         'status': 'not_run' if test.get('not_applied') else 'unmeasurable' if test.get('unmeasurable') else ('failed' if test.get('errors') else ('measured' if test.get('measures') else 'missing')),   # M-23: unmeasurable = status letter N
                         'errors': test.get('errors', []), 'warnings': test.get('warnings', []), 'unmeasurable': test.get('unmeasurable'), 'reason': test.get('not_applied') or (test.get('unmeasurable') or {}).get('reason'),
                         'recovery_reasons': test.get('recovery_reasons', []),
                         'stimulus_source': test.get('stimulus_source'), 'measurement_source': test.get('measurement_source'),
                         'attempts': test.get('rounds', test.get('attempts')), 'ms': test.get('ms'),
                         'measures': test.get('measures', {}), 'artifacts': artifacts,
                         'informational_metrics': {k: SYSTEMATIC_LABEL + '; not graded' for k in SYSTEMATIC_METRICS if k in test.get('measures', {})} or None})
        for aid, analysis in candidate.get('analyses', {}).items():
            if not any(tid in candidate.get('tests', {}) for tid in analysis.get('test_ids', [])):
                rows.append({'candidate': candidate['candidate'], 'test_id': aid, 'source': 'none', 'status': 'failed',
                             'errors': analysis.get('issues', []) + analysis.get('rules', []),
                             'attempts': analysis.get('attempts'), 'failure_code': analysis.get('failure_code'),
                             'artifacts': [str(p.relative_to(run)) for p in (run / 'stages' / ('cand' + str(candidate['candidate'])) / aid).glob('*.json')]})
    out = {'schema_version': 1, 'analyses': rows,
           'candidates': [{'candidate': c['candidate'], 'sources': source_counts(c.get('tests', {}), suggestions.get(c['candidate'])),
                           'rules_passed': c.get('rules_passed', False)} for c in candidates]}
    atomic_json(run / 'diagnostics.json', out)
    return out


# ---------------------------------------------------------------- decision field (docs/62 (a)); the old values above are unchanged
DECISION_PROVENANCE = ("llm_pick", "llm_agree", "llm_ask_user", "llm_rejected", "script_default", "user_given",
                       "vote_majority", "vote_unanimous", "vote_tie_script_default")
DECISION_PROVENANCE_TEXT = {
    "llm_pick": "the LLM chose an id different from the script default and the script check passed",
    "llm_agree": "the LLM chose the script default",
    "llm_ask_user": "the LLM answered 'ask the user'",
    "llm_rejected": "the LLM answer broke a validation rule or the script check failed; the script default is used",
    "script_default": "no LLM call (disabled, one option, budget exceeded or LLM unreachable); the script default is used",
    "user_given": "the user gave this value; it is final and the LLM was not asked",
    "vote_majority": "several LLMs of different families voted; the weighted majority of the valid votes won (every vote was checked by the script)",
    "vote_unanimous": "several LLMs of different families voted and all valid votes agreed (every vote was checked by the script)",
    "vote_tie_script_default": "several LLMs voted, no clear weighted majority; the script default is used"}


def is_llm_choice(rec):
    """True when the LLM side (one model or a vote) decided on an id different from the script default: used by callers that apply a non-default pick."""
    return rec.get("provenance") in ("llm_pick", "vote_majority", "vote_unanimous") and rec.get("final_id") != rec.get("default_id")


def decision_counts(decisions):
    """{provenance: n} over a list of decision records (decisions.json 'decisions')."""
    out = {k: 0 for k in DECISION_PROVENANCE}
    for d in decisions or []:
        k = d.get("provenance")
        out[k] = out.get(k, 0) + 1
    return out
