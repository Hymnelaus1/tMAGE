* 09_LDO stb_max : loop gain / phase margin, loop broken at EA output (vbrk, 0 V source inside dut), ILOAD=5m (+ ~67 uA internal bleeder)
* DC loop gain T0 is printed by HSPICE as loop_gain_at_min_freq(dB) in the .lis (parsed by book_check.py)
* EXPECT_SAT: xl.xea.m0,xl.xea.m6,xl.xea.m2,xl.xea.m5
.option post=2 measdgt=7
.temp 25
.include '../common/saed90_tt12.inc'
.include 'dut.inc'
vin vin 0 1.2
vbias vbias 0 0.5
vref vref 0 0.75
xl vin 0 vbias vref vout ldo_pmos
iload vout 0 5m
.op
.lstb mode=single vsource=xl.vbrk
.ac dec 20 0.01 1g
.meas lstb pm_deg phase_margin
.meas lstb ugf_hz unity_gain_freq
.end
