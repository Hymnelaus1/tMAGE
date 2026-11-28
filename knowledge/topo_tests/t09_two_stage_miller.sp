* Two-stage Miller OTA: NMOS pair + PMOS mirror, PMOS common-source second stage, nulling resistor, ibias pin
.subckt t09 ibias vdd vinn vinp vout vss
mb ibias ibias vss vss n12 w=4u l=0.5u nf=2
mtail tail ibias vss vss n12 w=8u l=0.5u nf=4
m1 d1 vinp tail vss n12 w=8u l=0.5u nf=2
m2 n1 vinn tail vss n12 w=8u l=0.5u nf=2
mp1 d1 d1 vdd vdd p12 w=8u l=0.5u nf=2
mp2 n1 d1 vdd vdd p12 w=8u l=0.5u nf=2
m6 vout n1 vdd vdd p12 w=32u l=0.5u nf=8
m7 vout ibias vss vss n12 w=16u l=0.5u nf=8
rz n1 nz 1.5k
cc nz vout 1p
.ends t09
