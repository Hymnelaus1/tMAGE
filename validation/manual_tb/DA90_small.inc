* DA lab : diffamp_basic, 5T NMOS-input pair, PMOS mirror load, NMOS tail (SAED90 n12/p12, TT_12)
* Same topology/pins as knowledge/golden90/01_DA/dut.inc
* PINS: vbias vdd vinn vinp vout vss
.subckt diffamp_basic vbias vdd vinn vinp vout vss
m2 net34 vbias vss vss n12 w=8u l=0.3u nf=2 m=1
m6 vout vinn net34 vss n12 w=1.6u l=0.3u nf=2 m=1
m0 net37 vinp net34 vss n12 w=1.6u l=0.3u nf=2 m=1
m4 vout net37 vdd vdd p12 w=3.5u l=0.3u nf=2 m=1
m5 net37 net37 vdd vdd p12 w=3.5u l=0.3u nf=2 m=1
.ends diffamp_basic

