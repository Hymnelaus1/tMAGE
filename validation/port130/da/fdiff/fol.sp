* 
.option post=2 measdgt=7
.temp 25
.include '/home/hym/tmagev3/knowledge/golden90/common/saed90_tt12.inc'
.include '/home/hym/tmagev3/circuits/da130/wide_amp_fdiff_90.inc'
vdd vdd 0 1.2
vss vss 0 0
vcm vinp 0 0.34
vprobe vfb vout dc 0 ac 1
xdut vinp vfb vout vdd vss wide_amp_fdiff_90
cl vout 0 1e-12
.op
.ac dec 20 10 10g
.lstb mode=single vsource=vprobe
.probe ac lstb(db) lstb(ph)
.meas ac loop_db find par('lstb(db)') at=10
.meas ac ugf_f when par('lstb(db)')=0 cross=1
.meas ac pm_f find par('lstb(ph)') when par('lstb(db)')=0 cross=1
.end
