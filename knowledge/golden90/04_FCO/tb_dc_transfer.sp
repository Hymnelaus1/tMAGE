* 04_FCO dc_transfer: (A) unity follower sweep -> input common-mode range (ICMR) as tracking range,
*                     (B) inverting gain -1 with inputs pinned at VCM (ICMR NOT involved) -> output swing
* EXPECT_SAT: none
* (C) xc: input common-mode range (ICMR) with the output held at 0.6 V (follower range in (A) is limited by the output swing).
* icmr_sat_lo/hi: input common mode at which Q11 (lower) / Q1 (upper) leave saturation (lv10 = Vdsat); this is the book (Sedra Eq 13.50-13.52) definition.
* (A) xf: vinp = vsw, vinn = vout.  err_f = vout - vsw.   ICMR = range with |err_f| < 5 mV (offset-corrected).
* (B) xi: vinp = 0.75 V, vinn driven through R1=100k from vsw, feedback Rf=100k to vout: vout = 0.75 - (vsw - 0.75)
*     (5 mV tolerance after removing the mid-range offset).  Output swing = range of vout inside this tolerance.
.option post=2 measdgt=7 nomod
.temp 25
.include '../common/saed90_tt12.inc'
.include 'dut.inc'
vdd vdd 0 1.2
vsw vsw 0 0.75
* (A) follower
xf vdd 0 vof vsw vof fco_sedra
clf vof 0 1p
* (B) inverting amplifier, gain -1 (ideal resistors, 100 kOhm)
vcm vcm 0 0.75
xi vdd 0 vn vcm voi fco_sedra
r1 vsw vn 2meg
rf vn voi 2meg
cli voi 0 1p
* (C) true ICMR: inverting amp whose output is held at 0.6 V while the input common mode vc = vsw is swept:
*     vsc = 2*vsw - 0.6  ->  vn = (vsc + vo)/2 = vsw (virtual short), ideal vo = 0.6 V for every vc
xc vdd 0 vnc vsw voc fco_sedra
esc vsc 0 vol='2*v(vsw)-0.6'
r3 vsc vnc 2meg
r4 vnc voc 2meg
clc voc 0 1p
.dc vsw 0 1.8 0.005
.meas dc vof_mid_v find v(vof) at=0.75
.meas dc voi_mid_v find v(voi) at=0.75
.meas dc idd_mid_a find i(vdd) at=0.75
* error nodes: ef = follower tracking error, ei = inverting-amp error (ideal vout = 1.5 - vsw)
ef ef 0 vol='v(vof)-v(vsw)'
ei ei 0 vol='v(voi)-(1.5-v(vsw))'
ec ec 0 vol='v(voc)-0.6'
* ICMR: follower tracking error within +/-5 mV (raw, mid-range offsets are 0.14 mV and 1.0 mV, see vof_mid_v, voi_mid_v);  swing: inverting-amp error within +/-5 mV
.meas dc icmr_lo_v when v(ef)=0.005 fall=1
.meas dc icmr_hi_v when v(ef)=-0.005 cross=1
.meas dc vsw_at_vomax_v when v(ei)=-0.005 rise=1
.meas dc vsw_at_vomin_v when v(ei)=0.005 rise=last
.meas dc icmr_c_lo_v when v(ec)=-0.005 rise=1
.meas dc icmr_c_hi_v when v(ec)=0.005 rise=1
.meas dc icmr_sat_lo_v when par('v(xc.ns)-lv10(xc.mq11)')=0 rise=1
.meas dc icmr_sat_hi_v when par('v(xc.n1)-v(xc.ns)-lv10(xc.mq1)')=0 fall=1
.meas dc vo_max_v find v(voi) when v(vsw)=vsw_at_vomax_v
.meas dc vo_min_v find v(voi) when v(vsw)=vsw_at_vomin_v
.end
