* 03_TSO power_area: quiescent supply current / power at VCM=0.4 (follower), gate area from instance W*L.
* Total supply current includes Ibias (it flows VDD -> m8 -> ibias source). Area = sum(W*L) of m1..m8 as written.
* EXPECT_SAT: xota.m1,xota.m2,xota.m3,xota.m4,xota.m5,xota.m6,xota.m7,xota.m8
.option post=2 measdgt=7
.temp 25
.include '../common/saed90_tt12.inc'
.include 'dut.inc'
vdd vdd 0 1.2
vss vss 0 0
vin vin 0 0.4
ib ibias vss 20u
xota vin vout vout vdd vss ibias tso
cl vout 0 1p
.op
.dc vin 0.4 0.4 0.1
.meas dc itot_a find par('-i(vdd)') at=0.4
.meas dc ptot_w find par('-i(vdd)*1.2') at=0.4
* gate area (um^2): m8 8x0.5 + m5 16x0.5 + m7 32x0.5 + m1,m2 16x0.5 each + m3,m4 4x0.5 each + m6 16x0.5 = 4+8+16+8+8+2+2+8
.param gate_area_um2=56
.meas dc area_um2 param='gate_area_um2'
.end
