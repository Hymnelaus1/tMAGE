* 06_LNA op: DC operating point (RF ports at 0 V DC through the DC-block caps), M1/M2/M3 saturated
* EXPECT_SAT: xlna.m1,xlna.m2,xlna.m3
.option post=2 measdgt=7 nomod
.temp 25
.include '../common/saed90_tt12.inc'
.include 'dut.inc'
vdd vdd 0 1.2
rs rfin 0 50
rl rfout 0 50
xlna vdd 0 rfin rfout lna_cs_casc
.op
.dc vdd 1.2 1.2 0.1
.meas dc vg1_v find v(xlna.g1) at=1.2
.meas dc vd1_v find v(xlna.d1) at=1.2
.meas dc vout_dc_v find v(xlna.vo) at=1.2
.end
