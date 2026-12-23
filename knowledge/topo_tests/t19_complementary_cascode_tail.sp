* Complementary (rail-to-rail) input stage with cascoded tail sources
.subckt t19 vbn vbnc vbp vbpc vdd vinn vinp vout vss
mtn tn vbnc tn1 vss n12 w=8u l=0.3u nf=2
mtn1 tn1 vbn vss vss n12 w=8u l=0.3u nf=2
mn1 a vinp tn vss n12 w=4u l=0.3u nf=2
mn2 vout vinn tn vss n12 w=4u l=0.3u nf=2
mpl1 a a vdd vdd p12 w=8u l=0.3u nf=2
mpl2 vout a vdd vdd p12 w=8u l=0.3u nf=2
mtp tp vbpc tp1 vdd p12 w=16u l=0.3u nf=4
mtp1 tp1 vbp vdd vdd p12 w=16u l=0.3u nf=4
mp1 c vinp tp vdd p12 w=8u l=0.3u nf=2
mp2 vout vinn tp vdd p12 w=8u l=0.3u nf=2
mnl1 c c vss vss n12 w=4u l=0.3u nf=2
mnl2 vout c vss vss n12 w=4u l=0.3u nf=2
.ends t19
