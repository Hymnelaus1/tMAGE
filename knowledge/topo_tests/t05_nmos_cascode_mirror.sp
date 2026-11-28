* NMOS pair with a standard cascode current-mirror load (two stacked PMOS per side), no input cascodes
.subckt t05 vbias vdd vinn vinp vout vss
mtail tail vbias vss vss n12 w=8u l=0.3u nf=2
m1 d1 vinp tail vss n12 w=4u l=0.3u nf=2
m2 vout vinn tail vss n12 w=4u l=0.3u nf=2
* reference leg: diode cascode on diode base
mpc1 d1 d1 b1 vdd p12 w=8u l=0.3u nf=2
mpb1 b1 b1 vdd vdd p12 w=8u l=0.3u nf=2
* output leg
mpc2 vout d1 b2 vdd p12 w=8u l=0.3u nf=2
mpb2 b2 b1 vdd vdd p12 w=8u l=0.3u nf=2
.ends t05
