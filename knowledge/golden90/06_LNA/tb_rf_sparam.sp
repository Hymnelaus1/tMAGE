* 06_LNA rf_sparam: S-parameters, NF, stability with HSPICE .lin
* EXPECT_SAT: xlna.m1,xlna.m2,xlna.m3
* 2-port S-parameters with HSPICE .lin (port elements P1/P2, z0=50, dc=0); NF/NFmin from noisecalc=1.
* Stability: K from HSPICE k_stability_factor (verified vs hand calc). mu / mu' / |Delta| computed from S(r),S(i) in .meas expressions,
* because the built-in mu_stability_factor does NOT match the standard Edwards-Sinsky mu (reported as mu_hspice_min, not used).
* Re/Im{Zin} = 50*(1-|S11|^2)/|1-S11|^2 and 100*Im(S11)/|1-S11|^2.
.option post=2 measdgt=7 nomod
.temp 25
.include '../common/saed90_tt12.inc'
.include 'dut.inc'
vdd vdd 0 1.2
p1 rfin 0 port=1 z0=50 dc=0
p2 rfout 0 port=2 z0=50 dc=0
xlna vdd 0 rfin rfout lna_cs_casc
.op
.ac dec 400 100meg 10g
.lin noisecalc=1 sparcalc=1
.meas ac s11_db find s11(db) at=2.4g
.meas ac s21_db find s21(db) at=2.4g
.meas ac s12_db find s12(db) at=2.4g
.meas ac s22_db find s22(db) at=2.4g
.meas ac nf_db find nf at=2.4g
.meas ac nfmin_db find nfmin at=2.4g
.meas ac s21_pk_db max s21(db)
.meas ac f_s21_pk_hz when s21(db)=s21_pk_db
.meas ac s11_min_db min s11(db)
.meas ac f_s11_min_hz when s11(db)=s11_min_db
.meas ac mu_min min par('(1-(s11(r)**2+s11(i)**2))/(sqrt((s22(r)-((s11(r)*s22(r)-s11(i)*s22(i)-(s12(r)*s21(r)-s12(i)*s21(i)))*s11(r)+(s11(r)*s22(i)+s11(i)*s22(r)-(s12(r)*s21(i)+s12(i)*s21(r)))*s11(i)))**2+(s22(i)-((s11(r)*s22(i)+s11(i)*s22(r)-(s12(r)*s21(i)+s12(i)*s21(r)))*s11(r)-(s11(r)*s22(r)-s11(i)*s22(i)-(s12(r)*s21(r)-s12(i)*s21(i)))*s11(i)))**2)+s12(m)*s21(m))') from=100meg to=10g
.meas ac mup_min min par('(1-(s22(r)**2+s22(i)**2))/(sqrt((s11(r)-((s11(r)*s22(r)-s11(i)*s22(i)-(s12(r)*s21(r)-s12(i)*s21(i)))*s22(r)+(s11(r)*s22(i)+s11(i)*s22(r)-(s12(r)*s21(i)+s12(i)*s21(r)))*s22(i)))**2+(s11(i)-((s11(r)*s22(i)+s11(i)*s22(r)-(s12(r)*s21(i)+s12(i)*s21(r)))*s22(r)-(s11(r)*s22(r)-s11(i)*s22(i)-(s12(r)*s21(r)-s12(i)*s21(i)))*s22(i)))**2)+s12(m)*s21(m))') from=100meg to=10g
.meas ac delta_max max par('sqrt((s11(r)*s22(r)-s11(i)*s22(i)-(s12(r)*s21(r)-s12(i)*s21(i)))**2+(s11(r)*s22(i)+s11(i)*s22(r)-(s12(r)*s21(i)+s12(i)*s21(r)))**2)') from=100meg to=10g
.meas ac mu_hspice_min min mu_stability_factor from=100meg to=10g
.meas ac rezin_ohm find par('50*(1-(s11(r)**2+s11(i)**2))/((1-s11(r))**2+s11(i)**2)') at=2.4g
.meas ac imzin_ohm find par('50*2*s11(i)/((1-s11(r))**2+s11(i)**2)') at=2.4g
.meas ac rezin_res_ohm find par('50*(1-(s11(r)**2+s11(i)**2))/((1-s11(r))**2+s11(i)**2)') at=f_s11_min_hz
.meas ac f_3db_lo_hz when s21(db)='s21_pk_db-3' rise=1
.meas ac f_3db_hi_hz when s21(db)='s21_pk_db-3' fall=1
.meas ac bw_3db_hz param='f_3db_hi_hz-f_3db_lo_hz'
.meas ac f_zout_res_hz when par('100*s22(i)/((1-s22(r))**2+s22(i)**2)')=0 fall=1
.meas ac k_min min k_stability_factor from=100meg to=10g
.end
