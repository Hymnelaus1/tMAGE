* tMAGE cardgen: extracted DUT (technology source: gtu130 -> saed90 n12/p12)
.param lm1=1.839809354943167e-07
.param lm2=1.839809354943167e-07
.param lm3=1.839809354943167e-07
.param lm4=1.839809354943167e-07
.param lm5=1.839809354943167e-07
.param lm6=1.839809354943167e-07
.param lm7=1.839809354943167e-07
.param lm8=1.839809354943167e-07
.param wm1=1.839809354943167e-07
.param wm2=1.3905138157098184e-06
.param wm3=1.0001557844349576e-06
.param wm4=9.0001557844349576e-06
.param wm5=1.0005904977264842e-06
.param wm6=1.0005904977264842e-06
.param wm7=1.0005904977264842e-06
.param wm8=1.0005904977264842e-06
.param rb=4999.98471961436
.param vcm1=0.2
.param vcm2=0.2
.param lcmd=0.24e-06
.param pvdd=1.2
.param pvss=-1.2
.subckt fco vinp vinn vout vdd vss
m1 3 vinp 6 6 n12 l=lm1 w=wm1 ad=lcmd*wm1 as=lcmd*wm1 pd=(lcmd+wm1) ps=(lcmd+wm1)
m2 4 vinn 6 6 n12 l=lm1 w=wm1 ad=lcmd*wm1 as=lcmd*wm1 pd=(lcmd+wm1) ps=(lcmd+wm1)
m3 5 5 vss vss n12 l=lm2 w=wm2 ad=lcmd*wm2 as=lcmd*wm2 pd=(lcmd+wm2) ps=(lcmd+wm2)
m4 6 5 vss vss n12 l=lm2 w=wm2 ad=lcmd*wm2 as=lcmd*wm2 pd=(lcmd+wm2) ps=(lcmd+wm2)
m5 10 outn vss vss n12 l=lm3 w=wm3 ad=lcmd*wm3 as=lcmd*wm3 pd=(lcmd+wm3) ps=(lcmd+wm3)
m6 12 outn vss vss n12 l=lm3 w=wm3 ad=lcmd*wm3 as=lcmd*wm3 pd=(lcmd+wm3) ps=(lcmd+wm3)
m7 outn 8 10 10 n12 l=lm4 w=wm4 ad=lcmd*wm4 as=lcmd*wm4 pd=(lcmd+wm4) ps=(lcmd+wm4)
m8 vout 8 12 12 n12 l=lm4 w=wm4 ad=lcmd*wm4 as=lcmd*wm4 pd=(lcmd+wm4) ps=(lcmd+wm4)
m9 3 2 vdd vdd p12 l=lm5 w=wm5 ad=lcmd*wm5 as=lcmd*wm5 pd=(lcmd+wm5) ps=(lcmd+wm5)
m10 4 2 vdd vdd p12 l=lm5 w=wm5 ad=lcmd*wm5 as=lcmd*wm5 pd=(lcmd+wm5) ps=(lcmd+wm5)
m11 2 2 vdd vdd p12 l=lm6 w=wm6 ad=lcmd*wm6 as=lcmd*wm6 pd=(lcmd+wm6) ps=(lcmd+wm6)
m12 13 2 vdd vdd p12 l=lm6 w=wm6 ad=lcmd*wm6 as=lcmd*wm6 pd=(lcmd+wm6) ps=(lcmd+wm6)
m13 5 14 2 2 p12 l=lm7 w=wm7 ad=lcmd*wm7 as=lcmd*wm7 pd=(lcmd+wm7) ps=(lcmd+wm7)
m14 14 14 13 13 p12 l=lm7 w=wm7 ad=lcmd*wm7 as=lcmd*wm7 pd=(lcmd+wm7) ps=(lcmd+wm7)
m15 outn 7 3 3 p12 l=lm8 w=wm8 ad=lcmd*wm8 as=lcmd*wm8 pd=(lcmd+wm8) ps=(lcmd+wm8)
m16 vout 7 4 4 p12 l=lm8 w=wm8 ad=lcmd*wm8 as=lcmd*wm8 pd=(lcmd+wm8) ps=(lcmd+wm8)
r1 14 vss rb
vcm1 7 gnd vcm1
vcm2 8 gnd vcm2
.ends fco
