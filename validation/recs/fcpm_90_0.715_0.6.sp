* e11
.lib '/opt/synopsys/edk/SAED90nm_PDK_10222017/hspice/SAED90nm.lib' TT_12
.include '/home/hym/tmagev3/circuits/fco/fcpm_90.inc'
vdd vdd 0 1.2
vcm cm 0 0.715
vp p cm ac 0.5
vm mm cm ac -0.5
x1 p fb out vdd 0 fcpm_90
cl out 0 1p
vr r 0 0.6
ef e 0 out r 1
lf e fb2 1g
cf fb2 0 1g
ex fb mm fb2 0 1
.op
.ac dec 10 1 1meg
.meas ac g find vdb(out) at=10
.end
