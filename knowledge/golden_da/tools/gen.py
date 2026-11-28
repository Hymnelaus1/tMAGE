#!/usr/bin/env python3
"""Generate the tb_*.sp decks of one golden_da class from its config (CFG below)."""
import os, sys, json
TOOLS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(TOOLS)
CFG = json.load(open(os.path.join(TOOLS, 'cfg.json')))

def hdr(c, title, sat, extra=''):
    return (f"* {c['id']} {title}\n* EXPECT_SAT: {sat}\n.option post=2 measdgt=7\n.temp 25\n"
            f".include '../common/saed90_tt12.inc'\n.include 'dut.inc'\nvdd vdd 0 1.2\nvss vss 0 0\n" +
            ''.join(f"{k if k.startswith('v') else 'v'+k} {k} 0 {v}\n" for k, v in c['bias'].items()))

def inst(c, name, vinn, vinp, vout, vdd='vdd'):
    m = {'vinn': vinn, 'vinp': vinp, 'vout': vout, 'vdd': vdd}
    return f"{name} " + ' '.join(m.get(p, p) for p in c['pins']) + f" {c['sub']}\n"

def satlist(c, insts=('xi0',)):
    return ','.join(f"{i}.{d}" for i in insts for d in c['sat'])

def servo(n, vout, vinn, vac):  # DC servo: inductor closes DC loop, capacitor injects the AC drive
    return f"l{n} {vout} {vinn} 1g\nc{n} {vac} {vinn} 1g\n"

def ac_loop(c, sv):
    s = hdr(c, f"ac_loop : {'DC servo (L=C=1G) open loop' if sv else 'balanced open loop (no servo)'}; +0.5/-0.5 V AC => 1 V differential so vdb(vout)=Ad", satlist(c))
    s += f"vcm cm 0 {c['vcm']}\nvinp vinp cm dc 0 ac 0.5\n"
    if sv:
        s += f"vacn vacn cm dc 0 ac -0.5\n" + inst(c, 'xi0', 'vinn', 'vinp', 'vout') + servo('fb', 'vout', 'vinn', 'vacn')
    else:
        s += "vinn vinn cm dc 0 ac -0.5\n" + inst(c, 'xi0', 'vinn', 'vinp', 'vout')
    s += """cl vout 0 1p
.op
.ac dec 20 10 10g
.meas ac ad_db find vdb(vout) at=10
.meas ac ad_v_v find par('vm(vout)/vm(vinp,vinn)') at=10
.meas ac bw3db_hz when vdb(vout)='ad_db-3.0103' cross=1
.meas ac ugf_hz when vdb(vout)=0 cross=1
.meas ac phase_ugf_deg find vp(vout) when vdb(vout)=0 cross=1
.meas ac pm_deg param='180+phase_ugf_deg'
.meas ac gbw_hz param='ad_v_v*bw3db_hz'
.end
"""
    return s

def twin_head(c, what):
    return hdr(c, what, satlist(c, ('xi0', 'xi1')))

