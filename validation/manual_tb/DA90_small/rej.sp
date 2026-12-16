* CMRR / PSRR
.lib '/opt/synopsys/edk/SAED90nm_PDK_10222017/hspice/SAED90nm.lib' TT_12
.include '/home/hym/tmagev3/validation/manual_tb/DA90_small.inc'
.option post=0 numdgt=7 ingold=2
.temp 25
vb nb 0 0.5
vdd vdd 0 1.2
vdds vdds 0 1.2 ac 1
vcm cm 0 0.9
vp p cm dc 0 ac 0.5
vn n cm dc 0 ac -0.5
vc cc 0 0.9 ac 1
xd nb vdd n p od 0 diffamp_basic
xc nb vdd cc cc oc 0 diffamp_basic
xs nb vdds cm cm os 0 diffamp_basic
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
