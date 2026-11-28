* NMOS 5T OTA with a cascoded tail current source, bias from a diode network through a pin
.subckt t16 ibias vdd vinn vinp vout vss
mb1 ibias ibias nb vss n12 w=4u l=0.3u nf=2
mb2 nb nb vss vss n12 w=4u l=0.3u nf=2
mt2 tmid nb vss vss n12 w=8u l=0.3u nf=2
mt1 tail ibias tmid vss n12 w=8u l=0.3u nf=2
m1 d1 vinp tail vss n12 w=4u l=0.3u nf=2
m2 vout vinn tail vss n12 w=4u l=0.3u nf=2
mp1 d1 d1 vdd vdd p12 w=8u l=0.3u nf=2
mp2 vout d1 vdd vdd p12 w=8u l=0.3u nf=2
.ends t16
