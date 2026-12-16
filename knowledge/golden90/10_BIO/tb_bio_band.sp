* 10_BIO bio_band: balanced differential drive (elecp = VREF+0.5 ac, elecn = VREF-0.5 ac, Vid = 1 V ac) so vdb(vout) = differential gain.
* 1 mHz .. 10 MHz sweep. Midband gain at 100 Hz and 1 kHz, HPF corner (-3 dB below the 1 kHz gain, rising) and LPF corner (falling).
* EXPECT_SAT: xb.xota.m1,xb.xota.m2,xb.xota.m3,xb.xota.m4,xb.xota.m5,xb.xota.m6,xb.xota.m7,xb.xota.m8
.option post=2 measdgt=7 abstol=1e-20 gmin=1e-20 reltol=1e-9 vntol=1e-9 itl1=500
.temp 25
.include '../common/saed90_tt12.inc'
.include 'dut.inc'
vdd vdd 0 1.2
vss vss 0 0
vref vref 0 0.4
vep elecp vref 0 ac 0.5
ven elecn vref 0 ac -0.5
ib ibias vss 20u
xb elecp elecn vout vdd vss vref ibias bio
cl vout 0 1p
.op
.ac dec 20 1m 10meg
.meas ac gain_100hz_db find vdb(vout) at=100
.meas ac gain_1khz_db find vdb(vout) at=1k
.meas ac gain_10hz_db find vdb(vout) at=10
.meas ac gain_1hz_db find vdb(vout) at=1
.meas ac fhp_hz when vdb(vout)='gain_1khz_db-3.0103' rise=1
.meas ac flp_hz when vdb(vout)='gain_1khz_db-3.0103' fall=1
.meas ac gain_phase_1khz_deg find vp(vout) at=1k
.end
