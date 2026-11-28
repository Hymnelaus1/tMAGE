* NMOS-input folded cascode, PMOS folding sources and cascodes, NMOS cascode mirror, all biases are voltage pins
.subckt t08 vbn vbp vbc vbn2 vdd vinn vinp vout vss
mtail tail vbn vss vss n12 w=8u l=0.3u nf=2
m1 n1 vinp tail vss n12 w=4u l=0.3u nf=2
m2 n2 vinn tail vss n12 w=4u l=0.3u nf=2
mf1 n1 vbp vdd vdd p12 w=12u l=0.3u nf=2
mf2 n2 vbp vdd vdd p12 w=12u l=0.3u nf=2
mpc1 n3 vbc n1 vdd p12 w=12u l=0.3u nf=2
mpc2 vout vbc n2 vdd p12 w=12u l=0.3u nf=2
mnc1 n3 vbn2 n5 vss n12 w=4u l=0.3u nf=2
mnc2 vout vbn2 n6 vss n12 w=4u l=0.3u nf=2
mnb1 n5 n3 vss vss n12 w=4u l=0.3u nf=2
mnb2 n6 n3 vss vss n12 w=4u l=0.3u nf=2
.ends t08
