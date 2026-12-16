* NMOS pair, resistor loads to vdd, single-ended output taken from one drain
.subckt t03 vbias vdd vinn vinp vout vss
mtail tail vbias vss vss n12 w=8u l=0.3u nf=2
m1 d1 vinp tail vss n12 w=4u l=0.3u nf=2
m2 vout vinn tail vss n12 w=4u l=0.3u nf=2
rl1 vdd d1 20k
rl2 vdd vout 20k
.ends t03
