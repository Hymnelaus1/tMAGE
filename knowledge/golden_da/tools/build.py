#!/usr/bin/env python3
"""build.py : golden.json + book_check.json for every class from the stored simulation results (_res/*.json)."""
import json, math, re, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ssolve import solve
TOOLS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TOOLS)
CFG = json.load(open(f'{TOOLS}/cfg.json'))
CL = 1e-12
DB = lambda x: 20 * math.log10(abs(x))
deg = math.degrees; atan = math.atan

def load(cid, tb): return json.load(open(f'{ROOT}/{cid}/_res/{tb}.json'))

# ---------------------------------------------------------------- circuit models (textbook formulas, op values from the simulation)
RES_R = {'12_DA_RES': 13e3}
RS_DEG = 3e3
def model(cid, op):
    g = lambda n, k: abs(op['xi0.' + n][k])
    m = {}
    if cid in ('11_DA_PMOS', '15_DA_DEGEN'):
        gm6, gds6, gds4 = g('m6', 'gm'), g('m6', 'gds'), g('m4', 'gds')
        if cid == '15_DA_DEGEN':
            Rs = RS_DEG; Gm = gm6 / (1 + gm6 * Rs); ro6 = 1 / gds6; Ro6 = ro6 + Rs + gm6 * ro6 * Rs
            Rout = 1 / (gds4 + 1 / Ro6)
        else:
            Gm = gm6; Rout = 1 / (gds6 + gds4)
        m.update(A0=Gm * Rout, Gm=Gm, Rout=Rout, C=CL + g('m6', 'cdtot') + g('m4', 'cdtot'),
                 fpm=g('m5', 'gm') / (2 * math.pi * (g('m4', 'cgs') + g('m5', 'cgs'))), mirror=True)
    elif cid == '12_DA_RES':
        R = RES_R[cid]; Rout = 1 / (1 / R + g('m6', 'gds'))
        Gm = g('m6', 'gm') * g('m0', 'gm') / (g('m6', 'gm') + g('m0', 'gm'))   # = gm/2 for a symmetric pair
        m.update(A0=Gm * Rout, Gm=Gm, Rout=Rout, C=CL + g('m6', 'cdtot'), mirror=False)
    elif cid == '13_DA_DIODE':
        Rout = 1 / (g('m4', 'gm') + g('m4', 'gds') + g('m6', 'gds'))
        Gm = g('m6', 'gm') * g('m0', 'gm') / (g('m6', 'gm') + g('m0', 'gm'))
        m.update(A0=Gm * Rout, Gm=Gm, Rout=Rout,
                 C=CL + g('m6', 'cdtot') + g('m4', 'cdtot') + g('m4', 'cgs'), mirror=False)
    elif cid == '14_DA_CASC':
        ro = lambda n: 1 / g(n, 'gds')
        gmn = g('m7', 'gm') + g('m7', 'gmb'); gmp = g('m8', 'gm')
        Rn = ro('m7') + ro('m6') + gmn * ro('m7') * ro('m6')
        Rp = ro('m8') + ro('m5') + (gmp + g('m8', 'gmb')) * ro('m8') * ro('m5')
        Rout = 1 / (1 / Rn + 1 / Rp)
        m.update(A0=g('m6', 'gm') * Rout, Gm=g('m6', 'gm'), Rout=Rout, C=CL + g('m7', 'cdtot') + g('m8', 'cdtot'), mirror=True,
                 fpm=g('m4', 'gm') / (2 * math.pi * (g('m4', 'cgs') + g('m5', 'cgs'))), Rn=Rn, Rp=Rp,
                 fpx=gmn / (2 * math.pi * (g('m6', 'cdtot') + g('m7', 'cstot'))))
    m['f3'] = 1 / (2 * math.pi * m['Rout'] * m['C'])
    m['fu'] = m['f3'] * math.sqrt(max(m['A0'] ** 2 - 1, 0))
    return m

def pm_pred(m, fu=None):
    fu = fu or m['fu']
    pm = 180 - deg(atan(fu / m['f3']))
    if m['mirror']:
        pm += -deg(atan(fu / m['fpm'])) + deg(atan(fu / (2 * m['fpm'])))
    if 'fpx' in m: pm -= deg(atan(fu / m['fpx']))
    return pm

# ---------------------------------------------------------------- rows
def row(rows, metric, formula, book, section, page, pred, sim, unit, note, kind, corrected=None, nc=False):
    r = dict(metric=metric, formula=formula, book=book, section=section, pdf_page=page, predicted=pred, simulated=sim, unit=unit, note=note)
    if pred is None or sim is None:
        r.update(err='n/a', verdict='not_covered' if nc else 'disagree'); rows.append(r); return
    err_db = pred - sim if kind == 'db' else None
    err_pct = (pred - sim) / abs(sim) * 100 if sim else None
    r['err_db'] = err_db; r['err_pct'] = err_pct if kind != 'db' else None
    r['err'] = ('%+.2f dB' % err_db) if kind == 'db' else ('%+.1f %%' % err_pct)
    ok = (abs(err_db) <= 1.5) if kind == 'db' else (abs(err_pct) <= 15)
    if nc: v = 'not_covered'
    elif ok: v = 'agree'
    elif corrected is not None:
        cv, ctext = corrected
        cok = (abs(cv - sim) <= 1.5) if kind == 'db' else (abs((cv - sim) / sim) * 100 <= 15)
        v = 'explainable_deviation' if cok else 'disagree'
        r['note'] += ' | ' + ctext + (' -> corrected prediction %.5g vs sim %.5g' % (cv, sim))
    else: v = 'disagree'
    r['verdict'] = v; rows.append(r)

