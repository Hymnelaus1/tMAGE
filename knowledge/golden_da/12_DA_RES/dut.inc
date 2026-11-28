* 12_DA_RES  da_res : NMOS differential pair with resistor loads, output taken single-ended from ONE drain (vinn side), NMOS tail
* SOURCE: Razavi Fundamentals Sec 10.3 (MOS differential pair, Fig 10.20-10.30, resistive load RD); Sedra/Smith 8e Sec 9.1.3-9.1.4 (single-ended output, Eq 9.34/9.36, 9.89-9.90). Hand sized, then frozen.
* PINS  : vbias vdd vinn vinp vout vss   (alphabetical; instance X lines MUST follow this order)
* ROLES : vbias=bias_voltage (tail gate)  vdd=supply_pos  vinn=input_neg (m6 gate, its drain is vout: a rise at vinn lowers vout)
*         vinp=input_pos (m0 gate; m0 drain is the unused dummy-load side nd0)  vout=output (drain of m6 / r1)  vss=supply_neg
* TECH  : SAED90 n12 (1.2 V thin oxide), corner section TT_12; r0/r1 are ideal resistors (no parasitics), 13 kOhm each
* NOTE  : the output is NOT taken differentially; vout/(vinp-vinn) is positive, so vout -> vinn closes a negative feedback loop.
.subckt da_res vbias vdd vinn vinp vout vss
m2 ntail vbias vss vss n12 w=3.2u l=0.3u nf=2 m=1
m0 nd0 vinp ntail vss n12 w=3u l=0.3u nf=1 m=1
m6 vout vinn ntail vss n12 w=3u l=0.3u nf=1 m=1
r0 vdd nd0 13k
r1 vdd vout 13k
.ends da_res
