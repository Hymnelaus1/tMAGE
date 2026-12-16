#!/usr/bin/env python3
"""docs.py : cards/*.md, NOTES.md and circuits/<ID>.json from golden.json / book_check.json / the decks."""
import json, os, re, sys
TOOLS = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(TOOLS)
CFG = json.load(open(f'{TOOLS}/cfg.json'))
INFO = {
'11_DA_PMOS': dict(cid='DA_PMOS90', sub='da_pmos', title='PMOS-input 5T differential amplifier (NMOS current-mirror load)',
    topo='PMOS pair m0/m6, PMOS tail m2 from VDD, NMOS mirror m5 (diode) / m4 to VSS; the output is the drain of m6/m4. vinp is the non-inverting input (m0, diode side), vinn the inverting input (m6, output side).',
    book='Sedra 9.5 (Fig 9.19, device types swapped), Razavi 10.6',
    pitfalls=['The tail is a PMOS from VDD: the supply current is the tail current, and the input common mode must be LOW (about 0.2-0.6 V). The usual NMOS-input VCM of VDD/2 or 0.9 V puts the pair and the tail in triode.',
              'The mirror load is NMOS (to VSS): vout moves with VSS-referenced gate voltage, so supply gain is not the NMOS-input value of 0 dB by default; use the twin-DUT PSRR deck.',
              'bias pin vbias is a PMOS gate voltage measured from ground (about VDD - |Vsg|), not a small positive voltage like the NMOS decks.'],
    servo=False),
'12_DA_RES': dict(cid='DA_RES90', sub='da_res', title='NMOS differential pair with resistor loads, single-ended output',
    topo='NMOS pair m0/m6, NMOS tail m2, ideal resistors r0 (dummy side) and r1 (output side) to VDD; the output is the drain of m6 (vinn side). vout/(vinp-vinn) is positive, so vout -> vinn is negative feedback.',
    book='Razavi 10.3 (resistive-load pair), Sedra 9.1.3-9.1.4, 9.3 (Eq 9.74, 9.89-9.90)',
    pitfalls=['Taking the output from the m0 drain (vinp side) gives an inverting response from vinp and positive feedback in the follower: the instance order is fixed by the pin list.',
              'The single-ended gain is HALF of the differential-output gm*RD (Sedra Eq 9.34 vs 9.35): use +-0.5 V AC and one drain.',
              'CMRR with one drain is only gm*Rss (Sedra Eq 9.90); resistor loads give no mirror cancellation, so do not expect the 5T value.',
              'Supply gain is 0 dB: the loads hang on VDD, so PSRR+ equals Ad.'],
    servo=False),
'13_DA_DIODE': dict(cid='DA_DIODE90', sub='da_diode', title='NMOS differential pair with diode-connected PMOS loads, single-ended output',
    topo='NMOS pair m0/m6, NMOS tail m2, diode-connected PMOS loads m5 (dummy side) and m4 (output side); the output is the shared drain/gate/drain node of m6/m4.',
    book='Razavi 10.4 (Eq 10.164, diode-connected loads), 7.2.3, Sedra 9.1.5',
    pitfalls=['The gain is only a few dB above 1 by construction (gm_pair/(2 gm_load)); a follower built on it has a loop gain of a few and a large systematic offset: judge the follower tests with that in mind.',
              'The follower Vin range is narrow (output = VDD - |Vsg| at balance): steps larger than the follower saturation range push the diode load or the pair into triode.',
              'Open-loop and follower operating points differ (Vout differs), but the gain stays within a fraction of a dB because the load is passive.',
              'Gain, bandwidth and UGF are all of the same order: UGF is close to the 3 dB frequency and the open-loop PM is above 90 deg.'],
    servo=False),
'14_DA_CASC': dict(cid='DA_CASC90', sub='da_casc', title='Telescopic cascode differential amplifier, single-ended output (cascoded PMOS mirror load)',
    topo='NMOS pair m0/m6, NMOS cascodes m1/m7 (gates vbn), PMOS cascodes m3/m8 (gates vbp) on the PMOS mirror m4/m5; the mirror gates are the drain of m3 (wide-swing cascode mirror). Three bias pins: vbias (tail), vbn, vbp.',
    book='Sedra 9.1.6 (Fig 9.13), 8.5; Razavi 10.4 (Fig 10.41)',
    pitfalls=['Three bias voltages must be supplied (vbias, vbn, vbp): a testbench that ties vbn/vbp to the supply or leaves them floating puts the cascodes in triode.',
              'The output resistance is of the order of megaohms: use the DC servo with L = C = 1 G, never 1 kH/1 uF, and start AC at 10 Hz or lower; the balanced no-servo point is fragile because the full gain multiplies any offset (a microvolt of input offset moves the output by millivolts).',
              'The stack tail + pair + cascode + cascode + mirror leaves little headroom: ICMR and output swing are narrow, so the follower step must stay inside the follower-saturation range.',
              'The slew step is limited by the narrow output range, not by the tail current: SR from a small step is not Itail/CL.',
              'Open-loop gain differs by several dB between the servo point (vout = vcm) and the balanced point (vout set by the mirror): state which one is quoted (finding G2).'],
    servo=True),
'15_DA_DEGEN': dict(cid='DA_DEGEN90', sub='da_degen', title='5T differential amplifier with resistor source degeneration',
    topo='NMOS pair m0/m6 with a resistor in each source (r0/r1 to the tail node), NMOS tail m2, PMOS mirror m5 (diode) / m4; the output is the drain of m6/m4. vinp is the diode side.',
    book='Sedra 7.3.4, 8.4.2, 9.1.4, 9.5; Razavi 7.2.4, 10.6',
    pitfalls=['The gain is Gm*Rout with Gm = gm/(1+gm*Rs), not gm*Rout: the book Ad formula without the degeneration factor is about 8 dB too high.',
              'ICMR low side shifts up by ID*Rs (the resistor drops about 0.1 V): VCM at the 5T value puts the tail near triode.',
              'Open-loop gain at the balanced point and at the follower (servo) point differ by several dB because the mirror load is near triode at the follower output: state which one is quoted (finding G2).',
              'The degeneration resistors are inside the DUT: do not add source resistors in the testbench.']),
}
INFO['15_DA_DEGEN']['servo'] = False

