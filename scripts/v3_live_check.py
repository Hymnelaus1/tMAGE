#!/usr/bin/env python3
"""One serial DA smoke run, intended as a job in the existing model queue.
Without --execute, print the plan and make no model or simulator requests.
"""
import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / 'engine'), str(ROOT / 'app')]
import da_lab
import da_lab_llm
import handoff
import pipeline
import server


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--execute', action='store_true')
    parser.add_argument('--url', required=True)
    parser.add_argument('--model', required=True)
    parser.add_argument('--mode', choices=['raw', 'agent'], default='raw')
    parser.add_argument('--analyses', default='ac_loop,cmrr,psrr,tran_slew,offset,power_area')
    args = parser.parse_args()
    selected = args.analyses.split(',')
    if not selected or len(selected) != len(set(selected)) or set(selected) - da_lab_llm.GOLDEN_ANALYSES.keys():
        parser.error('Choose unique DA analysis IDs')
    plan = {'project': str(ROOT), 'url': args.url, 'model': args.model, 'mode': args.mode,
            'analyses': selected, 'candidates': 1, 'num_ctx': 8192, 'execution': 'serial',
            'instruction': 'Schedule after current Jetson jobs through the existing queue.'}
    print(json.dumps(plan, indent=2), flush=True)
    if not args.execute:
        return 0
    if not pipeline.license_reachable():
        print('BLOCKED: HSPICE license endpoint is unreachable. No LLM request was sent.', file=sys.stderr)
        return 2
    run = ROOT / 'runs' / ('v3_live_' + time.strftime('%Y%m%d_%H%M%S') + '_' + args.mode)
    run.mkdir()
    params = da_lab.clean_params({})
    dut = run / 'circuit.sp'
    dut.write_text(da_lab.dut_text(params))
    bias = dict(vdd=params['vdd'], vbias=params['vbias'], vcm=params['vcm'], cl=params['cl_pf'] * 1e-12)
    card = da_lab_llm.build_card(None, bias, dut)
    catalog = server.load_catalog()
    options = dict(config='v4_cards_books', rag='cards_books', n=1, model=args.model, url=args.url)
    job = da_lab_llm.make_job(card, run.name, options, lambda _: catalog,
                            lambda _, body: {'parsed': server.parse_netlist(body['text'])})
    job['analyses'] = [a for a in job['analyses'] if a['id'] in selected]
    job['rag']['detdecks'] = 'off' if args.mode == 'raw' else 'agent'
    (run / 'job.json').write_text(json.dumps(job, indent=2))
    handoff.init_run(run, job, catalog)
    print('Run artifacts:', run, flush=True)
    return 0 if pipeline.Pipeline(run).go() else 1


if __name__ == '__main__':
    sys.exit(main())
