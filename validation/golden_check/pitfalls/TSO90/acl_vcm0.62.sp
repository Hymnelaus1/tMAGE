* 03_TSO ac_loop: open-loop gain via DC servo (L=1MH from vout to vinn, C=1MF from vinn to ground); AC drives vinp
* NOTE: 1 kH / 1 kF servo is NOT large enough in HSPICE ac (A(1Hz) read 59.7 dB vs 85.9 dB true); 1 MH / 1 MF converges.
* EXPECT_SAT: xota.m1,xota.m2,xota.m3,xota.m4,xota.m5,xota.m6,xota.m7,xota.m8
.option post=2 measdgt=7
.temp 25
.include '../common/saed90_tt12.inc'
.include 'dut.inc'
.param vcm=0.62
vdd vdd 0 1.2
vss vss 0 0
vin vinp 0 'vcm' ac 1
ib ibias vss 20u
xota vinp vinn vout vdd vss ibias tso
lfb vout vinn 1meg
cfb vinn 0 1meg
cl vout 0 1p
.op
.ac dec 40 1 10g
.meas ac a0_db find vdb(vout) at=10
.meas ac ugf_hz when vdb(vout)=0 fall=1
.meas ac bw3db_hz when vdb(vout)='a0_db-3.0103' fall=1
.meas ac phase_ugf_deg find vp(vout) when vdb(vout)=0 fall=1
.meas ac pm_deg param='180+phase_ugf_deg'
.meas ac phase_dc_deg find vp(vout) at=10
.end