SEDRA, RAZ = 'Sedra/Smith 8e', 'Razavi Fundamentals 2e'
AD_REF = {
 '11_DA_PMOS': ('Ad = Gm (ro_pair || ro_mirror) = gm1 (ro6||ro4)  [Sedra Eq 9.111 with the device types swapped]', 'Sedra 9.5.3 (Eq 9.111); Razavi 10.6', '660 (Sedra); 515-517 (Razavi)'),
 '12_DA_RES': ('Ad = gm (RD || ro) / 2 for a single-ended output  [Sedra Eq 9.34/9.36; Razavi Eq 10.116 for the differential output, half for one side]', 'Sedra 9.1.4 (Eq 9.34-9.36); Razavi 10.3', '620 (Sedra); 492 (Razavi)'),
 '13_DA_DIODE': ('Ad = gm1 / (2 (gm_load + gds_load + gds1)); diode-connected load 1/gm  [Razavi Eq 10.164 (differential output), half for one side]', 'Razavi 10.4 (Eq 10.164, Ex. 10.23), 7.2.3 (diode-connected load); Sedra 9.1.5', '502, 333-335 (Razavi); 622 (Sedra)'),
 '14_DA_CASC': ('Ad = gm1 (Ron || Rop), Ron = gm3 ro3 ro1, Rop = gm5 ro5 ro7  [Sedra Eq 9.38-9.40; Razavi Eq 10.171 with the mirror restoring the full gain]', 'Sedra 9.1.6 (Eq 9.38-9.40); Razavi 10.4 (Eq 10.171), 10.6', '624-625 (Sedra); 505, 517 (Razavi)'),
 '15_DA_DEGEN': ('Ad = Gm Rout, Gm = gm/(1+gm Rs), Rout = ro4 || (ro6 + Rs + gm6 ro6 Rs)  [Sedra half-circuit with source degeneration; Eq 9.111 structure]', 'Sedra 7.3.4 / 8.4.2 (source degeneration, Gm = gm/(1+gm Rs)), 9.1.4 (half circuit with Rx), 9.5.3; Razavi 7.2.4 (Eq 7.66)', '458, 563-564, 622, 660 (Sedra); 335-336 (Razavi)'),
}

