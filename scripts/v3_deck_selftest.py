#!/usr/bin/env python3
"""Deck formatting and combined export invariants, without HSPICE or LLM."""
import json
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'engine'))
import combined
import methods
from deckformat import render_deck, diagnose_deck


def cards():
    for name in ('DA90','TSO90','FCO90','DAX90','DAP90','DAI90'):
        f = ROOT / 'knowledge/golden90/circuits' / (name + '.json')
        if not f.exists():
            f = ROOT / 'knowledge/da_variants' / (name + '.json')
        yield json.loads(f.read_text())


def executable(text):
    return [line for line in text.splitlines() if line.strip() and not line.lstrip().startswith('*')]


class DeckTests(unittest.TestCase):
    def test_formatter_keeps_semantic_order_and_continuations(self):
        dut = '.subckt amp p n o vdd vss\nR1 o vss 1k\n.ends amp'
        tb = 'VDD vdd 0 1.2\nVIN p 0 pulse(0 1\n+ 1n 1p 1p 2n 4n)\n* continuation comment\nX0 p o o vdd 0 amp\n.op\n.tran 1p 10n'
        meas = ".meas tran vmax max v(o)\n+ from=1n to=2n"
        deck = render_deck('tran_slew','TT','',dut,tb,meas)
        self.assertEqual(executable(deck.text), executable('\n'.join([dut,tb,meas,'.end'])))
        self.assertTrue(all(deck.text.splitlines()[line-1] for line in deck.source_map))

    def test_methods_render_and_combined_cards(self):
        for card in cards():
            with self.subTest(card=card['id']):
                dut = (ROOT / card['dut_file']).read_text()
                for tid in ('ac_loop','cmrr','psrr','tran_slew','offset','power_area'):
                    (body, measure), _ = methods.build(tid,card,card['subckt'],{})
                    deck = render_deck(tid,'TT','',dut,body,measure,pin_roles=card['roles'])
                    errors = [x for x in diagnose_deck(deck) if x['severity']=='error']
                    self.assertEqual(errors, [])
                text = combined.render(card,card['subckt'],'',dut)
                self.assertEqual(len(re.findall(r'(?im)^\.end\s*$',text)),1)
                names = re.findall(r'(?im)^\.meas\s+\w+\s+(\w+)',text)
                self.assertEqual(len(names),len(set(names)))
                self.assertTrue(set(['gain','bw','ugf','phase_margin','cmrr','psrr','slewrate','vos','power']) <= set(names))

    def test_combined_rejects_incompatible_load(self):
        card = next(cards())
        with self.assertRaisesRegex(ValueError,'shared cl'):
            combined.build(card,card['subckt'],per_analysis={'tran_slew':{'cl':2e-12}})

    def test_undefined_dependency_has_exact_line(self):
        deck = render_deck('cmrr','TT','','', '.ac dec 10 1 1g', ".meas ac cmrr param='ad_db-acm_db'")
        errors = [x for x in diagnose_deck(deck,deck_path='cmrr.sp') if x['code']=='SPICE_UNDEFINED_MEASURE_DEPENDENCY']
        self.assertTrue(errors)
        for error in errors:
            self.assertEqual(error['deck'],'cmrr.sp')
            self.assertIn('.meas ac cmrr',deck.text.splitlines()[error['line']-1])
            self.assertEqual(error['source']['fragment'],'measurements')


if __name__ == '__main__':
    unittest.main(verbosity=2)
