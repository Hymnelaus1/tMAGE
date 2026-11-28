* PMOS-input 5T OTA, NMOS current-mirror load, PMOS tail
.subckt t02 vbias vdd vinn vinp vout vss
mtail tail vbias vdd vdd p12 w=16u l=0.3u nf=4
m1 d1 vinp tail vdd p12 w=8u l=0.3u nf=2
m2 vout vinn tail vdd p12 w=8u l=0.3u nf=2
mn1 d1 d1 vss vss n12 w=4u l=0.3u nf=2
mn2 vout d1 vss vss n12 w=4u l=0.3u nf=2
.ends t02
