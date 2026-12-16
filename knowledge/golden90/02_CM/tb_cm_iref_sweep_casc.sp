* 02_CM cm_iref_sweep (cm_cascode): Iref 2 -> 100 uA. xi0: Vout tracks the diode node (ideal VCVS, isolates pure mismatch); xi1: Vout fixed at 1.0 V (adds lambda error)
* EXPECT_SAT: none
.option post=2 measdgt=7
.temp 25
.include '../common/saed90_tt12.inc'
.include 'dut.inc'
.param iin=20u
iref 0 din dc iin
iref2 0 din2 dc iin
vo vo 0 dc 0
eo vtrk 0 din 0 1
vt vtrk vo2 dc 0
xi0 din vo2 0 cm_cascode
vo2src vo2x 0 dc 1.0
xi1 din2 vo2x 0 cm_cascode
.op
.dc iin 2u 100u 2u
.meas dc ratio_trk_20u_v_v find par('i(vt)/iin') at=20u
.meas dc ratio_trk_2u_v_v find par('i(vt)/iin') at=2u
.meas dc ratio_trk_100u_v_v find par('i(vt)/iin') at=100u
.meas dc ratio_fix_20u_v_v find par('-i(vo2src)/iin') at=20u
.meas dc ratio_fix_2u_v_v find par('-i(vo2src)/iin') at=2u
.meas dc ratio_fix_100u_v_v find par('-i(vo2src)/iin') at=100u
.meas dc err_trk_max_ppm max par('abs(i(vt)/iin-1)*1e6')
.meas dc err_fix_max_ppm max par('abs(-i(vo2src)/iin-1)*1e6')
.end
