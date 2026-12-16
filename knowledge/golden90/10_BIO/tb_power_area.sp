* 10_BIO power_area: quiescent supply current / power at VREF=0.4 V; gate area of active devices from netlist (caps listed separately).
* EXPECT_SAT: xb.xota.m1,xb.xota.m2,xb.xota.m3,xb.xota.m4,xb.xota.m5,xb.xota.m6,xb.xota.m7,xb.xota.m8
.option post=2 measdgt=7 abstol=1e-20 gmin=1e-20 reltol=1e-9 vntol=1e-9 itl1=500
.temp 25
.include '../common/saed90_tt12.inc'
.include 'dut.inc'
vdd vdd 0 1.2
vss vss 0 0
vref vref 0 0.4
vep elecp 0 0.4
ven elecn 0 0.4
ib ibias vss 20u
xb elecp elecn vout vdd vss vref ibias bio
cl vout 0 1p
.op
.dc vref 0.4 0.4 0.1
.meas dc itot_a find par('-i(vdd)') at=0.4
.meas dc ptot_w find par('-i(vdd)*1.2') at=0.4
* gate area (um^2): TSO 56 + pseudo-resistors 2 x 4 devices x (0.12 x 15) = 14.4 ; capacitors: C1 2x20 pF + C2 2x0.2 pF (ideal, not in area)
.param gate_area_um2=70.4
.meas dc area_um2 param='gate_area_um2'
.end