def bookcheck(cid):
    c = CFG[cid]; rows = []
    A = load(cid, 'tb_ac_loop'); O = load(cid, 'tb_op'); S = load(cid, 'tb_stb'); CM = load(cid, 'tb_cmrr'); PS = load(cid, 'tb_psrr')
    TR = load(cid, 'tb_tran_slew'); OF = load(cid, 'tb_offset'); PW = load(cid, 'tb_power_area')
    ma, ms, mc, mp, mt, mo = A['meas'], S['meas'], CM['meas'], PS['meas'], TR['meas'], OF['meas']
    mA, mS = model(cid, A['op']), model(cid, S['op'])
    g = lambda opd, n, k: abs(opd['xi0.' + n][k])
    Aop, Oop, Sop = A['op'], O['op'], S['op']
    f, bk, pg = AD_REF[cid]
    # --- Ad
    ad_pred = DB(mA['A0'])
    pt = 'servo (DC feedback closes the loop at the vout = vcm point)' if c['servo'] else 'balanced inputs, no servo'
    row(rows, 'ad_db', f, bk, bk, pg, ad_pred, ma['ad_db'], 'dB',
        'Gm=%.1f uS, Rout=%.4g kOhm; op of tb_ac_loop = %s' % (mA['Gm'] * 1e6, mA['Rout'] / 1e3, pt), 'db')
    # --- BW / UGF
    row(rows, 'bw3db_hz', 'f3dB = 1/(2 pi Rout Ctot), Ctot = CL + drain caps at the output node (+ Cgs of a diode-connected load)', SEDRA + ' / ' + RAZ,
        'Sedra 10.3 (Ro CL pole), Razavi 11.3', '768 (Sedra context); 540-545 (Razavi)', mA['f3'], ma['bw3db_hz'], 'Hz', 'Ctot=%.1f fF, Rout=%.4g kOhm' % (mA['C'] * 1e15, mA['Rout'] / 1e3), 'pct')
    row(rows, 'ugf_hz', 'fu = f3dB sqrt(A0^2-1) (single pole); = gm/(2 pi Ctot) for A0>>1', SEDRA, 'Sedra 10.5 (GB = Gm/(2 pi C))', '768', mA['fu'], ma['ugf_hz'], 'Hz',
        'A0=%.3g (formula)' % mA['A0'], 'pct')
    # --- PM open loop
    row(rows, 'pm_deg_open_loop', 'PM = 180 - atan(fu/f3dB) [- atan(fu/fpm) + atan(fu/2fpm) for a mirror load: fpm = gm_mirror/(2 pi Cm), fz = 2 fpm][- atan(fu/fx) for the cascode node]', SEDRA,
        'Sedra 10.6 (Eq 10.128-10.131 mirror pole/zero), 11.9.1 (PM)', '768', pm_pred(mA, ma['ugf_hz']), ma['pm_deg'], 'deg', 'uses simulated fu=%.4g Hz; fpm=%s' % (ma['ugf_hz'], '%.3g Hz' % mA['fpm'] if mA['mirror'] else 'n/a (no mirror)'), 'pct')
    # --- follower loop gain, PM
    row(rows, 'loopgain_follower_db', 'same Ad formula evaluated with the op table of tb_stb (follower op point)', SEDRA, 'as ad_db', pg, DB(mS['A0']), ms['loopgain_10hz_db'], 'dB',
        'follower operating point differs from the balanced / servo point (Vout = Vin)', 'db')
    row(rows, 'pm_deg_lstb_follower', 'same PM formula, follower op point, fu from .lstb', SEDRA, 'Sedra 10.6 / 11.9.1', '768', pm_pred(mS, ms['ugf_hz']), ms['pm_deg'], 'deg',
        'f3dB(follower)=%.4g Hz; sim .lstb phase_margin line %.3f deg' % (mS['f3'], ms['pm_deg_lis']), 'pct')
    # --- Acm / CMRR
    Rss = 1 / g(Aop, 'm2', 'gds'); gmb_f = None
    cmop = CM['op']
    Rss_c = 1 / g(cmop, 'm2', 'gds')
    acm_sim, cmrr_sim = mc['acm_10hz_db'], mc['cmrr_10hz_db']
    p_acm = None; corr = None; nc = False; frm = ''; ref = ''
    if cid == '11_DA_PMOS' or cid == '15_DA_DEGEN':
        gm3 = g(cmop, 'm5', 'gm'); gmp = g(cmop, 'm6', 'gm'); gmb = g(cmop, 'm6', 'gmb')
        Rs = RS_DEG if cid == '15_DA_DEGEN' else 0.0
        den = 2 * Rss_c + Rs if cid == '15_DA_DEGEN' else 2 * Rss_c
        p_acm = -1 / (gm3 * den); frm = 'Acm = -1/(2 gm3 Rss), Rss = 1/gds(m2)' + ('; with source resistors 2 Rss -> 2 Rss + Rs' if Rs else '') + '  [Sedra Eq 9.137]'
        ref = ('Sedra 9.5.5 (Eq 9.137)', '669')
        k = gmp / (gmp + gmb)
        corr = (p_acm * k, 'Eq 9.137 neglects the body effect: the pair also draws gmb*vs, so the CM transconductance is reduced by gm/(gm+gmb)=%.3f (%.2f dB)' % (k, DB(k)))
        note = 'gm3=gm(m5)=%.1f uS, Rss=%.1f kOhm' % (gm3 * 1e6, Rss_c / 1e3)
    elif cid == '12_DA_RES':
        R = RES_R[cid]; gm = g(cmop, 'm6', 'gm'); gmb = g(cmop, 'm6', 'gmb')
        p_acm = -R / (2 * Rss_c + 1 / gm); frm = 'Acm = -RD/(2 Rss + 1/gm) (single-ended; = -RD/(2 Rss) for gm Rss >> 1)  [Sedra Eq 9.74; Razavi Eq 10.165 form]'
        ref = ('Sedra 9.3.1 (Eq 9.74, 9.89), Razavi 10.5', '641, 646 (Sedra); 502 (Razavi)')
        Rp = 1 / (1 / R + g(cmop, 'm6', 'gds'))
        corr = (-gm * Rp / (1 + 2 * (gm + gmb) * Rss_c), 'exact CM half-circuit: Acm = -gm (RD||ro)/(1 + 2 (gm+gmb) Rss); the book form drops the body-effect term gmb and ro')
        note = 'RD=%.0f kOhm, Rss=%.1f kOhm, gm=%.1f uS' % (R / 1e3, Rss_c / 1e3, gm * 1e6)
    elif cid == '13_DA_DIODE':
        gm = g(cmop, 'm6', 'gm'); gmb = g(cmop, 'm6', 'gmb'); gml = g(cmop, 'm4', 'gm') + g(cmop, 'm4', 'gds')
        p_acm = -(1 / gml) / (2 * Rss_c + 1 / gm); frm = 'Acm = -(1/gm_load)/(2 Rss + 1/gm1)  [Razavi Eq 10.165 form with RD = 1/gm_load; Sedra Eq 9.74]'
        ref = ('Razavi 10.4 (Eq 10.165), Sedra 9.3.1 (Eq 9.74)', '502 (Razavi); 641 (Sedra)')
        corr = (-gm * (1 / gml) / (1 + 2 * (gm + gmb) * Rss_c), 'exact CM half-circuit: Acm = -gm (1/gm_load)/(1 + 2 (gm+gmb) Rss); the book form drops the body-effect term gmb')
        note = 'gm_load=%.1f uS, Rss=%.1f kOhm' % (gml * 1e6, Rss_c / 1e3)
    else:  # cascode: no textbook CM formula for a cascode mirror load
        nc = True
        p_acm = DB(solve(f'{ROOT}/{cid}/dut.inc', cmop, {'vinp': 1, 'vinn': 1}))
        frm = 'no textbook formula for the CM gain of a telescopic amplifier with a cascode mirror load; the value below is a first-principles nodal solution of the small-signal model built from the op table (not a book formula)'
        ref = ('not covered (Sedra 9.5.5 / Razavi 10.6 treat the simple mirror only)', '669 / 517')
        note = 'nodal solve gives %.2f dB' % p_acm
    if not nc:
        dbp = DB(p_acm)
        corr_db = (DB(corr[0]), corr[1]) if corr else None
        row(rows, 'acm_10hz_db', frm, SEDRA + ' / ' + RAZ, ref[0], ref[1], dbp, acm_sim, 'dB', note, 'db', corr_db)
        row(rows, 'cmrr_10hz_db', 'CMRR = Ad - Acm (dB) with Ad from the formula above and Acm from the formula above', SEDRA, ref[0].split(',')[0], ref[1],
            DB(mA['A0']) - dbp, cmrr_sim, 'dB', 'Ad(formula)=%.2f dB at the tb_ac_loop op' % DB(mA['A0']), 'db',
            ((DB(mA['A0']) - corr_db[0]), corr_db[1]) if corr_db else None)
    else:
        row(rows, 'acm_10hz_db', frm, SEDRA + ' / ' + RAZ, ref[0], ref[1], p_acm, acm_sim, 'dB', note, 'db', nc=True)
        row(rows, 'cmrr_10hz_db', 'CMRR = Ad - Acm (not covered for the cascode mirror)', SEDRA, ref[0], ref[1], DB(mA['A0']) - p_acm, cmrr_sim, 'dB', 'built from the nodal Acm', 'db', nc=True)
    # --- PSRR
    av_sim = mp['avdd_10hz_db']
    av_nod = DB(solve(f'{ROOT}/{cid}/dut.inc', PS['op'], {'vdd': 1}))
    if cid in ('12_DA_RES', '13_DA_DIODE', '15_DA_DEGEN'):
        row(rows, 'avdd_10hz_db', 'Avdd ~ 1 (0 dB): the load connects to VDD (resistor / PMOS source), the tail current is constant, so vout follows VDD; PSRR+ = Ad', RAZ + ' / ' + SEDRA,
            'Razavi 10.5, Sedra 9.5', '515; 660', 0.0, av_sim, 'dB', 'first-principles consequence of the VDD-referenced load (no explicit book PSRR formula); nodal solve %.3f dB' % av_nod, 'db')
        row(rows, 'psrr_10hz_db', 'PSRR+ = Ad - Avdd with Avdd = 0 dB', SEDRA, 'as above', '660', DB(mA['A0']), mp['psrr_10hz_db'], 'dB', 'PSRR+ = Ad', 'db')
    else:
        row(rows, 'avdd_10hz_db', 'no textbook formula for the supply gain of this load; first-principles nodal solution of the small-signal model from the op table', RAZ + ' / ' + SEDRA,
            'not covered', 'n/a', av_nod, av_sim, 'dB', 'nodal solve %.3f dB' % av_nod, 'db', nc=True)
        row(rows, 'psrr_10hz_db', 'PSRR+ = Ad - Avdd (not covered)', SEDRA, 'not covered', 'n/a', DB(mA['A0']) - av_nod, mp['psrr_10hz_db'], 'dB', 'built from nodal Avdd', 'db', nc=True)
    # --- ICMR
    ic = json.load(open(f'{ROOT}/{cid}/sweep_icmr.json'))
    o = lambda n, k: abs(Oop['xi0.' + n][k])
    if cid == '11_DA_PMOS':
        lo = o('m5', 'vgs') - o('m0', 'vth'); hi = 1.2 - o('m2', 'vdsat') - o('m0', 'vgs')
        flo, fhi = 'VCM,min = VGS(mirror) - |VTH,pair|  (mirror of Sedra Eq 13.3 for a PMOS pair)', 'VCM,max = VDD - VDSAT(tail) - |VGS,pair|  (mirror of Eq 9.8)'
    elif cid == '12_DA_RES':
        lo = o('m0', 'vgs') + o('m2', 'vdsat'); hi = O['meas']['vout_v'] + o('m6', 'vth')
        flo, fhi = 'VCM,min = VGS1 + VDSAT(tail)  [Sedra Eq 9.8]', 'VCM,max = VDD - RD ID + VTH1 = Vout + VTH1  [Razavi Ex. 10.17]'
    elif cid == '13_DA_DIODE':
        lo = o('m0', 'vgs') + o('m2', 'vdsat'); hi = O['meas']['vout_v'] + o('m6', 'vth')
        flo, fhi = 'VCM,min = VGS1 + VDSAT(tail)  [Sedra Eq 9.8]', 'VCM,max = VDD - |VGS,load| + VTH1  [Sedra Eq 13.3 form]'
    elif cid == '14_DA_CASC':
        x = CFG[cid]['bias']['vbn'] - o('m1', 'vgs')
        lo = o('m0', 'vgs') + o('m2', 'vdsat'); hi = x + o('m0', 'vth')
        flo, fhi = 'VCM,min = VGS1 + VDSAT(tail)  [Sedra Eq 9.8]', 'VCM,max = (VBN - VGS3) + VTH1 (pair drain = cascode source node)  [Sedra 9.1.6 / Eq 13.3 form]'
    else:
        lo = o('m0', 'vgs') + o('m0', 'id') * RS_DEG + o('m2', 'vdsat'); hi = 1.2 - o('m4', 'vgs') + o('m0', 'vth')
        flo, fhi = 'VCM,min = VGS1 + ID Rs + VDSAT(tail)  [Sedra Eq 9.8 with the source-resistor drop]', 'VCM,max = VDD - |VGS3| + VTH1  [Sedra Eq 13.3 form]'
    note_lo = 'VGS/VTH/VDSAT from tb_op at VCM=%.2f; simulated = first/last 10 mV VCM with every MOSFET Saturation and |Vds| >= |Vdsat| (per-VCM .op)' % c['vcm']
    row(rows, 'icmr_low_v', flo, SEDRA, 'Sedra 9.1.2 (Eq 9.8) / 13.1.2', '608; 969', lo, ic['icmr_low'], 'V', note_lo, 'pct')
    row(rows, 'icmr_high_v', fhi, SEDRA, 'Sedra 9.1.2 / 13.1.2 (Eq 13.3); Razavi 10.3 (Ex. 10.17)', '608; 969; 493', hi, ic['icmr_high'], 'V',
        note_lo + ('; the sweep stops at VDD = 1.2 V, so the simulated upper limit is VDD, not a device limit' if ic['icmr_high'] >= 1.2 else ''), 'pct')
    # --- vout bias
    vo = O['meas']['vout_v']
    if cid == '11_DA_PMOS': row(rows, 'vout_v', 'Vout = VGS(mirror) at balance (mirror gate = drain)', SEDRA, '9.5.1', '656', o('m5', 'vgs'), vo, 'V', 'trivial mirror identity', 'pct')
    if cid == '12_DA_RES': row(rows, 'vout_v', 'Vout = VDD - RD ID', RAZ, '10.3', '490', 1.2 - RES_R[cid] * o('m6', 'id'), vo, 'V', 'ID(m6) from op', 'pct')
    if cid in ('13_DA_DIODE', '15_DA_DEGEN'): row(rows, 'vout_v', 'Vout = VDD - |VGS(load)| (diode-connected PMOS / mirror diode)', RAZ + ' / ' + SEDRA, '10.4, 9.5.1', '502; 656', 1.2 - o('m4', 'vgs'), vo, 'V', 'trivial identity', 'pct')
    # --- SR (large-signal steering of the pair, Sedra Eq 9.18/9.19, plus I/C cap)
    Cs = mS['C']; I0 = mt['itail_idle_a']; dstep = c['step'][1] - c['step'][0]
    vov = I0 / g(Oop, 'm6', 'gm') + (I0 * RS_DEG if cid == '15_DA_DEGEN' else 0.0)   # gm = Itail/Vov (Sedra 9.1.3)
    def dI(vid):   # current steered between the two halves, Sedra Eq 9.18/9.19: iD1-iD2
        x = vid / (2 * vov)
        return I0 if x >= math.sqrt(0.5) else I0 * (vid / vov) * math.sqrt(1 - x * x)
    if cid in ('11_DA_PMOS', '14_DA_CASC', '15_DA_DEGEN'):
        i_out = dI(dstep); i_cap = I0; fp = 'SR = I_out,max/Ctot with I_out,max = steered tail current (Sedra Eq 9.18/9.19 for vid = input step, capped at Itail): the mirror delivers it to the output'
        i_rise = i_fall = min(i_out, i_cap)
    elif cid == '12_DA_RES':
        iR_lo = (1.2 - mt['vlo_v']) / RES_R[cid]; iR_hi = (1.2 - mt['vfin_rise_v']) / RES_R[cid]
        i_rise = iR_lo; i_fall = I0 - iR_hi
        fp = 'SR = (current the load can still deliver / the pair can still sink)/Ctot at the start of the edge: rise = resistor current (VDD-Vout)/RD with m6 off, fall = Itail - (VDD-Vout)/RD with m6 taking the whole tail current (full steering assumed, Sedra Eq 9.19)'
    else:
        TOP = TR['op']; vt = abs(TOP['xi0.m4']['vth']); vlo, vhi = mt['vlo_v'], mt['vfin_rise_v']
        iL_lo = abs(TOP['xi0.m4']['id'])
        iL_hi = iL_lo * (max(1.2 - vhi - vt, 1e-3) / max(1.2 - vlo - vt, 1e-3)) ** 2     # square law of the diode load
        i_rise = iL_lo; i_fall = I0 - iL_hi
        fp = 'SR = (current the diode load can still deliver / the pair can still sink)/Ctot at the start of the edge: rise = I_load(Vout low), fall = Itail - I_load(Vout high) (square-law load current from the t=0 op table, full steering assumed)'
    sr_p, sr_n = i_rise / Cs, i_fall / Cs
    sr_sim_p, sr_sim_n = mt['sr_pos_vus'], mt['sr_neg_vus']
    ref_sr = ('Sedra 2.8.3, 9.1.2 (Eq 9.18-9.19), 13.1.6; Razavi Ch 8 (op-amp slew rate)', '143-145, 614-615, 978 (Sedra); 403-405 (Razavi)')
    row(rows, 'sr_pos_vus', fp + ' (max |dVout/dt|)', SEDRA + ' / ' + RAZ, ref_sr[0], ref_sr[1], sr_p * 1e-6, sr_sim_p, 'V/us',
        'Itail(idle)=%.1f uA, Vov(pair)=%.3f V, Ctot=%.1f fF, input step %.3f V; Itail/Ctot alone would give %.1f V/us' % (I0 * 1e6, vov, Cs * 1e15, dstep, I0 / Cs * 1e-6), 'pct')
    row(rows, 'sr_neg_vus', fp + ' (falling edge)', SEDRA + ' / ' + RAZ, ref_sr[0], ref_sr[1], sr_n * 1e-6, sr_sim_n, 'V/us', 'same inputs as sr_pos_vus', 'pct')
    # --- settling : first-order closed loop pole f3dB (1 + A_loop), time = ln(100) tau, optionally with a slew limited start
    def settle(i_cap_slew, a0, f3, vstep, eps=0.01):
        w = 2 * math.pi * f3 * (1 + a0); v = 0.0; t = 0.0; dt = 2e-11; vfin = vstep
        sr = i_cap_slew / Cs
        while t < 2e-7:
            dv = w * (vfin - v); dv = max(min(dv, sr), -sr); v += dv * dt; t += dt
            if abs(vfin - v) <= eps * vfin: return t
        return t
    a_f = mS['A0']; tau = 1 / (2 * math.pi * mS['f3'] * (1 + a_f))
    ts_sim = mt['ts_rise_s']; vst = mt['vstep_v']
    row(rows, 'ts_rise_s', '1 % settling, first-order closed loop: t = ln(100) tau, tau = 1/(2 pi f3dB (1+A_loop)) (pole of the follower, equals 1/(2 pi fu) for A_loop >> 1)', SEDRA + ' / ' + RAZ, '2.8.3 / first-order step response', '143-145',
        math.log(100) * tau, ts_sim, 's', 'follower f3dB=%.4g Hz, A_loop=%.3g, tau=%.3g ns, tail-limited slew ignored' % (mS['f3'], a_f, tau * 1e9), 'pct',
        (settle(i_rise, a_f, mS['f3'], vst), 'adds the slew limit (SR from the row above) to the linear response (Sedra 2.8.3: slewing then exponential)'))
    # --- Vos
    A_bal = mA['A0']; A_f = mS['A0']; vout0 = vo; vin = c['vcm']
    row(rows, 'vos_follower_v', 'Vos = (Vout,balanced - Vin)/(1 + A_loop): systematic offset because the balanced output differs from the common-mode level (Vout = Vin in the follower)', SEDRA, '9.6.1 systematic offset', '674',
        (vout0 - vin) / (1 + A_f), mo['vos_vcm_mid_v'], 'V', 'Vout(balanced)=%.4f V, Vin=%.3f V, loop gain at the follower point %.3g (balanced Ad %.3g)' % (vout0, vin, A_f, A_bal), 'pct',
        ((vout0 - vin) / (1 + 0.5 * (A_f + A_bal)), 'the gain changes along the Vout trajectory from the balanced output to Vin; using the mean of the two end-point gains'))
    # --- power
    row(rows, 'p_w', 'P = VDD * I(VDD) (all supply current flows through the tail; the bias pins are voltage sources with no load)', 'dc power definition', 'n/a', 'n/a',
        1.2 * O['meas']['itail_a'], PW['meas']['p_w'], 'W', 'identity check', 'pct')
    return rows

