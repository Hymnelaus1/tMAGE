* 10_BIO bio_zin: input impedance per electrode from the source current (two copies, 1 V ac, the other electrode at VREF with ac 0).
*  xp: elecp driven  -> sees C1 into the virtual ground of the inverting input: |Z| ~ 1/(2 pi f C1)
*  xn: elecn driven  -> sees C1 in series with (C2 + Cin) at the non-inverting input (high-impedance side): |Z| ~ 1/(2 pi f Cseries)
* EXPECT_SAT: xp.xota.m1,xp.xota.m2,xp.xota.m3,xp.xota.m4,xp.xota.m5,xp.xota.m6,xp.xota.m7,xp.xota.m8,xn.xota.m1,xn.xota.m2,xn.xota.m3,xn.xota.m4,xn.xota.m5,xn.xota.m6,xn.xota.m7,xn.xota.m8
.option post=2 measdgt=7 abstol=1e-20 gmin=1e-20 reltol=1e-9 vntol=1e-9 itl1=500
.temp 25
.include '../common/saed90_tt12.inc'
.include 'dut.inc'
vdd vdd 0 1.2
vss vss 0 0
vref vref 0 0.4
ibp ibp vss 20u
ibn ibn vss 20u
vepp epp vref 0 ac 1
venp enp vref 0 ac 0
xp epp enp voutp vdd vss vref ibp bio
clp voutp 0 1p
vepn epn vref 0 ac 0
venn enn vref 0 ac 1
xn epn enn voutn vdd vss vref ibn bio
cln voutn 0 1p
.op
.ac dec 10 1 100k
.meas ac zin_elecp_10hz_ohm find par('1/im(vepp)') at=10
.meas ac zin_elecp_1khz_ohm find par('1/im(vepp)') at=1k
.meas ac zin_elecn_10hz_ohm find par('1/im(venn)') at=10
.meas ac zin_elecn_1khz_ohm find par('1/im(venn)') at=1k
.end
