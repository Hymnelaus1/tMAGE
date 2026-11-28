* 13_DA_DIODE  da_diode : NMOS differential pair with diode-connected PMOS loads, output taken single-ended from ONE drain (vinn side), NMOS tail
* SOURCE: Razavi Fundamentals Sec 10.4 (Eq 10.164, differential pair with diode-connected loads; Exercise after Ex. 10.24); Sedra/Smith 8e Sec 9.1.5 (load alternatives). Hand sized, then frozen.
* PINS  : vbias vdd vinn vinp vout vss   (alphabetical; instance X lines MUST follow this order)
* ROLES : vbias=bias_voltage (tail gate)  vdd=supply_pos  vinn=input_neg (m6 gate, its drain is vout)  vinp=input_pos (m0 gate, drain nd0 carries the other diode load)
*         vout=output (drain of m6 and of diode m4)  vss=supply_neg
* TECH  : SAED90 n12/p12 (1.2 V thin oxide), corner section TT_12
* NOTE  : load devices are long (0.5 um) and weak so that the single-ended gain is above 1; the loop gain of a follower built on this DA is small by construction.
.subckt da_diode vbias vdd vinn vinp vout vss
m2 ntail vbias vss vss n12 w=3.2u l=0.3u nf=2 m=1
m0 nd0 vinp ntail vss n12 w=3u l=0.3u nf=1 m=1
m6 vout vinn ntail vss n12 w=3u l=0.3u nf=1 m=1
m5 nd0 nd0 vdd vdd p12 w=2.5u l=0.5u nf=1 m=1
m4 vout vout vdd vdd p12 w=2.5u l=0.5u nf=1 m=1
.ends da_diode
