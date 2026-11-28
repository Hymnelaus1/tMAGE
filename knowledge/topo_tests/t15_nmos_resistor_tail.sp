* NMOS 5T OTA with a resistor instead of a tail transistor (no bias pin: self biased)
.subckt t15 vdd vinn vinp vout vss
rt tail vss 20k
m1 d1 vinp tail vss n12 w=4u l=0.3u nf=2
m2 vout vinn tail vss n12 w=4u l=0.3u nf=2
mp1 d1 d1 vdd vdd p12 w=8u l=0.3u nf=2
mp2 vout d1 vdd vdd p12 w=8u l=0.3u nf=2
.ends t15
