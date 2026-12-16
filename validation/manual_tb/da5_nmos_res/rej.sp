* CMRR / PSRR
.lib '/opt/synopsys/edk/SAED90nm_PDK_10222017/hspice/SAED90nm.lib' TT_12
.include '/home/hym/tmagev3/circuits/da5/da5_nmos_res.inc'
.option post=0 numdgt=7 ingold=2
.temp 25
vdd vdd 0 1.2
vdds vdds 0 1.2 ac 1
vcm cm 0 0.87
vp p cm dc 0 ac 0.5
vn n cm dc 0 ac -0.5
vc cc 0 0.87 ac 1
xd vdd 0 p n od da5_nmos_res
xc vdd 0 cc cc oc da5_nmos_res
xs vdds 0 cm cm os da5_nmos_res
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
