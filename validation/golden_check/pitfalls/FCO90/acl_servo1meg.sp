* 04_FCO ac_loop: open-loop gain / BW / GBW(UGF) / PM from open-loop phase (Sedra Fig 13.11, Eq 13.67-13.69)
* EXPECT_SAT: xota.mq1,xota.mq2,xota.mq3,xota.mq4,xota.mq5,xota.mq6,xota.mq7,xota.mq8,xota.mq9,xota.mq10,xota.mq11
* DC servo: L=1 GH from vout to a node nx, C=1 GF from nx to ground. DC = unity-gain follower (sets output DC =
* VCM without offset-induced saturation); AC = open loop (nx is ac ground, vout floats). vinn = nx.
.option post=2 measdgt=7 nomod
.temp 25
.include '../common/saed90_tt12.inc'
.include 'dut.inc'
vdd vdd 0 1.2
vinp vinp 0 dc 0.75 ac 1
lfb vout nx 1meg
cfb nx 0 1meg
xota vdd 0 nx vinp vout fco_sedra
cl vout 0 1p
.op
.ac dec 20 0.1 10g
.meas ac a0_db find vdb(vout) at=1
.meas ac bw3db_hz when vdb(vout)='a0_db-3' fall=1
.meas ac ugf_hz when vdb(vout)=0 fall=1
.meas ac ph_ugf_deg find vp(vout) at=ugf_hz
.meas ac pm_deg param='180+ph_ugf_deg'
.end
