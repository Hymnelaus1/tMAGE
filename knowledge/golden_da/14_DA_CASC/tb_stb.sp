* 14_DA_CASC stb : unity-gain follower stability with .lstb (loop broken at vout->vinn by probe source)
* NOTE: .lstb reports lstb(ph) at the unity-gain freq = phase margin directly (cross-checked against the lis phase_margin line)
* EXPECT_SAT: xi0.m2,xi0.m0,xi0.m6,xi0.m1,xi0.m7,xi0.m3,xi0.m8,xi0.m4,xi0.m5
.option post=2 measdgt=7
.temp 25
.include '../common/saed90_tt12.inc'
.include 'dut.inc'
vdd vdd 0 1.2
vss vss 0 0
vbias vbias 0 0.5
vbn vbn 0 1.1
vbp vbp 0 0.61
vcm vinp 0 dc 0.79
vprobe vfb vout dc 0 ac 1
xi0 vbias vbn vbp vdd vfb vinp vout vss da_casc
cl vout 0 1p
.op
.ac dec 20 10 10g
.lstb mode=single vsource=vprobe
.probe ac lstb(db) lstb(ph)
.meas ac loopgain_10hz_db find par('lstb(db)') at=10
.meas ac ugf_hz when par('lstb(db)')=0 cross=1
.meas ac pm_deg find par('lstb(ph)') when par('lstb(db)')=0 cross=1
.meas lstb pm_deg_lis phase_margin
.end
