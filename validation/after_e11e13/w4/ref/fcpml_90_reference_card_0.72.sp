* fcpml_90_reference_card_0.72
.lib '/opt/synopsys/edk/SAED90nm_PDK_10222017/hspice/SAED90nm.lib' TT_12
.include '/home/hym/tmagev3/runs/v3m_20261216_213531_fcpml_90after_e11e13_qwen3-8b_r1/circuit.sp'
vdd vdd 0 1.2
vdds vdds 0 1.2 ac 1
vvcm1 vcm1 0 0.58
vvcm2 vcm2 0 0.64
vcm cm 0 0.72
vp pd cm ac 0.5
vm md cm ac -0.5
xd pd fbd od vdd 0 vcm1 vcm2 fcpml_90
lfd od fbd 1g
cfd fbd md 1g
cld od 0 1p
vc pc cm ac 1
xc pc fbc oc vdd 0 vcm1 vcm2 fcpml_90
lfc oc fbc 1g
cfc fbc pc 1g
clc oc 0 1p
xs cm fbs os vdds 0 vcm1 vcm2 fcpml_90
lfs os fbs 1g
cfs fbs cm 1g
cls os 0 1p
.op
.ac dec 20 1 1g
.meas ac ad find vdb(od) at=10
.meas ac acm find vdb(oc) at=10
.meas ac avdd find vdb(os) at=10
.meas ac ugf when vdb(od)=0
.meas ac pm find vp(od) when vdb(od)=0
.option post=0
.end
