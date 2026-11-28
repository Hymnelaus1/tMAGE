* tMAGE cardgen: extracted DUT (technology source: gtu130 -> saed90 n12/p12)
.param lm1=1.839809354943167e-07
.param lm2=1.839809354943167e-07
.param lm3=1.839809354943167e-07
.param lm4=1.839809354943167e-07
.param lm5=1.839809354943167e-07
.param wm1=1.839809354943167e-07
.param wm2=1.3905138157098184e-06
.param wm3=1.0001557844349576e-06
.param wm4=9.0001557844349576e-06
.param wm5=1.0005904977264842e-06
.param rbias=4999.98471961436
.param ccomp=0.4e-12
.param lcmd=0.24e-06
.param pvdd=1.2
.param pvss=-1.2
.subckt tso vinp vinn vout vdd vss
m1 7 vinn 2 2 p12 l=lm1 w=wm1 ad=lcmd*wm1 as=lcmd*wm1 pd=(lcmd+wm1) ps=(lcmd+wm1)
m2 5 vinp 2 2 p12 l=lm1 w=wm1 ad=lcmd*wm1 as=lcmd*wm1 pd=(lcmd+wm1) ps=(lcmd+wm1)
m3 7 7 vss vss n12 l=lm3 w=wm3 ad=lcmd*wm3 as=lcmd*wm3 pd=(lcmd+wm3) ps=(lcmd+wm3)
m4 5 7 vss vss n12 l=lm3 w=wm3 ad=lcmd*wm3 as=lcmd*wm3 pd=(lcmd+wm3) ps=(lcmd+wm3)
m6 vout 5 vss vss n12 l=lm4 w=wm4 ad=lcmd*wm4 as=lcmd*wm4 pd=(lcmd+wm4) ps=(lcmd+wm4)
m5 2 3 vdd vdd p12 l=lm2 w=wm2 ad=lcmd*wm2 as=lcmd*wm2 pd=(lcmd+wm2) ps=(lcmd+wm2)
m7 vout 3 vdd vdd p12 l=lm5 w=wm5 ad=lcmd*wm5 as=lcmd*wm5 pd=(lcmd+wm5) ps=(lcmd+wm5)
m8 3 3 vdd vdd p12 l=lm2 w=wm2 ad=lcmd*wm2 as=lcmd*wm2 pd=(lcmd+wm2) ps=(lcmd+wm2)
rb 3 vss rbias
cc 5 vout ccomp
.ends tso
