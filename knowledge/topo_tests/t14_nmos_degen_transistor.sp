* NMOS 5T OTA, triode transistors (gate pin vdeg) as source degeneration
.subckt t14 vbias vdd vdeg vinn vinp vout vss
mtail tail vbias vss vss n12 w=8u l=0.3u nf=2
m1 d1 vinp sa vss n12 w=4u l=0.3u nf=2
m2 vout vinn sb vss n12 w=4u l=0.3u nf=2
mg1 sa vdeg tail vss n12 w=1u l=0.3u nf=1
mg2 sb vdeg tail vss n12 w=1u l=0.3u nf=1
mp1 d1 d1 vdd vdd p12 w=8u l=0.3u nf=2
mp2 vout d1 vdd vdd p12 w=8u l=0.3u nf=2
.ends t14
