.option nomod nopage post=0 measdgt=7
.temp 25
.lib '/opt/synopsys/edk/SAED90nm_PDK_10222017/hspice/SAED90nm.lib' TT_12
.inc '/home/hym/tmagev3/circuits/fco/fcpml_90.inc'
* tMAGE ac_response (method card): one DUT copy, differential AC drive 1 V, optional DC servo
vss vss 0 0
vb_vcm1 b_vcm1 0 0.58
vb_vcm2 b_vcm2 0 0.64
vdd_d vdd_d 0 dc 1.2
vcm_d cm_d 0 dc 0.68
vp_d inp_d cm_d dc 0 ac 0.5 0
lfb_d out_d nx_d 1g
cfb_d nx_d 0 1g
vn_d inn_d nx_d dc 0 ac 0.5 180
xd inp_d inn_d out_d vdd_d vss b_vcm1 b_vcm2 fcpml_90
cl_d out_d 0 1e-12
.op
.ac dec 20 1 10g
.meas ac gain find vdb(out_d) at=10
.meas ac bw when vdb(out_d)='gain-3.0103' fall=1
.meas ac ugf when vdb(out_d)=0 fall=1
.meas ac ph find vp(out_d) when vdb(out_d)=0 fall=1
.meas ac phase_margin param='180+ph'
.option post=0
.end