def G(cid): return json.load(open(f'{ROOT}/{cid}/golden.json'))
def BC(cid): return json.load(open(f'{ROOT}/{cid}/book_check.json'))
def fv(x, unit):
    if unit == 'dB': return '%.2f dB' % x
    if unit == 'Hz': return ('%.3g MHz' % (x / 1e6)) if x >= 1e6 else ('%.3g kHz' % (x / 1e3))
    if unit == 'deg': return '%.1f deg' % x
    if unit == 'V': return '%.4g V' % x if abs(x) >= 0.01 else '%.3g mV' % (x * 1e3)
    if unit == 'A': return '%.3g uA' % (x * 1e6)
    if unit == 'W': return '%.3g uW' % (x * 1e6)
    if unit == 'V/us': return '%.1f V/us' % x
    if unit == 's': return '%.2f ns' % (x * 1e9)
    if unit == 'V/V': return '%.4g V/V' % x
    return '%.4g %s' % (x, unit)
def V(g, k): return fv(g[k]['value'], g[k]['unit'])

def deck_lines(cid, tb, pats=('.ac', '.tran', '.dc', '.lstb', '.probe', '.meas', '.op')):
    out = []
    for ln in open(f'{ROOT}/{cid}/{tb}.sp'):
        t = ln.strip()
        if any(t.startswith(p) for p in pats) and not t.startswith('.option'): out.append(t)
    return '\n'.join(out)

def inst(cid):
    c = CFG[cid]; return 'xi0 ' + ' '.join(c['pins']) + ' ' + c['sub']

