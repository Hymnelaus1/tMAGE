* NMOS 5T OTA, one source-degeneration resistor between the two pair sources, one tail per side
.subckt t13 vbias vdd vinn vinp vout vss
mt1 sa vbias vss vss n12 w=4u l=0.3u nf=1
mt2 sb vbias vss vss n12 w=4u l=0.3u nf=1
m1 d1 vinp sa vss n12 w=4u l=0.3u nf=2
m2 vout vinn sb vss n12 w=4u l=0.3u nf=2
rs sa sb 4k
mp1 d1 d1 vdd vdd p12 w=8u l=0.3u nf=2
mp2 vout d1 vdd vdd p12 w=8u l=0.3u nf=2
.ends t13
