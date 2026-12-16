* 03_TSO noise: open-loop (DC servo) copy, .noise v(vout) vin; inoise = input-referred (to vinp, gain Ad).
* NOTE: HSPICE has no '.meas noise'; the noise variables inoise/onoise are measured with '.meas ac ... par('inoise')'.
* Spot at 1 kHz and 10 kHz, integrated 1 Hz-100 kHz: sqrt( integral inoise^2 df ).
* EXPECT_SAT: xota.m1,xota.m2,xota.m3,xota.m4,xota.m5,xota.m6,xota.m7,xota.m8
.option post=2 measdgt=7
.temp 25
.include '../common/saed90_tt12.inc'
.include 'dut.inc'
vdd vdd 0 1.2
vss vss 0 0
vin vinp 0 0.4 ac 1
ib ibias vss 20u
xota vinp vinn vout vdd vss ibias tso
lfb vout vinn 1meg
cfb vinn 0 1meg
cl vout 0 1p
.op
.ac dec 20 1 1meg
.noise v(vout) vin 10
.meas ac vn_in_1hz_v_rthz find par('inoise') at=1
.meas ac vn_in_100hz_v_rthz find par('inoise') at=100
.meas ac vn_in_1khz_v_rthz find par('inoise') at=1k
.meas ac vn_in_10khz_v_rthz find par('inoise') at=10k
.meas ac vn_in_100khz_v_rthz find par('inoise') at=100k
.meas ac vint2_v2 integ par('inoise*inoise') from=1 to=100k
.meas ac vn_in_int_vrms param='sqrt(vint2_v2)'
.meas ac vint2_1_10k integ par('inoise*inoise') from=1 to=10k
.meas ac vn_in_int_10k_vrms param='sqrt(vint2_1_10k)'
.end