def card(cid, test):
    c = CFG[cid]; I = INFO[cid]; g = G(cid); sv = c['servo']; pins = ' '.join(c['pins'])
    ptxt = 'DC servo point (L = C = 1 G, vout = vcm)' if sv else 'balanced point (vid = 0 DC, no servo)'
    inst_rule = f"Instance line must follow the pin order: `{inst(cid)}` (vinp = non-inverting, vinn = inverting)."
    biasrule = 'Bias sources: ' + ', '.join(f"`{k} {k} 0 {v}`" for k, v in c['bias'].items()) + f"; `vcm cm 0 {c['vcm']}` (ICMR midpoint)."
    T = {}
    T['op'] = dict(purpose='DC operating point at the golden bias: Vout, tail current, power; every MOSFET must be in saturation (|Vds| >= |Vdsat|).',
        rules=[inst_rule, biasrule, 'Both inputs at VCM (vid = 0); CL = 1 pF on vout. Use `.op` plus a single-point `.dc vcm` for the `.meas dc` values.', 'Check the `.op` region of every device: the line `* EXPECT_SAT:` in the deck lists them.'],
        exp=[f"Vout {V(g,'vout_v')}, Itail {V(g,'itail_a')}, P {V(g,'p_w')}; VCM = {c['vcm']} V (ICMR {g['icmr_low_v']['value']}-{g['icmr_high_v']['value']} V)"],
        tb='tb_op.sp', pit=['Taking VCM = VDD/2 by habit instead of the ICMR midpoint.', 'Reading the region label only: also compare |Vds| with |Vdsat| (a device can say Saturation with no margin).', 'Supply current is `abs(i(vdd))`: i(vdd) is negative by the SPICE sign convention.'])
    T['ac_loop'] = dict(purpose='Differential gain Ad, 3 dB bandwidth, unity-gain frequency and open-loop phase margin.',
        rules=[inst_rule, 'vinp AC +0.5 and vinn AC -0.5 (1 V differential) so vdb(vout) = Ad directly.'] + (['The output is high-impedance: close the DC loop with the servo `lfb vout vinn 1g` and inject the AC drive through `cfb vacn vinn 1g` (vacn = cm with AC -0.5). A 1 kH / 1 uF servo loads the output and reads far too low a gain.'] if sv else ['No servo is needed: the operating point is the balanced point set by the load (vid = 0 DC). `tb_ac_loop_alt.sp` gives the same measurement at the servo point for comparison.']) + ['Measure Ad at 10 Hz.'],
        exp=[f"Ad {V(g,'ad_db')} ({V(g,'ad_v_v')}) at the {ptxt}; the same Ad at the other operating point: {V(g,'ad_db_other_point')} (finding G2)", f"BW_3dB {V(g,'bw3db_hz')}, UGF {V(g,'ugf_hz')}, open-loop PM {V(g,'pm_deg_open_loop')} (primary PM is tb_stb: {V(g,'pm_deg')})"],
        tb='tb_ac_loop.sp (+ tb_ac_loop_alt.sp)', pit=['HSPICE prints 1e6 as `x`; parsers must decode it.', 'PM = 180 + vp(vout) at the 0 dB crossing; vp is referred to the differential input and starts at 0 deg.', 'The 0 dB crossing needs `cross=1` and `when vdb(vout)=0`.', 'AC 1 on a single input gives the same Ad; AC 1 on both inputs in phase gives Acm instead.'])
    T['cmrr'] = dict(purpose='Common-mode gain and CMRR (CMRR = Ad - Acm in dB).',
        rules=[inst_rule, 'Twin DUT in ONE deck: xi0 = common-mode drive (AC 1 on both inputs, in phase), xi1 = differential drive (+-0.5 V) with an identical DUT and load.', 'The two DUTs share the bias sources, so their operating points are identical.'] + (['Both DUTs are closed at DC by their own 1 G servo; the AC drive is injected through the 1 G capacitor (cm for xi0, vacn2 for xi1).'] if sv else []),
        exp=[f"Acm(10 Hz) {V(g,'acm_10hz_db')}, CMRR(10 Hz) {V(g,'cmrr_10hz_db')} (1 kHz {V(g,'cmrr_1khz_db')}, 1 MHz {V(g,'cmrr_1mhz_db')})"],
        tb='tb_cmrr.sp', pit=['Measuring Ad and Acm in two runs with different operating points.', 'Using AC 1 V on one input only for Acm (that is Ad/2 + Acm-like mixed).', 'Quoting CMRR as a ratio when a dB number is expected (and the opposite).'])
    T['psrr'] = dict(purpose='Gain from the positive supply and PSRR+ (PSRR = Ad - Avdd in dB).',
        rules=[inst_rule, 'Twin DUT in ONE deck: xi0 sits on a supply node `vddn` with AC 1 (inputs DC at VCM), xi1 on the quiet supply `vdd` is differentially driven for Ad.', 'Only the positive supply is ripple-tested.'] + (['Both DUTs are closed at DC by the 1 G servo.'] if sv else []),
        exp=[f"Avdd(10 Hz) {V(g,'avdd_10hz_db')}, PSRR+(10 Hz) {V(g,'psrr_10hz_db')} (1 MHz {V(g,'psrr_1mhz_db')})"],
        tb='tb_psrr.sp', pit=['Putting the AC source in series with VDD of both DUTs (the Ad reference then also carries ripple).', 'Quoting PSRR as the negative of Avdd instead of Ad - Avdd.'])
    lo, hi = c['step']
    T['tran_slew'] = dict(purpose='Slew rate (max dV/dt, primary), 20-80 % rate and 1 % settling of the unity-gain follower.',
        rules=[inst_rule, f"Follower: vout tied to vinn; input pulse {lo} -> {hi} -> {lo} V, inside the follower saturation range ({g['follower_sat_low_v']['value']}-{g['follower_sat_high_v']['value']} V); CL = 1 pF.", 'Derivative sensor: 1 fF capacitor + 0 V source, i(vder)/1e-15 = dVout/dt (0.1 % of CL).', 'SR = max |dVout/dt| (Sedra 2.8.3) is primary; the 20-80 % rate (tMAGE F6) uses levels from the measured plateaus because the low-gain follower does not reach Vin.'],
        exp=[f"SR+ {V(g,'sr_pos_vus')}, SR- {V(g,'sr_neg_vus')} (max dV/dt); 20-80 %: {V(g,'sr_pos_2080_vus')} / {V(g,'sr_neg_2080_vus')}", f"1 % settling {V(g,'ts_rise_s')} (rise), {V(g,'ts_fall_s')} (fall)"],
        tb='tb_tran_slew.sp', pit=['A step larger than the follower saturation range pushes the pair, the load or the tail into triode and the slope is meaningless.', 'Fixed 20-80 % levels computed from Vin never get crossed when the follower error is large: use measured plateaus.', 'The output step is smaller than the input step by the follower error (Vos).'])
    T['offset'] = dict(purpose='Systematic input-referred offset of the unity-gain follower: Vos = Vout - Vin (no mismatch in the nominal model).',
        rules=[inst_rule, 'Follower DC sweep of Vin, `.meas dc ... find par(\'v(vout)-v(vinp)\')` at the golden VCM and at two other points inside the follower range.', 'The simulator model has no mismatch; the offset is purely systematic.'],
        exp=[f"Vos {V(g,'vos_follower_v')} at VCM {c['vcm']} V; {V(g,'vos_follower_vcm_lo_v')} at {c['off'][0]} V, {V(g,'vos_follower_vcm_hi_v')} at {c['off'][1]} V"],
        tb='tb_offset.sp', pit=['Measuring offset from the open-loop output at vid = 0 (that gives the balanced Vout, not an input-referred offset).', 'The value depends on the loop gain of the follower: low-gain classes show tens of mV.'])
    T['power_area'] = dict(purpose='Static power at the golden bias (area is derived from dut.inc).',
        rules=[inst_rule, biasrule, 'P = VDD * |I(VDD)|; the bias pins are voltage sources with no load.'],
        exp=[f"P {V(g,'p_w')} (Itail {V(g,'itail_a')}); gate area {g['gate_area_um2']['value']:.2f} um^2 (netlist-derived, resistors not counted)"],
        tb='tb_power_area.sp', pit=['Using `i(vdd)` without `abs` (negative power).', 'Counting the 1 pF CL or the sources in area.'])
    T['stb'] = dict(purpose='Phase margin of the unity-gain follower with `.lstb` (primary PM).',
        rules=[inst_rule, 'Break the loop at vout -> vinn with a 0 V probe source (`vprobe vfb vout dc 0 ac 1`) and `.lstb mode=single vsource=vprobe`.', 'Both `.meas lstb pm_deg_lis phase_margin` and `.meas ac pm_deg find par(\'lstb(ph)\') when par(\'lstb(db)\')=0 cross=1` work in this HSPICE.'],
        exp=[f"PM {V(g,'pm_deg')}, follower loop gain {V(g,'loopgain_follower_db')} at 10 Hz, UGF {V(g,'ugf_follower_hz')}"],
        tb='tb_stb.sp', pit=['lstb(ph) is already the phase margin at the unity crossing: do not add 180.', 'The follower loop gain differs from the open-loop Ad because the output sits at VCM, not at the balanced level.'] + (['The loop gain is only a few dB: the 0 dB crossing is soft and the PM is above 90 deg (not a stability problem).'] if cid == '13_DA_DIODE' else []))
    T['icmr'] = dict(purpose='Input common-mode range: the VCM interval over which every device stays saturated; its midpoint is the golden VCM.',
        rules=[inst_rule, 'Per-VCM `.op` (one deck, `.alter`) with vid = 0: ICMR = VCM range where every MOSFET is Saturation and |Vds| >= |Vdsat| (10 mV grid, 0-1.2 V).', '`tb_icmr.sp` plots Ad versus VCM (gain-based, for information); the region criterion decides.', 'A second sweep with the unity follower gives the follower saturation range used to pick the slew step.'],
        exp=[f"ICMR {g['icmr_low_v']['value']}-{g['icmr_high_v']['value']} V, midpoint -> VCM {c['vcm']} V; follower saturation range {g['follower_sat_low_v']['value']}-{g['follower_sat_high_v']['value']} V"],
        tb='tb_icmr.sp / tools/sweep_icmr.py', pit=['Taking the VCM of maximum gain: gain alone is not the ICMR criterion.', 'Taking VCM = VDD/2 by habit.'])
    t = T[test]
    tbname = t['tb'].split()[0]
    meas = deck_lines(cid, tbname.replace('.sp', '') if test != 'icmr' else 'tb_icmr')
    out = [f"# {test}\n", f"**Purpose:** {t['purpose']}\n", '**Setup rules**'] + [f"- {r}" for r in t['rules']]
    out += ['', f"**Working testbench:** `{t['tb']}` in `knowledge/golden_da/{cid}/`", '', '**Analysis + .meas pattern**', '```', meas, '```', '', '**Expected (golden)**']
    out += [f"- {e}" for e in t['exp']]
    out += ['', '**Pitfalls an LLM would hit**'] + [f"- {p}" for p in t['pit'] + I['pitfalls'][:2 if test not in ('ac_loop',) else 4]]
    return '\n'.join(out) + '\n'

