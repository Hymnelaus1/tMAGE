* open-loop AC
.lib '/opt/synopsys/edk/SAED90nm_PDK_10222017/hspice/SAED90nm.lib' TT_12
.include '/home/hym/tmagev3/circuits/da5/da5_nmos_res.inc'
.option post=0 numdgt=7 ingold=2
.temp 25
vdd vdd 0 1.2
vcm cm 0 0.87
vp p cm dc 0 ac 0.5
vn n cm dc 0 ac -0.5
xd vdd 0 p n out da5_nmos_res
cl out 0 1p
.op
.ac dec 50 1 10g
.meas ac gain find vdb(out) at=10
.meas ac bw when vdb(out)='gain-3' fall=1
.meas ac ugf when vdb(out)=0 fall=1
.meas ac ph find vp(out) at=ugf
.meas ac pm param='180+ph'
.end
