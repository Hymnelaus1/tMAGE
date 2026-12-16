* cardgen ac sign A
.option nomod nopage post=0 measdgt=7
.temp 25
.lib '/opt/synopsys/edk/SAED90nm_PDK_10222017/hspice/SAED90nm.lib' TT_12
.inc '/home/hym/tmagev3/knowledge/golden90/03_TSO/dut.inc'
vcg_p vdd 0 1.2
vcg_n vss 0 0.0
icg_b_ibias ibias vss 2e-05
vcg_ac vinp 0 dc 0.36 ac 1
lcg_fb vout vinn 1g
ccg_fb vinn 0 1g
xdut vinp vinn vout vdd vss ibias tso
ccg_l vout 0 1e-12
.ac dec 1 1 10
.meas ac cg_g find vdb(vout) at=1
.meas ac cg_p find vp(vout) at=1
.end
