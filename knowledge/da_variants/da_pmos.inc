* DA variant 1: PMOS-input 5T diff amp, NMOS mirror load, PMOS tail on a voltage bias pin. Pins deliberately NOT in the DA90 order.
* PINS: vdd vss vinp vinn vout vbias   (vinp = gate of the diode-side input device m1 = non-inverting)
.subckt da_pmos vdd vss vinp vinn vout vbias
mt tail vbias vdd vdd p12 w=8u l=0.3u nf=2 m=1
m1 d1 vinp tail vdd p12 w=4u l=0.3u nf=2 m=1
m2 vout vinn tail vdd p12 w=4u l=0.3u nf=2 m=1
m3 d1 d1 vss vss n12 w=4u l=0.3u nf=2 m=1
m4 vout d1 vss vss n12 w=4u l=0.3u nf=2 m=1
.ends da_pmos
