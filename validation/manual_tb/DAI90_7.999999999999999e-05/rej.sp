* CMRR / PSRR
.lib '/opt/synopsys/edk/SAED90nm_PDK_10222017/hspice/SAED90nm.lib' TT_12
.include '/home/hym/tmagev3/knowledge/da_variants/da_ibias.inc'
.option post=0 numdgt=7 ingold=2
.temp 25
vdd vdd 0 1.2
vdds vdds 0 1.2 ac 1
vcm cm 0 0.9
vp p cm dc 0 ac 0.5
vn n cm dc 0 ac -0.5
vc cc 0 0.9 ac 1
ibd vdd nibd 7.999999999999999e-05
xd od n p nibd 0 vdd da_ibias
ibc vdd nibc 7.999999999999999e-05
xc oc cc cc nibc 0 vdd da_ibias
ibs vdd nibs 7.999999999999999e-05
xs os cm cm nibs 0 vdds da_ibias
cld od 0 1p
clc oc 0 1p
cls os 0 1p
.ac dec 10 1 1meg
.meas ac ad find vdb(od) at=10
.meas ac acm find vdb(oc) at=10
.meas ac avdd find vdb(os) at=10
.meas ac cmrr param='ad-acm'
.meas ac psrr param='ad-avdd'
.end
