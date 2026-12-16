.option post=2 measdgt=7 nomod
.temp 25
.include '/home/hym/tmagev3/knowledge/golden90/common/saed90_tt12.inc'
.include 'dut.inc'
vdd vdd 0 1.2
vb1 vcm1 0 0.58
vb2 vcm2 0 0.64
vinp vinp 0 dc 0.72 ac 1
lfb vout nx 1g
cfb nx 0 1g
xota vinp nx vout vdd 0 vcm1 vcm2 fcpml_90
cl vout 0 1p
.op
.ac dec 20 0.1 10g
.meas ac a0_db find vdb(vout) at=1
.meas ac bw3db_hz when vdb(vout)='a0_db-3' fall=1
.meas ac ugf_hz when vdb(vout)=0 fall=1
.meas ac ph_ugf_deg find vp(vout) at=ugf_hz
.meas ac pm_deg param='180+ph_ugf_deg'
.end
