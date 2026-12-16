* cardgen vcm sweep icmr_fine
.option nomod nopage post=0 measdgt=7
.temp 25
.lib '/opt/synopsys/edk/SAED90nm_PDK_10222017/hspice/SAED90nm.lib' TT_12
.inc '/home/hym/tmagev3/knowledge/golden90/04_FCO/dut.inc'
vcg_p vdd 0 1.2
vcg_n vss 0 0.0
vcg_sw vinp 0 0.6
vcg_ref cg_ref 0 0.6
ecg_fb vinn 0 vout cg_ref 1e4 max=1.5 min=-0.3
xdut vdd vss vinn vinp vout fco_sedra
ccg_l vout 0 1e-12
.dc vcg_sw 0 1.2 0.01
.print dc lx3(xdut.mb0) lv10(xdut.mb0) lx2(xdut.mb0) lv9(xdut.mb0) lx4(xdut.mb0) lx3(xdut.mn1) lv10(xdut.mn1) lx2(xdut.mn1)
.print dc lv9(xdut.mn1) lx4(xdut.mn1) lx3(xdut.mp0) lv10(xdut.mp0) lx2(xdut.mp0) lv9(xdut.mp0) lx4(xdut.mp0) lx3(xdut.mn2)
.print dc lv10(xdut.mn2) lx2(xdut.mn2) lv9(xdut.mn2) lx4(xdut.mn2) lx3(xdut.mpd) lv10(xdut.mpd) lx2(xdut.mpd) lv9(xdut.mpd)
.print dc lx4(xdut.mpd) lx3(xdut.mp4) lv10(xdut.mp4) lx2(xdut.mp4) lv9(xdut.mp4) lx4(xdut.mp4) lx3(xdut.mn3) lv10(xdut.mn3)
.print dc lx2(xdut.mn3) lv9(xdut.mn3) lx4(xdut.mn3) lx3(xdut.mq11) lv10(xdut.mq11) lx2(xdut.mq11) lv9(xdut.mq11) lx4(xdut.mq11)
.print dc lx3(xdut.mq1) lv10(xdut.mq1) lx2(xdut.mq1) lv9(xdut.mq1) lx4(xdut.mq1) lx3(xdut.mq2) lv10(xdut.mq2) lx2(xdut.mq2)
.print dc lv9(xdut.mq2) lx4(xdut.mq2) lx3(xdut.mq9) lv10(xdut.mq9) lx2(xdut.mq9) lv9(xdut.mq9) lx4(xdut.mq9) lx3(xdut.mq10)
.print dc lv10(xdut.mq10) lx2(xdut.mq10) lv9(xdut.mq10) lx4(xdut.mq10) lx3(xdut.mq3) lv10(xdut.mq3) lx2(xdut.mq3) lv9(xdut.mq3)
.print dc lx4(xdut.mq3) lx3(xdut.mq4) lv10(xdut.mq4) lx2(xdut.mq4) lv9(xdut.mq4) lx4(xdut.mq4) lx3(xdut.mq5) lv10(xdut.mq5)
.print dc lx2(xdut.mq5) lv9(xdut.mq5) lx4(xdut.mq5) lx3(xdut.mq6) lv10(xdut.mq6) lx2(xdut.mq6) lv9(xdut.mq6) lx4(xdut.mq6)
.print dc lx3(xdut.mq7) lv10(xdut.mq7) lx2(xdut.mq7) lv9(xdut.mq7) lx4(xdut.mq7) lx3(xdut.mq8) lv10(xdut.mq8) lx2(xdut.mq8)
.print dc lv9(xdut.mq8) lx4(xdut.mq8)
.end
