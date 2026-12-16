* 03_TSO dc_transfer (output swing): inverting gain -1 (Rin=Rf=50k), inputs held at VCM so only the output limits.
* vout_ideal = 2*VCM - vin. Swing = vout range where |vout - vout_ideal| <= 10 mV.
* EXPECT_SAT: none
.option post=2 measdgt=7
.temp 25
.include '../common/saed90_tt12.inc'
.include 'dut.inc'
.param vcm=0.4
vdd vdd 0 1.2
vss vss 0 0
vref vinp 0 'vcm'
vin vin 0 0
ib ibias vss 20u
xa vinp vinn vout vdd vss ibias tso
rin vin vinn 50k
rf vinn vout 50k
cl vout 0 1p
.dc vin -0.4 0.8 0.005
.meas dc vout_max_v max v(vout)
.meas dc vout_min_v min v(vout)
.meas dc vout_hi_v find v(vout) when par('v(vout)-(2*vcm-v(vin))')=-10m cross=1
.meas dc vout_lo_v find v(vout) when par('v(vout)-(2*vcm-v(vin))')=10m cross=last
.end
