* 03_TSO  tso : two-stage Miller-compensated CMOS OTA, Sedra/Smith Fig. 13.1 topology (PMOS-input version)
* SOURCE: Sedra/Smith 13.1 (Q1..Q8 -> m1..m8); sized by hand for SAED90 n12/p12 at TT, 25C, VDD=1.2V
* PINS  : vinp vinn vout vdd vss ibias    (instance X lines MUST follow this order)
* ROLES : vinp=input_pos (non-inverting, gate of m2) vinn=input_neg (inverting, gate of m1) vout=output (drain m6/m7)
*         vdd=supply_pos vss=supply_neg ibias=bias_input (diode node of m8: sink Ibias=20uA from this pin to vss)
* BIAS  : ideal Ibias = 20 uA into m8 (ideal element, belongs to the testbench)
* NOTE  : PMOS pair: vinp up -> m2 current down -> n1 falls (m4 wins) -> m6 current down -> vout rises => non-inverting.
* Ideal passives: Cc (Miller) and Rz (nulling resistor) are ideal C/R.
.subckt tso vinp vinn vout vdd vss ibias
* bias
m8 ibias ibias vdd vdd p12 w=8u l=0.5u nf=4
m5 tail ibias vdd vdd p12 w=16u l=0.5u nf=8
m7 vout ibias vdd vdd p12 w=32u l=0.5u nf=8
* input pair PMOS
m1 d1 vinn tail tail p12 w=16u l=0.5u nf=4
m2 n1 vinp tail tail p12 w=16u l=0.5u nf=4
* NMOS mirror load
m3 d1 d1 vss vss n12 w=4u l=0.5u nf=2
m4 n1 d1 vss vss n12 w=4u l=0.5u nf=2
* second stage
m6 vout n1 vss vss n12 w=16u l=0.5u nf=4
* compensation
rz n1 nz 1.5k
cc nz vout 1p
.ends tso
