* cardgen natural vout
.option nomod nopage post=0 measdgt=7
.temp 25
.lib '/opt/synopsys/edk/SAED90nm_PDK_10222017/hspice/SAED90nm.lib' TT_12
.inc '/home/hym/tmagev3/circuits/da130/amp_90.inc'
vcg_p vdd 0 1.2
vcg_n vss 0 0.0
vcg_sw vinp 0 0.43
vcg_sn vinn 0 0.43
xdut vinp vinn vout vdd vss amp_90
ccg_l vout 0 1e-12
.dc vcg_sw 0.43 0.43 0.1
.print dc v(vout)
.end
