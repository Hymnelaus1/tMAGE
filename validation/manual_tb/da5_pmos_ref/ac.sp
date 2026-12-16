* open-loop AC
.lib '/opt/synopsys/edk/SAED90nm_PDK_10222017/hspice/SAED90nm.lib' TT_12
.include '/home/hym/tmagev3/circuits/da5/da5_pmos_ref.inc'
.option post=0 numdgt=7 ingold=2
.temp 25
vdd vdd 0 1.2
vcm cm 0 0.31
vp p cm dc 0 ac 0.5
vn n cm dc 0 ac -0.5
xd out n p 0 vdd da5_pmos_ref
cl out 0 1p
.op
.ac dec 50 1 10g
.meas ac gain find vdb(out) at=10
.meas ac bw when vdb(out)='gain-3' fall=1
.meas ac ugf when vdb(out)=0 fall=1
.meas ac ph find vp(out) at=ugf
.meas ac pm param='180+ph'
.end
