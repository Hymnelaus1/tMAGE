* cardgen vcm sweep icmr_nat
.option nomod nopage post=0 measdgt=7
.temp 25
.lib '/opt/synopsys/edk/SAED90nm_PDK_10222017/hspice/SAED90nm.lib' TT_12
.inc '/home/hym/tmagev3/circuits/da130/amp_90.inc'
vcg_p vdd 0 1.2
vcg_n vss 0 0.0
vcg_sw vinp 0 0.6
vcg_ref cg_ref 0 0.457
ecg_fb vinn 0 vout cg_ref 1e4 max=1.5 min=-0.3
xdut vinp vinn vout vdd vss amp_90
ccg_l vout 0 1e-12
.dc vcg_sw 0 1.2 0.01
.print dc lx3(xdut.mref) lv10(xdut.mref) lx2(xdut.mref) lv9(xdut.mref) lx4(xdut.mref) lx3(xdut.mt) lv10(xdut.mt) lx2(xdut.mt)
.print dc lv9(xdut.mt) lx4(xdut.mt) lx3(xdut.m1) lv10(xdut.m1) lx2(xdut.m1) lv9(xdut.m1) lx4(xdut.m1) lx3(xdut.m2)
.print dc lv10(xdut.m2) lx2(xdut.m2) lv9(xdut.m2) lx4(xdut.m2) lx3(xdut.m3) lv10(xdut.m3) lx2(xdut.m3) lv9(xdut.m3)
.print dc lx4(xdut.m3) lx3(xdut.m4) lv10(xdut.m4) lx2(xdut.m4) lv9(xdut.m4) lx4(xdut.m4)
.end
