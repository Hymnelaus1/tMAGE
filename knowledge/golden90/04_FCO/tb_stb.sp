* 04_FCO stb: unity-gain follower loop stability with HSPICE .lstb (PRIMARY phase margin; Razavi 12.8.4 / Sedra 11.9)
* EXPECT_SAT: xota.mq1,xota.mq2,xota.mq3,xota.mq4,xota.mq5,xota.mq6,xota.mq7,xota.mq8,xota.mq9,xota.mq10,xota.mq11
* Loop broken by 0 V source vbrk between vout and vinn (follower, beta = 1). Probing in the real closed loop
* includes the loading of the feedback path, unlike manual open-loop (ac_loop) setups.
.option post=2 measdgt=7 nomod
.temp 25
.include '../common/saed90_tt12.inc'
.include 'dut.inc'
vdd vdd 0 1.2
vinp vinp 0 dc 0.75 ac 1
vbrk vout vinn 0
xota vdd 0 vinn vinp vout fco_sedra
cl vout 0 1p
.op
.ac dec 20 1k 10g
.lstb mode=single vsource=vbrk
.meas lstb pm_deg phase_margin
.meas lstb ugf_hz unity_gain_freq
.meas lstb gm_db gain_margin
.end
