* Fully differential NMOS pair with PMOS current-source loads; common-mode feedback by a resistive sense network
.subckt t10 vbias vdd vinn vinp voutn voutp vss
mtail tail vbias vss vss n12 w=8u l=0.3u nf=2
m1 voutn vinp tail vss n12 w=4u l=0.3u nf=2
m2 voutp vinn tail vss n12 w=4u l=0.3u nf=2
mp1 voutn vcm vdd vdd p12 w=8u l=0.3u nf=2
mp2 voutp vcm vdd vdd p12 w=8u l=0.3u nf=2
rc1 voutn vcm 100k
rc2 voutp vcm 100k
.ends t10
