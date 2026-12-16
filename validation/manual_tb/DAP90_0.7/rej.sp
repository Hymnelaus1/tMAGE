* CMRR / PSRR
.lib '/opt/synopsys/edk/SAED90nm_PDK_10222017/hspice/SAED90nm.lib' TT_12
.include '/home/hym/tmagev3/knowledge/da_variants/da_pmos.inc'
.option post=0 numdgt=7 ingold=2
.temp 25
vb nb 0 0.7
vdd vdd 0 1.2
vdds vdds 0 1.2 ac 1
vcm cm 0 0.26
vp p cm dc 0 ac 0.5
vn n cm dc 0 ac -0.5
vc cc 0 0.26 ac 1
xd vdd 0 p n od nb da_pmos
xc vdd 0 cc cc oc nb da_pmos
xs vdds 0 cm cm os nb da_pmos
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