def cmrr(c):
    sv = c['servo']
    s = twin_head(c, f"cmrr : xi0 = common-mode drive (AC 1 on both inputs, in phase), xi1 = differential drive (+-0.5) with identical DUT/load; CMRR = Ad - Acm" + (" ; both DUTs closed at DC by the 1G servo" if sv else ""))
    s += f"vcm cm 0 dc {c['vcm']} ac 1\nvinp vinp cm dc 0\n"
    if sv: s += inst(c, 'xi0', 'vinn', 'vinp', 'vout') + servo('fb', 'vout', 'vinn', 'cm')
    else: s += "vinn vinn cm dc 0\n" + inst(c, 'xi0', 'vinn', 'vinp', 'vout')
    s += f"cl vout 0 1p\nvcm2 cm2 0 {c['vcm']}\nvinp2 vinp2 cm2 dc 0 ac 0.5\n"
    if sv: s += "vacn2 vacn2 cm2 dc 0 ac -0.5\n" + inst(c, 'xi1', 'vinn2', 'vinp2', 'vout2') + servo('fb2', 'vout2', 'vinn2', 'vacn2')
    else: s += "vinn2 vinn2 cm2 dc 0 ac -0.5\n" + inst(c, 'xi1', 'vinn2', 'vinp2', 'vout2')
    s += """cl2 vout2 0 1p
.op
.ac dec 20 10 1g
.meas ac ad_db find vdb(vout2) at=10
.meas ac acm_10hz_db find vdb(vout) at=10
.meas ac acm_1khz_db find vdb(vout) at=1k
.meas ac acm_1mhz_db find vdb(vout) at=1meg
.meas ac ad_1khz_db find vdb(vout2) at=1k
.meas ac ad_1mhz_db find vdb(vout2) at=1meg
.meas ac cmrr_10hz_db param='ad_db-acm_10hz_db'
.meas ac cmrr_1khz_db param='ad_1khz_db-acm_1khz_db'
.meas ac cmrr_1mhz_db param='ad_1mhz_db-acm_1mhz_db'
.end
"""
    return s

def psrr(c):
    sv = c['servo']
    s = twin_head(c, "psrr : xi0 supply carries AC 1 (inputs at DC VCM), xi1 on a quiet supply is differentially driven for Ad; PSRR = Ad - Avdd" + (" ; both DUTs closed at DC by the 1G servo" if sv else ""))
    s += f"vcm cm 0 {c['vcm']}\nvinp vinp cm dc 0\nvddn vddn 0 dc 1.2 ac 1\n"
    if sv: s += inst(c, 'xi0', 'vinn', 'vinp', 'vout', 'vddn') + servo('fb', 'vout', 'vinn', 'cm')
    else: s += "vinn vinn cm dc 0\n" + inst(c, 'xi0', 'vinn', 'vinp', 'vout', 'vddn')
    s += f"cl vout 0 1p\nvcm2 cm2 0 {c['vcm']}\nvinp2 vinp2 cm2 dc 0 ac 0.5\n"
    if sv: s += "vacn2 vacn2 cm2 dc 0 ac -0.5\n" + inst(c, 'xi1', 'vinn2', 'vinp2', 'vout2') + servo('fb2', 'vout2', 'vinn2', 'vacn2')
    else: s += "vinn2 vinn2 cm2 dc 0 ac -0.5\n" + inst(c, 'xi1', 'vinn2', 'vinp2', 'vout2')
    s += """cl2 vout2 0 1p
.op
.ac dec 20 10 1g
.meas ac ad_db find vdb(vout2) at=10
.meas ac avdd_10hz_db find vdb(vout) at=10
.meas ac avdd_1khz_db find vdb(vout) at=1k
.meas ac avdd_1mhz_db find vdb(vout) at=1meg
.meas ac ad_1khz_db find vdb(vout2) at=1k
.meas ac ad_1mhz_db find vdb(vout2) at=1meg
.meas ac psrr_10hz_db param='ad_db-avdd_10hz_db'
.meas ac psrr_1khz_db param='ad_1khz_db-avdd_1khz_db'
.meas ac psrr_1mhz_db param='ad_1mhz_db-avdd_1mhz_db'
.end
"""
    return s