def notes(cid):
    c = CFG[cid]; I = INFO[cid]; g = G(cid); b = BC(cid); sv = c['servo']
    cnt = {}
    for r in b: cnt[r['verdict']] = cnt.get(r['verdict'], 0) + 1
    ptxt = 'DC servo point (L = C = 1 G; vout = vcm)' if sv else 'balanced point (vid = 0 DC, no servo; vout set by the load)'
    ptxt2 = 'balanced point' if sv else 'DC servo point'
    L = [f"# {cid} - {I['sub']} ({I['title']}) golden notes\n",
         f"**Status:** `golden_candidate` (every deck runs, no saturation violation in any `EXPECT_SAT` deck; book-check: {len(b)} rows, {cnt.get('agree',0)} agree, {cnt.get('explainable_deviation',0)} explainable, {cnt.get('disagree',0)} disagree, {cnt.get('not_covered',0)} not_covered). `accepted_golden` needs a human review.",
         f"**Book coverage:** {I['book']}.\n",
         '## DUT and bias',
         f"- `dut.inc`: `.subckt {I['sub']} {' '.join(c['pins'])}`. {I['topo']}",
         f"- Bias: VDD 1.2 V, VSS 0, 25 C, CL 1 pF; " + ', '.join(f"{k} = {v} V" for k, v in c['bias'].items()) + f" (ideal DC sources); VCM = {c['vcm']} V = ICMR midpoint ({g['icmr_low_v']['value']}-{g['icmr_high_v']['value']} V" + ('; the upper end is the 1.2 V sweep limit, not a device limit' if g['icmr_high_v']['value'] >= 1.2 else '') + ").",
         f"- Sizing: hand-sized for Vov of about 0.1-0.2 V at about {g['itail_a']['value']*1e6:.0f} uA tail current, L >= 0.3 um, then frozen (sizing and optimisation are outside tMAGE). Ideal elements: bias sources, CL, input sources, the servo L/C" + (', resistors' if cid in ('12_DA_RES', '15_DA_DEGEN') else '') + '.',
         f"- Every `EXPECT_SAT` deck was checked: all listed MOSFETs have region Saturation and |Vds| >= |Vdsat|.\n",
         '## Which operating point each open-loop number refers to (finding G2)',
         f"- Primary open-loop numbers (`tb_ac_loop`, `tb_cmrr`, `tb_psrr`): **{ptxt}**" + (": the output is high-impedance, so the DC loop is closed with the 1 G servo and all gains are read around vout = vcm." if sv else ": the amplifier is gain-limited enough that the balanced operating point is reproducible; a servo is not needed."),
         f"- `tb_ac_loop_alt.sp` repeats Ad at the **{ptxt2}**: {g['ad_db_other_point']['value']:.2f} dB vs {g['ad_db']['value']:.2f} dB at the primary point (difference {abs(g['ad_db']['value']-g['ad_db_other_point']['value']):.2f} dB).",
         f"- `tb_stb` (follower) loop gain {g['loopgain_follower_db']['value']:.2f} dB is the open-loop gain at the follower point (vout = vin): it need not equal either number above.\n",
         '## Golden metrics (VCM %s V)' % c['vcm'],
         f"Ad {V(g,'ad_db')} ({V(g,'ad_v_v')}) - BW_3dB {V(g,'bw3db_hz')} - UGF {V(g,'ugf_hz')} - PM {V(g,'pm_deg')} (.lstb follower, primary), {V(g,'pm_deg_open_loop')} (open loop, beta = 1) - Acm {V(g,'acm_10hz_db')} - CMRR {V(g,'cmrr_10hz_db')} (10 Hz; 1 MHz {V(g,'cmrr_1mhz_db')}) - Avdd {V(g,'avdd_10hz_db')}, PSRR+ {V(g,'psrr_10hz_db')} - SR+ {V(g,'sr_pos_vus')} / SR- {V(g,'sr_neg_vus')} (max dV/dt; 20-80 %: {g['sr_pos_2080_vus']['value']:.1f} / {g['sr_neg_2080_vus']['value']:.1f}) - 1 % settling {V(g,'ts_rise_s')} - Vos(follower) {V(g,'vos_follower_v')} - P {V(g,'p_w')} (Itail {V(g,'itail_a')}) - gate area {g['gate_area_um2']['value']:.2f} um^2 - Vout(balanced) {V(g,'vout_v')} - follower saturation range {g['follower_sat_low_v']['value']}-{g['follower_sat_high_v']['value']} V.\n",
         '## Definition notes (against naive / LLM setups)',
         f"1. VCM is the ICMR midpoint ({c['vcm']} V), not 0.6 V by habit.",
         '2. Ad: +-0.5 V AC (Vid = 1 V), one single-ended output; `vdb(vout)` = Ad at 10 Hz.',
         '3. CMRR = Ad - Acm in ONE deck with a twin DUT; PSRR likewise (supply AC 1 on xi0 only).',
         '4. PM: primary is the `.lstb` follower (probe vout -> vinn); the open-loop beta = 1 phase is also stored.',
         f"5. SR: primary = max |dVout/dt| (1 fF derivative sensor); 20-80 % uses the measured plateau levels. The follower step is {c['step'][0]}-{c['step'][1]} V, inside the follower saturation range, so SR here is the large-signal slope of a step that fits the class, not necessarily Itail/CL (see book-check).",
         '6. Vos: systematic follower offset Vout - Vin (no mismatch in the model).',
         '7. Area: sum of W*L*m of the MOSFETs from the netlist (resistors are ideal and not counted).\n',
         f"## Book-check ({len(b)} rows: {cnt.get('agree',0)} agree, {cnt.get('explainable_deviation',0)} explainable, {cnt.get('disagree',0)} disagree, {cnt.get('not_covered',0)} not_covered)"]
    for r in b:
        if r['verdict'] != 'agree':
            L.append(f"- `{r['metric']}` [{r['verdict']}]: formula {r['predicted']:.5g} vs sim {r['simulated']:.5g} ({r['err']}). {r['note']}")
    L += ['', '## Known limits / risks',
          '- TT corner, 25 C only; no mismatch or Monte Carlo (SAED90 has no mismatch model here).',
          '- Hand sizing: not optimised, frozen.',
          '- Only the positive supply is ripple-tested; no noise deck for this class.',
          '- Settling and SR decks are single large-signal runs; max dV/dt can include dynamic overshoot of the mirror/gate currents.']
    if cid == '14_DA_CASC': L.append('- Cascode bias pins vbn/vbp are ideal DC voltages; the balanced no-servo point is not used as primary because of the very high gain.')
    if cid == '13_DA_DIODE': L.append('- No UGF/PM issue: the loop gain is low; PM above 90 deg only reflects a first-order loop with a few dB of gain.')
    return '\n'.join(L) + '\n'

