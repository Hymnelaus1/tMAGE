* 09_LDO psrr : small-signal vout/vin, AC 1 V on VIN, ILOAD = 1 mA, ref/bias held by ideal DC sources
* EXPECT_SAT: xl.xea.m0,xl.xea.m6,xl.xea.m2,xl.xea.m5
.option post=2 measdgt=7
.temp 25
.include '../common/saed90_tt12.inc'
.include 'dut.inc'
vin vin 0 1.2 ac 1
vbias vbias 0 0.5
vref vref 0 0.75
xl vin 0 vbias vref vout ldo_pmos
iload vout 0 1m
.op
.ac dec 20 1 1g
.meas ac vdb_1k find vdb(vout) at=1k
.meas ac vdb_100k find vdb(vout) at=100k
.meas ac vdb_1m find vdb(vout) at=1meg
.meas ac psrr_1k_db param='-vdb_1k'
.meas ac psrr_100k_db param='-vdb_100k'
.meas ac psrr_1m_db param='-vdb_1m'
.end