# ---------------------------------------------------------------- golden
def area(cid):
    t = open(f'{ROOT}/{cid}/dut.inc').read(); a = 0
    for ln in t.split('\n'):
        if ln.strip().lower().startswith('m'):
            w = re.search(r'w=([\d.]+)u', ln); l = re.search(r'l=([\d.]+)u', ln); mm = re.search(r'm=(\d+)', ln)
            a += float(w.group(1)) * float(l.group(1)) * int(mm.group(1))
    return a

def golden(cid):
    c = CFG[cid]; G = {}
    def g(key, value, unit, test, tb, tol, definition, book=''):
        G[key] = dict(value=value, unit=unit, test_id=test, tb=tb, tol=tol, definition=definition, book_ref=book)
    ic = json.load(open(f'{ROOT}/{cid}/sweep_icmr.json'))
    A = load(cid, 'tb_ac_loop'); Aa = load(cid, 'tb_ac_loop_alt'); S = load(cid, 'tb_stb'); O = load(cid, 'tb_op'); CM = load(cid, 'tb_cmrr')
    PS = load(cid, 'tb_psrr'); TR = load(cid, 'tb_tran_slew'); OF = load(cid, 'tb_offset'); PW = load(cid, 'tb_power_area')
    ma, mas, ms, mo, mc, mp, mt, mf, mw = A['meas'], Aa['meas'], S['meas'], O['meas'], CM['meas'], PS['meas'], TR['meas'], OF['meas'], PW['meas']
    pt = 'DC servo point (L=C=1G, vout = vcm)' if c['servo'] else 'balanced point (vid = 0 DC, no servo)'
    pta = 'balanced point (no servo)' if c['servo'] else 'DC servo point (L=C=1G, vout = vcm)'
    g('vcm_golden_v', c['vcm'], 'V', 'icmr', 'sweep_icmr.py', 'n/a', 'ICMR midpoint rounded to 10 mV: (%.2f + %.2f)/2 = %.3f V' % (ic['icmr_low'], ic['icmr_high'], ic['mid']), 'Sedra 9.1.2')
    g('icmr_low_v', ic['icmr_low'], 'V', 'icmr', 'sweep_icmr.py (per-VCM .op)', '+-10 mV', 'lowest VCM (10 mV grid, 0..1.2 V) with every MOSFET Saturation and |Vds|>=|Vdsat| at vid=0', 'Sedra Eq 9.8')
    g('icmr_high_v', ic['icmr_high'], 'V', 'icmr', 'sweep_icmr.py (per-VCM .op)', '+-10 mV', 'highest VCM (10 mV grid) with all devices saturated' + (' (sweep stops at VDD = 1.2 V)' if ic['icmr_high'] >= 1.2 else ''), 'Sedra Eq 13.3')
    fo = json.load(open(f'{ROOT}/{cid}/sweep_follower.json'))
    g('follower_sat_low_v', fo['icmr_low'], 'V', 'tran_slew', 'sweep_icmr.py follower', '+-10 mV', 'lowest Vin (10 mV grid) of the unity follower with every MOSFET saturated (|Vds|>=|Vdsat|); the slew step stays inside [low, high]')
    g('follower_sat_high_v', fo['icmr_high'], 'V', 'tran_slew', 'sweep_icmr.py follower', '+-10 mV', 'highest Vin of the unity follower with every MOSFET saturated')
    g('vout_v', mo['vout_v'], 'V', 'op', 'tb_op.sp', '1 %', 'Vout (balanced inputs at VCM, no servo)')
    g('itail_a', mo['itail_a'], 'A', 'op', 'tb_op.sp', '2 %', 'supply current = tail current')
    g('p_w', mw['p_w'], 'W', 'power_area', 'tb_power_area.sp', '2 %', 'static power VDD*I(VDD)')
    g('gate_area_um2', area(cid), 'um^2', 'power_area', 'dut.inc (netlist-derived, not simulated)', '0 %', 'sum W*L*m over the MOSFETs (W = total width as written; resistors not counted)')
    g('ad_db', ma['ad_db'], 'dB', 'ac_loop', 'tb_ac_loop.sp', '0.5 dB', 'vdb(vout) at 10 Hz, +-0.5 V AC (1 V differential); operating point: ' + pt, 'Sedra Eq 9.111 / ' + AD_REF[cid][1])
    g('ad_v_v', ma['ad_v_v'], 'V/V', 'ac_loop', 'tb_ac_loop.sp', '0.5 dB', 'vm(vout)/vm(vinp,vinn) at 10 Hz')
    g('ad_db_other_point', mas['ad_db'], 'dB', 'ac_loop', 'tb_ac_loop_alt.sp', '0.5 dB', 'the same Ad at the other operating point: ' + pta + ' (finding G2: the two points differ)')
    g('bw3db_hz', ma['bw3db_hz'], 'Hz', 'ac_loop', 'tb_ac_loop.sp', '5 %', 'frequency where vdb(vout)=Ad-3.01 dB')
    g('ugf_hz', ma['ugf_hz'], 'Hz', 'ac_loop', 'tb_ac_loop.sp', '5 %', 'first 0 dB crossing of vdb(vout)')
    g('pm_deg', ms['pm_deg'], 'deg', 'stb', 'tb_stb.sp', '2 deg', '.lstb follower PM (primary); lstb(ph) at the 0 dB crossing; equals the lis phase_margin line (%.3f deg)' % ms['pm_deg_lis'], 'Razavi 12.8.4 / Sedra 11.9.1')
    g('pm_deg_open_loop', ma['pm_deg'], 'deg', 'ac_loop', 'tb_ac_loop.sp', '2 deg', '180 + vp(vout) at the open-loop UGF (beta = 1), ' + pt)
    g('loopgain_follower_db', ms['loopgain_10hz_db'], 'dB', 'stb', 'tb_stb.sp', '0.5 dB', 'follower loop gain at 10 Hz (lstb(db))')
    g('ugf_follower_hz', ms['ugf_hz'], 'Hz', 'stb', 'tb_stb.sp', '5 %', 'follower loop unity-gain frequency')
    for k in ('acm_10hz_db', 'acm_1khz_db', 'acm_1mhz_db'): g(k, mc[k], 'dB', 'cmrr', 'tb_cmrr.sp', '0.5 dB', k.replace('_', ' ') + ': CM gain, AC 1 V on both inputs in phase (twin DUT, ' + pt + ')')
    for k in ('cmrr_10hz_db', 'cmrr_1khz_db', 'cmrr_1mhz_db'): g(k, mc[k], 'dB', 'cmrr', 'tb_cmrr.sp', '0.5 dB', k.replace('_', ' ') + ' = Ad - Acm, same deck', 'Sedra Eq 9.139 / 9.90')
    for k in ('avdd_10hz_db', 'avdd_1khz_db', 'avdd_1mhz_db'): g(k, mp[k], 'dB', 'psrr', 'tb_psrr.sp', '0.5 dB', k.replace('_', ' ') + ': gain from the positive supply (AC 1 on VDD, inputs DC)')
    for k in ('psrr_10hz_db', 'psrr_1khz_db', 'psrr_1mhz_db'): g(k, mp[k], 'dB', 'psrr', 'tb_psrr.sp', '0.5 dB', k.replace('_', ' ') + ' = Ad - Avdd (positive supply)')
    st = c['step']
    g('sr_pos_vus', mt['sr_pos_vus'], 'V/us', 'tran_slew', 'tb_tran_slew.sp', '5 %', 'max dVout/dt (1 fF derivative sensor), follower step %.2f->%.2f V' % tuple(st), 'Sedra 2.8.3')
    g('sr_neg_vus', mt['sr_neg_vus'], 'V/us', 'tran_slew', 'tb_tran_slew.sp', '5 %', 'max |dVout/dt| on the falling edge', 'Sedra 2.8.3')
    g('sr_pos_2080_vus', mt['sr_pos_2080_vus'], 'V/us', 'tran_slew', 'tb_tran_slew.sp', '5 %', '20-80 % of the measured output step / rise time (tMAGE convention F6)')
    g('sr_neg_2080_vus', mt['sr_neg_2080_vus'], 'V/us', 'tran_slew', 'tb_tran_slew.sp', '5 %', '20-80 % of the measured output step / fall time')
    g('ts_rise_s', mt['ts_rise_s'], 's', 'tran_slew', 'tb_tran_slew.sp', '5 %', '1 % (of the output step) settling from the input-edge midpoint, rising')
    g('ts_fall_s', mt['ts_fall_s'], 's', 'tran_slew', 'tb_tran_slew.sp', '5 %', '1 % settling, falling')
    g('vos_follower_v', mf['vos_vcm_mid_v'], 'V', 'offset', 'tb_offset.sp', '2 mV', 'systematic Vos = Vout - Vin of the unity follower at VCM=%.2f V' % c['vcm'], 'Sedra 9.6.1')
    g('vos_follower_vcm_lo_v', mf['vos_vcm_lo_v'], 'V', 'offset', 'tb_offset.sp', '2 mV', 'Vout - Vin of the follower at Vin = %.2f V' % c['off'][0])
    g('vos_follower_vcm_hi_v', mf['vos_vcm_hi_v'], 'V', 'offset', 'tb_offset.sp', '2 mV', 'Vout - Vin of the follower at Vin = %.2f V' % c['off'][1])
    return G

if __name__ == '__main__':
    summary = {}
    for cid in (sys.argv[1:] or list(CFG)):
        rows = bookcheck(cid)
        json.dump(golden(cid), open(f'{ROOT}/{cid}/golden.json', 'w'), indent=1)
        json.dump(rows, open(f'{ROOT}/{cid}/book_check.json', 'w'), indent=1)
        cnt = {}
        for r in rows: cnt[r['verdict']] = cnt.get(r['verdict'], 0) + 1
        summary[cid] = cnt
        print(cid, len(rows), cnt)
        for r in rows:
            if r['verdict'] != 'agree': print('   ', r['verdict'], r['metric'], r['err'], '| pred %.5g sim %.5g' % (r['predicted'], r['simulated']), '|', r['note'][:150])
