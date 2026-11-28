* 10_BIO gate_leak (finding F9): DC current into the gate of the frozen TSO input m2 (unity-gain follower, vin swept 0.1..0.8 V).
* i(vin) > 0 = current injected by the OTA gate INTO the source node, i.e. into a floating input node (it charges a TOhm node upward).
* Used to size the ideal leakage compensation (ileak=2.18 pA) and to estimate the leakage conductance G = -dI/dV at Vcm = 0.4 V.
* EXPECT_SAT: xota.m1,xota.m2,xota.m3,xota.m4,xota.m5,xota.m6,xota.m7,xota.m8
.option post=2 measdgt=7 abstol=1e-20 gmin=1e-20 reltol=1e-9 vntol=1e-9 itl1=500
.temp 25
.include '../common/saed90_tt12.inc'
.include '../03_TSO/dut.inc'
vdd vdd 0 1.2
vss vss 0 0
vin vin 0 0.4
ib ibias vss 20u
xota vin vout vout vdd vss ibias tso
cl vout 0 1p
.op
.dc vin 0.1 0.8 0.05
.meas dc ileak_040_a find i(vin) at=0.4
.meas dc ileak_035_a find i(vin) at=0.35
.meas dc ileak_045_a find i(vin) at=0.45
.meas dc ileak_010_a find i(vin) at=0.1
.meas dc ileak_070_a find i(vin) at=0.7
.meas dc gleak_s param='(ileak_035_a-ileak_045_a)/0.1'
.end
