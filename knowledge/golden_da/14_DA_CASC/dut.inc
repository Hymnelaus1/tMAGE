* 14_DA_CASC  da_casc : single-ended telescopic cascode: NMOS pair m0/m6 with NMOS cascodes m1/m7, PMOS cascodes m3/m8 on a PMOS mirror m4/m5 (wide-swing cascode mirror: mirror gates = drain of m3, cascode gates on the vbp bias pin)
* SOURCE: Sedra/Smith 8e Sec 9.1.6 (Fig 9.13 cascode differential amplifier), 8.5 (cascode mirror), 13.2; Razavi Fundamentals Sec 10.4 (Fig 10.41 telescopic cascode). Hand sized, then frozen.
* PINS  : vbias vbn vbp vdd vinn vinp vout vss   (alphabetical; instance X lines MUST follow this order)
* ROLES : vbias=bias_voltage (tail gate)  vbn=bias_voltage (gates of the NMOS cascodes m1,m7)  vbp=bias_voltage (gates of the PMOS cascodes m3,m8)
*         vdd=supply_pos  vinn=input_neg (m6 gate, output side)  vinp=input_pos (m0 gate, diode side)  vout=output (drain of m7/m8)  vss=supply_neg
* TECH  : SAED90 n12/p12 (1.2 V thin oxide), corner section TT_12
* NOTE  : the three bias pins are ideal DC voltages supplied by the testbench; they are part of the DUT interface, not a floating reference.
.subckt da_casc vbias vbn vbp vdd vinn vinp vout vss
m2 ntail vbias vss vss n12 w=3.2u l=0.3u nf=2 m=1
m0 nx0 vinp ntail vss n12 w=3u l=0.3u nf=1 m=1
m6 nx1 vinn ntail vss n12 w=3u l=0.3u nf=1 m=1
m1 nc0 vbn nx0 vss n12 w=3u l=0.3u nf=1 m=1
m7 vout vbn nx1 vss n12 w=3u l=0.3u nf=1 m=1
m3 nc0 vbp np0 vdd p12 w=24u l=0.5u nf=6 m=1
m8 vout vbp np1 vdd p12 w=24u l=0.5u nf=6 m=1
m4 np0 nc0 vdd vdd p12 w=24u l=0.5u nf=6 m=1
m5 np1 nc0 vdd vdd p12 w=24u l=0.5u nf=6 m=1
.ends da_casc
