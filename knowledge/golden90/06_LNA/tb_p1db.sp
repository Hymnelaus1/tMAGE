* 06_LNA p1db: single-tone 2.4 GHz compression, 12 parallel LNA instances at different available input powers (.tran)
* EXPECT_SAT: none
* Pavs = Vs_pk^2/(8*50) -> Vs_pk = sqrt(8*50*Pavs). Output fundamental amplitude from .meas integrals (Is, Ic) of v(rfout)*sin/cos over
* (accurate=1 reltol=1e-5 is REQUIRED: default tolerances under-estimate the small-signal gain by 0.6 dB vs .lin S21)
* 24 whole cycles (20-30 ns, after start-up): A = (2/T)*sqrt(Is^2+Ic^2).  Transducer gain G = 20log10(2A/Vs_pk) (same definition as S21).
.option post=2 measdgt=7 nomod
.temp 25
.include '../common/saed90_tt12.inc'
.include 'dut.inc'
vdd vdd 0 1.2
* ---- instance 0: Pavs = -40 dBm, Vs_pk = 0.00632456 V
vs0 src0 0 dc 0 sin(0 0.00632456 2.4g)
rs0 src0 in0 50
rl0 out0 0 50
x0 vdd 0 in0 out0 lna_cs_casc
* ---- instance 1: Pavs = -30 dBm, Vs_pk = 0.02 V
vs1 src1 0 dc 0 sin(0 0.02 2.4g)
rs1 src1 in1 50
rl1 out1 0 50
x1 vdd 0 in1 out1 lna_cs_casc
* ---- instance 2: Pavs = -24 dBm, Vs_pk = 0.0399052 V
vs2 src2 0 dc 0 sin(0 0.0399052 2.4g)
rs2 src2 in2 50
rl2 out2 0 50
x2 vdd 0 in2 out2 lna_cs_casc
* ---- instance 3: Pavs = -20 dBm, Vs_pk = 0.0632456 V
vs3 src3 0 dc 0 sin(0 0.0632456 2.4g)
rs3 src3 in3 50
rl3 out3 0 50
x3 vdd 0 in3 out3 lna_cs_casc
* ---- instance 4: Pavs = -18 dBm, Vs_pk = 0.0796214 V
vs4 src4 0 dc 0 sin(0 0.0796214 2.4g)
rs4 src4 in4 50
rl4 out4 0 50
x4 vdd 0 in4 out4 lna_cs_casc
* ---- instance 5: Pavs = -16 dBm, Vs_pk = 0.100237 V
vs5 src5 0 dc 0 sin(0 0.100237 2.4g)
rs5 src5 in5 50
rl5 out5 0 50
x5 vdd 0 in5 out5 lna_cs_casc
* ---- instance 6: Pavs = -15 dBm, Vs_pk = 0.112468 V
vs6 src6 0 dc 0 sin(0 0.112468 2.4g)
rs6 src6 in6 50
rl6 out6 0 50
x6 vdd 0 in6 out6 lna_cs_casc
* ---- instance 7: Pavs = -14 dBm, Vs_pk = 0.126191 V
vs7 src7 0 dc 0 sin(0 0.126191 2.4g)
rs7 src7 in7 50
rl7 out7 0 50
x7 vdd 0 in7 out7 lna_cs_casc
* ---- instance 8: Pavs = -13 dBm, Vs_pk = 0.141589 V
vs8 src8 0 dc 0 sin(0 0.141589 2.4g)
rs8 src8 in8 50
rl8 out8 0 50
x8 vdd 0 in8 out8 lna_cs_casc
* ---- instance 9: Pavs = -12 dBm, Vs_pk = 0.158866 V
vs9 src9 0 dc 0 sin(0 0.158866 2.4g)
rs9 src9 in9 50
rl9 out9 0 50
x9 vdd 0 in9 out9 lna_cs_casc
* ---- instance 10: Pavs = -11 dBm, Vs_pk = 0.17825 V
vs10 src10 0 dc 0 sin(0 0.17825 2.4g)
rs10 src10 in10 50
rl10 out10 0 50
x10 vdd 0 in10 out10 lna_cs_casc
* ---- instance 11: Pavs = -10 dBm, Vs_pk = 0.2 V
vs11 src11 0 dc 0 sin(0 0.2 2.4g)
rs11 src11 in11 50
rl11 out11 0 50
x11 vdd 0 in11 out11 lna_cs_casc
.option accurate=1 reltol=1e-5
.tran 1p 30n
.meas tran is0_v integ par('v(out0)*sin(2*3.14159265358979*2.4g*time)') from=20n to=30n
.meas tran ic0_v integ par('v(out0)*cos(2*3.14159265358979*2.4g*time)') from=20n to=30n
.meas tran a0_v param='2/10n*sqrt(is0_v*is0_v+ic0_v*ic0_v)'
.meas tran is1_v integ par('v(out1)*sin(2*3.14159265358979*2.4g*time)') from=20n to=30n
.meas tran ic1_v integ par('v(out1)*cos(2*3.14159265358979*2.4g*time)') from=20n to=30n
.meas tran a1_v param='2/10n*sqrt(is1_v*is1_v+ic1_v*ic1_v)'
.meas tran is2_v integ par('v(out2)*sin(2*3.14159265358979*2.4g*time)') from=20n to=30n
.meas tran ic2_v integ par('v(out2)*cos(2*3.14159265358979*2.4g*time)') from=20n to=30n
.meas tran a2_v param='2/10n*sqrt(is2_v*is2_v+ic2_v*ic2_v)'
.meas tran is3_v integ par('v(out3)*sin(2*3.14159265358979*2.4g*time)') from=20n to=30n
.meas tran ic3_v integ par('v(out3)*cos(2*3.14159265358979*2.4g*time)') from=20n to=30n
.meas tran a3_v param='2/10n*sqrt(is3_v*is3_v+ic3_v*ic3_v)'
.meas tran is4_v integ par('v(out4)*sin(2*3.14159265358979*2.4g*time)') from=20n to=30n
.meas tran ic4_v integ par('v(out4)*cos(2*3.14159265358979*2.4g*time)') from=20n to=30n
.meas tran a4_v param='2/10n*sqrt(is4_v*is4_v+ic4_v*ic4_v)'
.meas tran is5_v integ par('v(out5)*sin(2*3.14159265358979*2.4g*time)') from=20n to=30n
.meas tran ic5_v integ par('v(out5)*cos(2*3.14159265358979*2.4g*time)') from=20n to=30n
.meas tran a5_v param='2/10n*sqrt(is5_v*is5_v+ic5_v*ic5_v)'
.meas tran is6_v integ par('v(out6)*sin(2*3.14159265358979*2.4g*time)') from=20n to=30n
.meas tran ic6_v integ par('v(out6)*cos(2*3.14159265358979*2.4g*time)') from=20n to=30n
.meas tran a6_v param='2/10n*sqrt(is6_v*is6_v+ic6_v*ic6_v)'
.meas tran is7_v integ par('v(out7)*sin(2*3.14159265358979*2.4g*time)') from=20n to=30n
.meas tran ic7_v integ par('v(out7)*cos(2*3.14159265358979*2.4g*time)') from=20n to=30n
.meas tran a7_v param='2/10n*sqrt(is7_v*is7_v+ic7_v*ic7_v)'
.meas tran is8_v integ par('v(out8)*sin(2*3.14159265358979*2.4g*time)') from=20n to=30n
.meas tran ic8_v integ par('v(out8)*cos(2*3.14159265358979*2.4g*time)') from=20n to=30n
.meas tran a8_v param='2/10n*sqrt(is8_v*is8_v+ic8_v*ic8_v)'
.meas tran is9_v integ par('v(out9)*sin(2*3.14159265358979*2.4g*time)') from=20n to=30n
.meas tran ic9_v integ par('v(out9)*cos(2*3.14159265358979*2.4g*time)') from=20n to=30n
.meas tran a9_v param='2/10n*sqrt(is9_v*is9_v+ic9_v*ic9_v)'
.meas tran is10_v integ par('v(out10)*sin(2*3.14159265358979*2.4g*time)') from=20n to=30n
.meas tran ic10_v integ par('v(out10)*cos(2*3.14159265358979*2.4g*time)') from=20n to=30n
.meas tran a10_v param='2/10n*sqrt(is10_v*is10_v+ic10_v*ic10_v)'
.meas tran is11_v integ par('v(out11)*sin(2*3.14159265358979*2.4g*time)') from=20n to=30n
.meas tran ic11_v integ par('v(out11)*cos(2*3.14159265358979*2.4g*time)') from=20n to=30n
.meas tran a11_v param='2/10n*sqrt(is11_v*is11_v+ic11_v*ic11_v)'
.end
