* Complementary (rail-to-rail) input stage: NMOS pair and PMOS pair on the same inputs
.subckt t12 vbn vbp vdd vinn vinp vout vss
mtn tn vbn vss vss n12 w=8u l=0.3u nf=2
mn1 a vinp tn vss n12 w=4u l=0.3u nf=2
mn2 vout vinn tn vss n12 w=4u l=0.3u nf=2
mpl1 a a vdd vdd p12 w=8u l=0.3u nf=2
mpl2 vout a vdd vdd p12 w=8u l=0.3u nf=2
mtp tp vbp vdd vdd p12 w=16u l=0.3u nf=4
mp1 c vinp tp vdd p12 w=8u l=0.3u nf=2
mp2 vout vinn tp vdd p12 w=8u l=0.3u nf=2
mnl1 c c vss vss n12 w=4u l=0.3u nf=2
mnl2 vout c vss vss n12 w=4u l=0.3u nf=2
.ends t12