def tran(c):
    lo, hi = c['step']; d = hi - lo
    f = lambda x: f"{x:.4f}".rstrip('0').rstrip('.')
    s = hdr(c, f"tran_slew : unity-gain follower (vout -> vinn), {f(lo)} -> {f(hi)} -> {f(lo)} V step inside ICMR, CL = 1 pF", 'none')
    s += f"vin vinp 0 pulse {f(lo)} {f(hi)} 20n 100p 100p 150n 400n\n" + inst(c, 'xi0', 'vout', 'vinp', 'vout')
    s += f"""cl vout 0 1p
* 1 fF derivative sensor: i(vder) = 1f * dVout/dt  (0.1 % of CL, negligible)
cder vout dsn 1e-15
vder dsn 0 0
.op
.tran 5p 350n
* primary (Sedra 2.8.3 / Razavi): max |dVout/dt| during slewing
.meas tran sr_pos_raw max par('i(vder)/1e-15') from=20n to=100n
.meas tran sr_pos_vus param='sr_pos_raw*1e-6'
.meas tran sr_neg_raw min par('i(vder)/1e-15') from=170n to=250n
.meas tran sr_neg_vus param='abs(sr_neg_raw)*1e-6'
* tMAGE convention (F6): 20-80 % of the output step; the levels come from the measured plateaus
* (the follower of a low-gain DA does not reach Vin, so fixed levels would never be crossed)
.meas tran vlo_v find v(vout) at=15n
.meas tran vfin_rise_v find v(vout) at=160n
.meas tran vfin_fall_v find v(vout) at=340n
.meas tran vstep_v param='vfin_rise_v-vlo_v'
.meas tran t_r2080_s trig v(vout) val='vlo_v+0.2*vstep_v' rise=1 targ v(vout) val='vlo_v+0.8*vstep_v' rise=1
.meas tran sr_pos_2080_vus param='0.6*vstep_v/t_r2080_s*1e-6'
.meas tran t_f2080_s trig v(vout) val='vlo_v+0.8*vstep_v' fall=1 targ v(vout) val='vlo_v+0.2*vstep_v' fall=1
.meas tran sr_neg_2080_vus param='0.6*vstep_v/t_f2080_s*1e-6'
* 1 % of the output step settling (measured from the input edge)
.meas tran ts_rise_s trig v(vinp) val={f(lo+.5*d)} rise=1 targ v(vout) val='vfin_rise_v-0.01*vstep_v' rise=1
.meas tran ts_fall_s trig v(vinp) val={f(lo+.5*d)} fall=1 targ v(vout) val='vfin_fall_v+0.01*vstep_v' fall=1
.meas tran itail_rise_a max par('abs(i(vss))') from=20n to=100n
.meas tran itail_fall_a max par('abs(i(vss))') from=170n to=250n
.meas tran itail_idle_a find par('abs(i(vss))') at=15n
.meas tran vos_rise_v param='vfin_rise_v-{f(hi)}'
.meas tran vos_fall_v param='vfin_fall_v-{f(lo)}'
.end
"""
    return s

def offset(c):
    v = c['vcm']
    s = hdr(c, "offset : unity-gain follower DC, systematic Vos = Vout - Vin (no mismatch in the nominal model)", satlist(c))
    s += f"vin vinp 0 dc {v}\n" + inst(c, 'xi0', 'vout', 'vinp', 'vout')
    s += f"""cl vout 0 1p
.op
.dc vin {v-0.25:.2f} {v+0.25:.2f} 0.01
.meas dc vos_vcm_mid_v find par('v(vout)-v(vinp)') at={v}
.meas dc vos_vcm_lo_v find par('v(vout)-v(vinp)') at={c['off'][0]}
.meas dc vos_vcm_hi_v find par('v(vout)-v(vinp)') at={c['off'][1]}
.end
"""
    return s

def op(c):
    s = hdr(c, f"op : golden bias point VCM={c['vcm']} V (ICMR midpoint), CL=1p, inputs at VCM (balanced, vid=0)", satlist(c))
    s += f"vcm cm 0 {c['vcm']}\nvinp vinp cm dc 0\nvinn vinn cm dc 0\n" + inst(c, 'xi0', 'vinn', 'vinp', 'vout')
    s += f"""cl vout 0 1p
.op
.dc vcm {c['vcm']} {c['vcm']} 0.1
.meas dc vout_v find v(vout) at={c['vcm']}
.meas dc itail_a find par('abs(i(vdd))') at={c['vcm']}
.meas dc p_w find par('abs(v(vdd)*i(vdd))') at={c['vcm']}
.end
"""
    return s

