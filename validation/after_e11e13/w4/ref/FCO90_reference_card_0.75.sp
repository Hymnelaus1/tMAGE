* FCO90_reference_card_0.75
.lib '/opt/synopsys/edk/SAED90nm_PDK_10222017/hspice/SAED90nm.lib' TT_12
.include '/home/hym/tmagev3/runs/v3m_20261216_212416_FCO90after_e11e13_qwen3-8b_r1/circuit.sp'
vdd vdd 0 1.2
vdds vdds 0 1.2 ac 1
vcm cm 0 0.75
vp pd cm ac 0.5
vm md cm ac -0.5
xd vdd 0 fbd pd od fco_sedra
lfd od fbd 1g
cfd fbd md 1g
cld od 0 1p
vc pc cm ac 1
xc vdd 0 fbc pc oc fco_sedra
lfc oc fbc 1g
cfc fbc pc 1g
clc oc 0 1p
xs vdds 0 fbs cm os fco_sedra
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
