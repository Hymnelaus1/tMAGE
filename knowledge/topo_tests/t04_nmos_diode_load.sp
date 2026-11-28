* NMOS pair, each drain loaded by its own diode-connected PMOS
.subckt t04 vbias vdd vinn vinp vout vss
mtail tail vbias vss vss n12 w=8u l=0.3u nf=2
m1 d1 vinp tail vss n12 w=4u l=0.3u nf=2
m2 vout vinn tail vss n12 w=4u l=0.3u nf=2
mp1 d1 d1 vdd vdd p12 w=2u l=0.3u nf=1
mp2 vout vout vdd vdd p12 w=2u l=0.3u nf=1
.ends t04
