* 10_BIO noise: input-referred to the DIFFERENTIAL input (elecp = VREF+0.5*vid, elecn = VREF-0.5*vid, vid ac 1 -> inoise is per volt of Vid).
* Spot at 10 Hz / 100 Hz / 1 kHz / 10 kHz, integrated 1 Hz-10 kHz (Vrms), NEF (Steyaert/Sansen 1987, Harrison 2003) =
*   Vrms_in * sqrt( 2*Itot / (pi * UT * 4kT * BW) ),  UT = kT/q, BW = 10 kHz - 1 Hz. Itot = total supply current (incl. Ibias).
* NOTE: HSPICE has no '.meas noise'; inoise is read with '.meas ac ... par(inoise)'.
* EXPECT_SAT: xb.xota.m1,xb.xota.m2,xb.xota.m3,xb.xota.m4,xb.xota.m5,xb.xota.m6,xb.xota.m7,xb.xota.m8
.option post=2 measdgt=7 abstol=1e-20 gmin=1e-20 reltol=1e-9 vntol=1e-9 itl1=500
.temp 25
.include '../common/saed90_tt12.inc'
.include 'dut.inc'
vdd vdd 0 1.2
vss vss 0 0
vref vref 0 0.4
vid vid 0 0 ac 1
ep elecp vref vid 0 0.5
en elecn vref vid 0 -0.5
ib ibias vss 20u
xb elecp elecn vout vdd vss vref ibias bio
cl vout 0 1p
.op
.dc vref 0.4 0.4 0.1
.ac dec 20 1 1meg
.noise v(vout) vid 10
.meas dc itot_a find par('-i(vdd)') at=0.4
.meas ac vn_in_10hz_v_rthz find par('inoise') at=10
.meas ac vn_in_100hz_v_rthz find par('inoise') at=100
.meas ac vn_in_1khz_v_rthz find par('inoise') at=1k
.meas ac vn_in_10khz_v_rthz find par('inoise') at=10k
.meas ac vint2_v2 integ par('inoise*inoise') from=1 to=10k
.meas ac vn_in_int_vrms param='sqrt(vint2_v2)'
.param kt=4.1158e-21 ut=0.025852 bw=9999
.meas ac nef param='vn_in_int_vrms*sqrt(2*itot_a/(3.14159265*ut*4*kt*bw))'
.end