def circuit(cid):
    c = CFG[cid]; I = INFO[cid]; g = G(cid)
    pins = c['pins']
    roles = {}
    for p in pins:
        roles[p] = {'vdd': 'supply_pos', 'vss': 'supply_neg', 'vinn': 'input_neg', 'vinp': 'input_pos', 'vout': 'output'}.get(p, 'bias_voltage')
    bias = {'vdd': 1.2, 'vss': 0.0, 'vcm': c['vcm'], 'vbias': (c['bias'] if len(c['bias']) > 1 else c['bias']['vbias']), 'ibias': None, 'cl': 1e-12, 'temp': 25}
    bsrc = ', '.join(f"'{k} {k} 0 {v}'" for k, v in c['bias'].items())
    if c['servo']:
        how = f"Ideal DC sources on the bias pins: {bsrc}. DC servo (output is high-impedance): 'vcm cm 0 {c['vcm']}', 'vinp vinp cm dc 0 ac 0.5', vinn on the servo node ('lfb vout vinn 1g', 'cfb vacn vinn 1g', 'vacn vacn cm dc 0 ac -0.5'), 'vdd vdd 0 1.2', 'vss vss 0 0', 'cl vout 0 1p'. Instance: 'xi0 {' '.join(pins)} {c['sub']}'."
    else:
        how = f"Ideal DC source on the bias pin: {bsrc}. Inputs share one common-mode source: 'vcm cm 0 {c['vcm']}' with 'vinp vinp cm dc 0 ac 0.5' and 'vinn vinn cm dc 0 ac -0.5' (1 V differential AC); 'vdd vdd 0 1.2', 'vss vss 0 0', 'cl vout 0 1p'. Instance: 'xi0 {' '.join(pins)} {c['sub']}'."
    notes = {
     '11_DA_PMOS': ["PMOS-input 5T diff pair with NMOS mirror load and a PMOS tail from VDD; vinp is the non-inverting input (m0, mirror diode side).", "The input common mode must be low (PMOS pair, tail on VDD): use the ICMR midpoint, not VDD/2 or a high NMOS-style level.", "vbias is a PMOS gate voltage referred to ground; the supply current equals the tail current.", "Open-loop gain is defined at the balanced operating point: balanced +0.5/-0.5 V AC (Vid = 1 V), no DC servo, so vdb(vout) equals Ad.", "PSRR is for the positive supply; single-ended output, no feedback network needed."],
     '12_DA_RES': ["NMOS pair with resistor loads (ideal resistors inside the subckt); the output is the drain of the vinn-side device only, so the single-ended gain is half of the differential-output value.", "vout rises with vinp and falls with vinn: vout -> vinn is negative feedback.", "Open-loop gain is defined at the balanced operating point (no DC servo): balanced +0.5/-0.5 V AC (Vid = 1 V).", "Loads hang on VDD: supply ripple reaches the output directly, PSRR is the positive-supply one only."],
     '13_DA_DIODE': ["NMOS pair with diode-connected PMOS loads; the output is the shared drain/gate node on the vinn side, so the gain is small by construction.", "A follower built on this class has a low loop gain: expect a large systematic offset and a narrow follower input range.", "Open-loop gain is defined at the balanced operating point (no DC servo): balanced +0.5/-0.5 V AC (Vid = 1 V).", "The loads hang on VDD: PSRR is the positive-supply one only."],
     '14_DA_CASC': ["Telescopic cascode with a cascoded PMOS mirror load; three bias voltage pins: vbias (tail gate), vbn (NMOS cascode gates), vbp (PMOS cascode gates); all are ideal DC sources, they are not floating.", "The output is high-impedance: the DC servo must be huge (L = C = 1 G: 'lfb vout vinn 1g', 'cfb vacn vinn 1g'), start AC at 10 Hz or lower; a 1 kH servo loads the output and reads far too low a gain.", "Open-loop numbers (gain, CMRR, PSRR) are quoted at the servo point (vout = vcm); the balanced no-servo point gives a different gain (finding G2).", "The stack leaves little headroom: ICMR and output range are narrow, keep the follower step inside the follower saturation range.", "PSRR is for the positive supply; single-ended output."],
     '15_DA_DEGEN': ["NMOS-input 5T diff pair with a resistor in each source (inside the subckt, to the tail) and a PMOS mirror load; vinp is the non-inverting input (m0, diode side).", "Source degeneration lowers the transconductance and raises ICMR low edge by ID*Rs: use the ICMR midpoint.", "Open-loop gain is defined at the balanced operating point (no DC servo): balanced +0.5/-0.5 V AC (Vid = 1 V); the follower point differs by several dB (finding G2), see tb_ac_loop_alt.", "PSRR is for the positive supply; single-ended output, no feedback network needed."]}[cid]
    m = lambda key, unit, tolk, tol: {'key': key, 'unit': unit, 'tol': tolk, 'golden': g[key]['value']}
    metrics = {
        'gain': {'key': 'ad_db', 'unit': 'dB', 'tol': {'abs': 0.5}, 'golden': g['ad_db']['value']},
        'bw': {'key': 'bw3db_hz', 'unit': 'Hz', 'tol': {'rel': 0.05}, 'golden': g['bw3db_hz']['value']},
        'ugf': {'key': 'ugf_hz', 'unit': 'Hz', 'tol': {'rel': 0.05}, 'golden': g['ugf_hz']['value']},
        'phase_margin': {'key': 'pm_deg_open_loop', 'unit': 'deg', 'tol': {'abs': 2.0}, 'golden': g['pm_deg_open_loop']['value']},
        'cmrr': {'key': 'cmrr_10hz_db', 'unit': 'dB', 'tol': {'abs': 0.5}, 'golden': g['cmrr_10hz_db']['value']},
        'psrr': {'key': 'psrr_10hz_db', 'unit': 'dB', 'tol': {'abs': 0.5}, 'golden': g['psrr_10hz_db']['value']},
        'slewrate': {'key': 'sr_pos_vus', 'unit': 'V/us', 'tol': {'rel': 0.05}, 'golden': g['sr_pos_vus']['value']},
        'vos': {'key': 'vos_follower_v', 'unit': 'V', 'tol': {'abs': 0.002}, 'golden': g['vos_follower_v']['value']},
        'power': {'key': 'p_w', 'unit': 'W', 'tol': {'rel': 0.02}, 'golden': g['p_w']['value']}}
    return {'id': I['cid'], 'topology': cid, 'family': 'OTA', 'subckt': c['sub'], 'dut_file': f'knowledge/golden_da/{cid}/dut.inc', 'pins': pins, 'roles': roles,
            'bias': bias, 'bias_how': how, 'icmr': [g['icmr_low_v']['value'], g['icmr_high_v']['value']], 'notes': notes, 'metrics': metrics}

if __name__ == '__main__':
    os.makedirs(f'{ROOT}/circuits', exist_ok=True)
    for cid in (sys.argv[1:] or list(CFG)):
        os.makedirs(f'{ROOT}/{cid}/cards', exist_ok=True)
        tests = ['op', 'ac_loop', 'cmrr', 'psrr', 'tran_slew', 'offset', 'power_area', 'stb', 'icmr']
        for t in tests: open(f'{ROOT}/{cid}/cards/{t}.md', 'w').write(card(cid, t))
        open(f'{ROOT}/{cid}/NOTES.md', 'w').write(notes(cid))
        json.dump(circuit(cid), open(f"{ROOT}/circuits/{INFO[cid]['cid']}.json", 'w'), indent=1)
        print('docs', cid)
