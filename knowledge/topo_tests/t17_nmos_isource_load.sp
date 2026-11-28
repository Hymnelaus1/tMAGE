* NMOS pair with PMOS current-source loads on a bias pin (single-ended, no feedback to set the output)
.subckt t17 vbias vbp vdd vinn vinp vout vss
mtail tail vbias vss vss n12 w=8u l=0.3u nf=2
m1 d1 vinp tail vss n12 w=4u l=0.3u nf=2
m2 vout vinn tail vss n12 w=4u l=0.3u nf=2
mp1 d1 vbp vdd vdd p12 w=8u l=0.3u nf=2
mp2 vout vbp vdd vdd p12 w=8u l=0.3u nf=2
.ends t17
