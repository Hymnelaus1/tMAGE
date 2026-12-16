* tMAGE cardgen: extracted DUT (technology source: gtu130 -> saed90 n12/p12)
.param lm1=1.0092e-06
.param lm2=1.2842e-06
.param lm3=1.5865e-06
.param wm1=2.4734e-05
.param wm2=4.9268e-05
.param wm3=6.2646e-05
.param rb=10000
.param lcmd=0.24e-06
.param pvdd=1.2
.param pvss=-1.2
.subckt da vinp vinn vout vdd vss
m1 6 vinp 3 3 p12 l=lm1 w=wm1 ad=lcmd*wm1 as=lcmd*wm1 pd=(lcmd+wm1) ps=(lcmd+wm1)
m2 vout vinn 3 3 p12 l=lm1 w=wm1 ad=lcmd*wm1 as=lcmd*wm1 pd=(lcmd+wm1) ps=(lcmd+wm1)
m3 2 2 vdd vdd p12 l=lm2 w=wm2 ad=lcmd*wm2 as=lcmd*wm2 pd=(lcmd+wm2) ps=(lcmd+wm2)
m4 3 2 vdd vdd p12 l=lm2 w=wm2 ad=lcmd*wm2 as=lcmd*wm2 pd=(lcmd+wm2) ps=(lcmd+wm2)
m5 6 6 vss vss n12 l=lm3 w=wm3 ad=lcmd*wm3 as=lcmd*wm3 pd=(lcmd+wm3) ps=(lcmd+wm3)
m6 vout 6 vss vss n12 l=lm3 w=wm3 ad=lcmd*wm3 as=lcmd*wm3 pd=(lcmd+wm3) ps=(lcmd+wm3)
rb 2 vss rb
.ends da
