* 03_TSO dc_transfer: ICMR from unity-gain follower DC sweep of vin (0..1.2 V). Output = vin so the
* input-range limit is measured with the output moving too; the output swing is measured separately in tb_dc_swing.
* ICMR = input range where follower |vout-vin| <= tol (100 uV, i.e. effective gain error 100uV/0.4V ~ 0.03 %).
* EXPECT_SAT: none
.option post=2 measdgt=7
.temp 25
.include '../common/saed90_tt12.inc'
.include 'dut.inc'
vdd vdd 0 1.2
vss vss 0 0
vin vin 0 0.4
ib ibias vss 20u
xf vin vo vo vdd vss ibias tso
clf vo 0 1p
.dc vin 0 1.2 0.005
.meas dc vos_at_vcm_v find par('v(vo)-v(vin)') at=0.4
.meas dc icmr_lo_v when par('v(vo)-v(vin)')=100u fall=1
.meas dc icmr_hi_v when par('v(vo)-v(vin)')=100u rise=1
* tail device m5 leaves saturation when Vsd5 = Vdsat5 (0.1733 V from tb_op)
.meas dc icmr_hi_m5sat_v when par('v(vdd)-v(xf.tail)')=0.1733 cross=1
* m1 leaves saturation when Vsd1 = Vdsat1 (0.1371 V from tb_op)
.meas dc icmr_lo_m1sat_v when par('v(xf.tail)-v(xf.d1)')=0.1371 rise=1
.end
