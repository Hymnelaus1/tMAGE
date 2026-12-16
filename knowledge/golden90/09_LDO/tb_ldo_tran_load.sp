* 09_LDO ldo_tran_load : ILOAD 0.1 mA <-> 5 mA, 1 us edges, VIN = 1.2 V
* NOTE: response is monotone (no dynamic under/overshoot beyond the DC load-regulation step); settling = time to enter +-1 mV (0.1 %) of the final value, measured from the end of the 1 us edge
* EXPECT_SAT: none
.option post=2 measdgt=7
.temp 25
.include '../common/saed90_tt12.inc'
.include 'dut.inc'
vin vin 0 1.2
vbias vbias 0 0.5
vref vref 0 0.75
xl vin 0 vbias vref vout ldo_pmos
iload vout 0 pwl(0 0.1m 100u 0.1m 101u 5m 300u 5m 301u 0.1m 600u 0.1m)
.tran 0.1u 600u
.meas tran v_lo_pre_v find v(vout) at=99u
.meas tran v_hi_v find v(vout) at=299u
.meas tran v_lo_post_v find v(vout) at=599u
.meas tran vmin_v min v(vout) from=100u to=300u
.meas tran vmax_v max v(vout) from=300u to=600u
.meas tran undershoot_mv param='(v_hi_v-vmin_v)*1e3'
.meas tran undershoot_vs_pre_mv param='(v_lo_pre_v-vmin_v)*1e3'
.meas tran overshoot_mv param='(vmax_v-v_lo_post_v)*1e3'
.meas tran t_us_s when v(vout)='v_hi_v+0.001' cross=last from=100u to=300u
.meas tran t_settle_up_s param='t_us_s-101u'
.meas tran t_os_s when v(vout)='v_lo_post_v-0.001' cross=last from=300u to=600u
.meas tran t_settle_dn_s param='t_os_s-301u'
.end
