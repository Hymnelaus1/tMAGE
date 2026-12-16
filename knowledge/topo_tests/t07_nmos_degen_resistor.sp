* NMOS 5T OTA with resistor source degeneration (R from each pair source to the common tail node)
.subckt t07 vbias vdd vinn vinp vout vss
mtail tail vbias vss vss n12 w=8u l=0.3u nf=2
m1 d1 vinp sa vss n12 w=4u l=0.3u nf=2
m2 vout vinn sb vss n12 w=4u l=0.3u nf=2
rs1 sa tail 2k
rs2 sb tail 2k
mp1 d1 d1 vdd vdd p12 w=8u l=0.3u nf=2
mp2 vout d1 vdd vdd p12 w=8u l=0.3u nf=2
.ends t07
