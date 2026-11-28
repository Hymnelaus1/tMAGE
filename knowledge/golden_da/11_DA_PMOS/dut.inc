* 11_DA_PMOS  da_pmos : 5T PMOS-input differential pair, NMOS current-mirror (active) load, PMOS tail, single-ended output
* SOURCE: Sedra/Smith 8e Sec 9.5 (current-mirror loaded MOS pair, Fig 9.19) with the device types swapped; Razavi Fundamentals 10.6 (differential pair with active load). Hand sized, then frozen.
* PINS  : vbias vdd vinn vinp vout vss   (alphabetical; instance X lines MUST follow this order)
* ROLES : vbias=bias_voltage (tail PMOS gate)  vdd=supply_pos  vinn=input_neg (inverting, m6 side = output side)  vinp=input_pos (non-inverting, m0 side = mirror diode side)
*         vout=output (single-ended, drain of m6/m4)  vss=supply_neg
* TECH  : SAED90 n12/p12 (1.2 V thin oxide), corner section TT_12
* NOTE  : NMOS mirror m5(diode)/m4 refers to vss; pair/tail bulk at vdd. W is the total width (nf only splits it).
.subckt da_pmos vbias vdd vinn vinp vout vss
m2 ntail vbias vdd vdd p12 w=16u l=0.3u nf=4 m=1
m0 net37 vinp ntail vdd p12 w=8u l=0.3u nf=2 m=1
m6 vout vinn ntail vdd p12 w=8u l=0.3u nf=2 m=1
m5 net37 net37 vss vss n12 w=2u l=0.5u nf=1 m=1
m4 vout net37 vss vss n12 w=2u l=0.5u nf=1 m=1
.ends da_pmos
