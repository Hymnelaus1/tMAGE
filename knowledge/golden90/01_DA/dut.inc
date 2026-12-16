* 01_DA  diffamp_basic : 5T NMOS-input differential pair, PMOS current-mirror (active) load, NMOS tail
* SOURCE: user's Custom Compiler schematic diffamp_lib/diffamp_basic (netlisted 2026-11-26 13:38, copied verbatim)
* PINS  : vbias vdd vinn vinp vout vss   (order as netlisted by Custom Compiler - instance X lines MUST follow it)
* ROLES : vbias=bias_input (tail gate)  vdd=supply_pos  vinn=input_neg (inverting)  vinp=input_pos (non-inverting)
*         vout=output (single-ended, drain of m6/m4)  vss=supply_neg
* TECH  : SAED90 n12/p12 (1.2 V thin oxide), corner section TT_12
.subckt diffamp_basic vbias vdd vinn vinp vout vss
m2 net34 vbias vss vss n12 w=8.0u l=0.3u nf=2.0 m=1
m6 vout vinn net34 vss n12 w=4.0u l=0.3u nf=2.0 m=1
m0 net37 vinp net34 vss n12 w=4.0u l=0.3u nf=2.0 m=1
m4 vout net37 vdd vdd p12 w=8.0u l=0.3u nf=2.0 m=1
m5 net37 net37 vdd vdd p12 w=8.0u l=0.3u nf=2.0 m=1
.ends diffamp_basic
