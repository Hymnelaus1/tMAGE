* NMOS-input 5T OTA, PMOS current-mirror load, NMOS tail (voltage bias pin)
.subckt t01 vbias vdd vinn vinp vout vss
mtail tail vbias vss vss n12 w=8u l=0.3u nf=2
m1 d1 vinp tail vss n12 w=4u l=0.3u nf=2
m2 vout vinn tail vss n12 w=4u l=0.3u nf=2
mp1 d1 d1 vdd vdd p12 w=8u l=0.3u nf=2
mp2 vout d1 vdd vdd p12 w=8u l=0.3u nf=2
.ends t01
