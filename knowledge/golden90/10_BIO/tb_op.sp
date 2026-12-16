* 10_BIO op: both electrodes at VREF=0.4 V (DC), ideal Ibias 20 uA, CL 1 pF. All 8 OTA devices must be saturated.
* The pseudo-resistor devices (xb.xrp.*, xb.xrn.*) are intentionally in subthreshold (Vgs ~ 0, TOhm).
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
.meas dc vout_v find v(vout) at=0.4
.meas dc vninn_v find v(xb.ninn) at=0.4
.meas dc vninp_v find v(xb.ninp) at=0.4
.meas dc itot_a find par('-i(vdd)') at=0.4
.end
