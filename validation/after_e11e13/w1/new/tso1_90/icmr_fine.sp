* cardgen vcm sweep icmr_fine
.option nomod nopage post=0 measdgt=7
.temp 25
.lib '/opt/synopsys/edk/SAED90nm_PDK_10222017/hspice/SAED90nm.lib' TT_12
.inc '/home/hym/tmagev3/circuits/tso/tso1_90.inc'
vcg_p vdd 0 1.2
vcg_n vss 0 0.0
vcg_sw vinp 0 0.6
vcg_ref cg_ref 0 0.6
ecg_fb vinn 0 vout cg_ref 1e4 max=1.5 min=-0.3
xdut vinp vinn vout vdd vss tso1_90
ccg_l vout 0 1e-12
.dc vcg_sw 0 1.2 0.01
.print dc lx3(xdut.m1) lv10(xdut.m1) lx2(xdut.m1) lv9(xdut.m1) lx4(xdut.m1) lx3(xdut.m2) lv10(xdut.m2) lx2(xdut.m2)
.print dc lv9(xdut.m2) lx4(xdut.m2) lx3(xdut.m3) lv10(xdut.m3) lx2(xdut.m3) lv9(xdut.m3) lx4(xdut.m3) lx3(xdut.m4)
.print dc lv10(xdut.m4) lx2(xdut.m4) lv9(xdut.m4) lx4(xdut.m4) lx3(xdut.m6) lv10(xdut.m6) lx2(xdut.m6) lv9(xdut.m6)
.print dc lx4(xdut.m6) lx3(xdut.m5) lv10(xdut.m5) lx2(xdut.m5) lv9(xdut.m5) lx4(xdut.m5) lx3(xdut.m7) lv10(xdut.m7)
.print dc lx2(xdut.m7) lv9(xdut.m7) lx4(xdut.m7) lx3(xdut.m8) lv10(xdut.m8) lx2(xdut.m8) lv9(xdut.m8) lx4(xdut.m8)
.print dc lx3(xdut.m13) lv10(xdut.m13) lx2(xdut.m13) lv9(xdut.m13) lx4(xdut.m13) lx3(xdut.m14) lv10(xdut.m14) lx2(xdut.m14)
.print dc lv9(xdut.m14) lx4(xdut.m14) lx3(xdut.m15) lv10(xdut.m15) lx2(xdut.m15) lv9(xdut.m15) lx4(xdut.m15) lx3(xdut.m16)
.print dc lv10(xdut.m16) lx2(xdut.m16) lv9(xdut.m16) lx4(xdut.m16)
.end
