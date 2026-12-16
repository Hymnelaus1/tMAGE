.option nomod nopage post=0 measdgt=7
.temp 25
.lib '/opt/synopsys/edk/SAED90nm_PDK_10222017/hspice/SAED90nm.lib' TT_12
.inc '/home/hym/tmagev3/circuits/fco/fcpml_90.inc'
* tMAGE ac_rejection (method card): D differential, C common mode, S supply; same DC point in all copies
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
vdd_c vdd_c 0 dc 1.2
vcm_c cm_c 0 dc 0.68
vp_c inp_c cm_c dc 0 ac 1 0
lfb_c out_c nx_c 1g
cfb_c nx_c 0 1g
vn_c inn_c nx_c dc 0 ac 1 0
xc inp_c inn_c out_c vdd_c vss b_vcm1 b_vcm2 fcpml_90
cl_c out_c 0 1e-12
vdd_s vdd_s 0 dc 1.2 ac 1
vcm_s cm_s 0 dc 0.68
vp_s inp_s cm_s dc 0
lfb_s out_s nx_s 1g
cfb_s nx_s 0 1g
vn_s inn_s nx_s dc 0
xs inp_s inn_s out_s vdd_s vss b_vcm1 b_vcm2 fcpml_90
cl_s out_s 0 1e-12
.op
.ac dec 20 1 1g
.meas ac ad_db find vdb(out_d) at=10
.meas ac acm_db find vdb(out_c) at=10
.meas ac avdd_db find vdb(out_s) at=10
.meas ac cmrr param='ad_db-acm_db'
.meas ac psrr param='ad_db-avdd_db'
.option post=0
.end
