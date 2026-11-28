* Telescopic single-ended OTA: NMOS pair, NMOS input cascodes (bias pin vbn2), PMOS cascode-mirror load
.subckt t06 vbias vbn2 vdd vinn vinp vout vss
mtail tail vbias vss vss n12 w=8u l=0.3u nf=2
m1 s1 vinp tail vss n12 w=4u l=0.3u nf=2
m2 s2 vinn tail vss n12 w=4u l=0.3u nf=2
mc1 d1 vbn2 s1 vss n12 w=4u l=0.3u nf=2
mc2 vout vbn2 s2 vss n12 w=4u l=0.3u nf=2
mpc1 d1 d1 b1 vdd p12 w=8u l=0.3u nf=2
mpb1 b1 b1 vdd vdd p12 w=8u l=0.3u nf=2
mpc2 vout d1 b2 vdd p12 w=8u l=0.3u nf=2
mpb2 b2 b1 vdd vdd p12 w=8u l=0.3u nf=2
.ends t06
