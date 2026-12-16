* 01_DA noise : input-referred (to vinp = differential input since vout=Ad*(vinp-vinn)), VCM=0.9
* EXPECT_SAT: xi0.m2,xi0.m0,xi0.m6,xi0.m4,xi0.m5
.option post=2 measdgt=7
.temp 25
.include '../common/saed90_tt12.inc'
.include 'dut.inc'
vdd vdd 0 1.2
vss vss 0 0
vbias vbias 0 0.5
vcm cm 0 0.9
vinp vinp cm dc 0 ac 1
vinn vinn cm dc 0
xi0 vbias vdd vinn vinp vout vss diffamp_basic
cl vout 0 1p
.op
.ac dec 20 1 1g
.noise v(vout) vinp 1
.meas ac vn_in_1khz_v_rthz find inoise at=1k
.meas ac vn_in_100khz_v_rthz find inoise at=100k
.meas ac vn_in_10mhz_v_rthz find inoise at=10meg
.meas ac vn_out_1khz_v_rthz find onoise at=1k
.meas ac vn_sq_int_v2 integ par('inoise*inoise') from=1 to=100k
.meas ac vn_int_1_100khz_vrms param='sqrt(vn_sq_int_v2)'

.end