def power(c):
    s = hdr(c, "power_area : static power at golden bias (area is derived from dut.inc, see golden.json)", satlist(c))
    s += f"vcm cm 0 {c['vcm']}\nvinp vinp cm dc 0\nvinn vinn cm dc 0\n" + inst(c, 'xi0', 'vinn', 'vinp', 'vout')
    s += f"""cl vout 0 1p
.op
.dc vcm {c['vcm']} {c['vcm']} 0.1
.meas dc idd_a find par('abs(i(vdd))') at={c['vcm']}
.meas dc p_w find par('abs(v(vdd)*i(vdd))') at={c['vcm']}
.end
"""
    return s

def stb(c):
    s = hdr(c, "stb : unity-gain follower stability with .lstb (loop broken at vout->vinn by probe source)\n* NOTE: .lstb reports lstb(ph) at the unity-gain freq = phase margin directly (cross-checked against the lis phase_margin line)", satlist(c))
    s += f"vcm vinp 0 dc {c['vcm']}\nvprobe vfb vout dc 0 ac 1\n" + inst(c, 'xi0', 'vfb', 'vinp', 'vout')
    s += """cl vout 0 1p
.op
.ac dec 20 10 10g
.lstb mode=single vsource=vprobe
.probe ac lstb(db) lstb(ph)
.meas ac loopgain_10hz_db find par('lstb(db)') at=10
.meas ac ugf_hz when par('lstb(db)')=0 cross=1
.meas ac pm_deg find par('lstb(ph)') when par('lstb(db)')=0 cross=1
.meas lstb pm_deg_lis phase_margin
.end
"""
    return s

def icmr(c):
    s = hdr(c, "icmr : Ad vs VCM (10 mV steps, balanced open loop, vid = 0 DC). Saturation-region ICMR comes from sweep_icmr.py (per-VCM .op)", 'none')
    s += f".param vcmp={c['vcm']}\nvcm cm 0 vcmp\nvinp vinp cm dc 0 ac 0.5\nvinn vinn cm dc 0 ac -0.5\n" + inst(c, 'xi0', 'vinn', 'vinp', 'vout')
    s += """cl vout 0 1p
.ac dec 1 10 10 sweep vcmp 0.0 1.2 0.01
.meas ac ad_db find vdb(vout) at=10
.end
"""
    return s

def icmr_op(c, vlist):
    """one deck, one .op per VCM via .alter (used by sweep_icmr.py)"""
    s = hdr(c, "icmr_op : per-VCM .op via .alter", satlist(c))
    s += f".param vcmp={vlist[0]}\nvcm cm 0 vcmp\nvinp vinp cm dc 0\nvinn vinn cm dc 0\n" + inst(c, 'xi0', 'vinn', 'vinp', 'vout')
    s += "cl vout 0 1p\n.op\n"
    for v in vlist[1:]:
        s += f".alter\n.param vcmp={v}\n"
    s += ".end\n"
    return s

def follower_op(c, vlist):
    s = hdr(c, "follower_op : per-VIN .op of the unity follower via .alter", satlist(c))
    s += f".param vinp_v={vlist[0]}\nvin vinp 0 vinp_v\n" + inst(c, 'xi0', 'vout', 'vinp', 'vout')
    s += "cl vout 0 1p\n.op\n"
    for v in vlist[1:]: s += f".alter\n.param vinp_v={v}\n"
    return s + ".end\n"

BUILD = {'tb_ac_loop': lambda c: ac_loop(c, c['servo']), 'tb_ac_loop_alt': lambda c: ac_loop(c, not c['servo']),
         'tb_cmrr': cmrr, 'tb_psrr': psrr, 'tb_tran_slew': tran, 'tb_offset': offset, 'tb_op': op,
         'tb_power_area': power, 'tb_icmr': icmr}
if __name__ == '__main__':
    for cid in sys.argv[1:] or CFG:
        c = dict(CFG[cid]); c['id'] = cid
        for n, f in BUILD.items():
            open(os.path.join(ROOT, cid, n + '.sp'), 'w').write(f(c))
        if c.get('stb', True):
            open(os.path.join(ROOT, cid, 'tb_stb.sp'), 'w').write(stb(c))
