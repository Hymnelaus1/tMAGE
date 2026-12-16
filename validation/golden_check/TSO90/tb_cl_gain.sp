* 03_TSO cl_gain: non-inverting gain-of-2 amplifier, Rf=Rg=20k (Rg to ground). VCM=0.4 -> Vout DC = 0.8 V.
* Ideal gain 1+Rf/Rg = 2 (6.0206 dB). Gain error = 1/(1+A*beta) with beta=0.5. Closed-loop BW ~ GBW/2.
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
rf vout vinn 20k
rg vinn 0 20k
cl vout 0 1p
.op
.ac dec 40 1 10g
.meas ac gain_lf_db find vdb(vout) at=1k
.meas ac gain_err_db param='gain_lf_db-6.0205999'
.meas ac bw3db_hz when vdb(vout)='gain_lf_db-3.0103' fall=1
.meas ac peaking_db max vdb(vout)
.meas ac ugf_hz when vdb(vout)=0 fall=1
.meas ac phase_ugf_deg find vp(vout) when vdb(vout)=0 fall=1
.end
