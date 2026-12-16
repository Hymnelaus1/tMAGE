* 
.option post=2 measdgt=7
.temp 25
.include '/home/hym/tmagev3/knowledge/golden90/common/saed90_tt12.inc'
.include '/home/hym/tmagev3/circuits/da130/wide_amp_fdiff_90.inc'
vdd1 vdd1 0 dc 1.2 ac 0
vss1 vss1 0 dc 0 ac 0
vp1 vinp1 0 dc 0.34 ac 0.5
vs1 s1 0 dc 0.34
vn1 vinn1 s1 dc 0 ac -0.5
x1 vinp1 vinn1 vout1 vdd1 vss1 wide_amp_fdiff_90
cl1 vout1 0 1e-12
vdd2 vdd2 0 dc 1.2 ac 0
vss2 vss2 0 dc 0 ac 0
vp2 vinp2 0 dc 0.34 ac 1
vs2 s2 0 dc 0.34
vn2 vinn2 s2 dc 0 ac 1
x2 vinp2 vinn2 vout2 vdd2 vss2 wide_amp_fdiff_90
cl2 vout2 0 1e-12
vdd3 vdd3 0 dc 1.2 ac 1
vss3 vss3 0 dc 0 ac 0
vp3 vinp3 0 dc 0.34 ac 0
vs3 s3 0 dc 0.34
vn3 vinn3 s3 dc 0 ac 0
x3 vinp3 vinn3 vout3 vdd3 vss3 wide_amp_fdiff_90
cl3 vout3 0 1e-12
vdd4 vdd4 0 dc 1.2 ac 0
vss4 vss4 0 dc 0 ac 1
vp4 vinp4 0 dc 0.34 ac 0
vs4 s4 0 dc 0.34
vn4 vinn4 s4 dc 0 ac 0
x4 vinp4 vinn4 vout4 vdd4 vss4 wide_amp_fdiff_90
cl4 vout4 0 1e-12
.op
.ac dec 20 1 10g
.meas ac ad_db find vdb(vout1) at=1
.meas ac acm_db find vdb(vout2) at=1
.meas ac apsp_db find vdb(vout3) at=1
.meas ac apsn_db find vdb(vout4) at=1
.meas ac bw_hz when vdb(vout1)='ad_db-3.0103' cross=1
.meas ac ugf_hz when vdb(vout1)=0 cross=1
.meas ac pm_ol_deg find vp(vout1) when vdb(vout1)=0 cross=1
.meas ac acm_1k find vdb(vout2) at=1k
.meas ac ad_1k find vdb(vout1) at=1k
.meas ac apsp_1k find vdb(vout3) at=1k
.meas ac apsn_1k find vdb(vout4) at=1k
.meas ac acm_1m find vdb(vout2) at=1meg
.meas ac ad_1m find vdb(vout1) at=1meg
.meas ac apsp_1m find vdb(vout3) at=1meg
.meas ac addiff_db find par('20*log10(vm(vout1,x1.dn))') at=1
.meas ac bwdiff_hz when par('20*log10(vm(vout1,x1.dn))')='addiff_db-3.0103' cross=1
.meas ac ugfdiff_hz when par('20*log10(vm(vout1,x1.dn))')=0 cross=1
.meas ac dn_db find vdb(x1.dn) at=1
.end
