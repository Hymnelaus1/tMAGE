* 15_DA_DEGEN  da_degen : 5T NMOS-input differential pair with resistor source degeneration (r0/r1 between each pair source and the tail), PMOS current-mirror load, NMOS tail
* SOURCE: Sedra/Smith 8e Sec 7.3.4 / 8.4.2 (source degeneration, Gm = gm/(1+gm Rs)) and 9.1.4 (half circuit with Rx), 9.5 (mirror load); Razavi Fundamentals Sec 7.2.4 (CS stage with degeneration), 10.6. Hand sized, then frozen.
* PINS  : vbias vdd vinn vinp vout vss   (alphabetical; instance X lines MUST follow this order)
* ROLES : vbias=bias_voltage (tail gate)  vdd=supply_pos  vinn=input_neg (m6 side = output side)  vinp=input_pos (m0 side = mirror diode side)
*         vout=output (single-ended, drain of m6/m4)  vss=supply_neg
* TECH  : SAED90 n12/p12 (1.2 V thin oxide), corner section TT_12; r0/r1 are ideal 3 kOhm resistors (no parasitics)
* NOTE  : the degeneration resistors are inside the subckt; the tail node ntail is internal.
.subckt da_degen vbias vdd vinn vinp vout vss
m2 ntail vbias vss vss n12 w=3.2u l=0.3u nf=2 m=1
m0 net37 vinp ns0 vss n12 w=3u l=0.3u nf=1 m=1
m6 vout vinn ns1 vss n12 w=3u l=0.3u nf=1 m=1
m4 vout net37 vdd vdd p12 w=8u l=0.3u nf=2 m=1
m5 net37 net37 vdd vdd p12 w=8u l=0.3u nf=2 m=1
r0 ns0 ntail 3k
r1 ns1 ntail 3k
.ends da_degen
