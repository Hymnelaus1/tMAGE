* 04_FCO noise: input-referred voltage noise density (open-loop with DC servo, source vinp -> output gain = Ad)
* EXPECT_SAT: xota.mq1,xota.mq2,xota.mq3,xota.mq4,xota.mq5,xota.mq6,xota.mq7,xota.mq8,xota.mq9,xota.mq10,xota.mq11
* inoise = onoise / |Ad|; 1 Hz - 100 kHz and 1 Hz - 10 MHz integrals computed from the noise PSD (v^2/Hz).
.option post=2 measdgt=7 nomod
.temp 25
.include '../common/saed90_tt12.inc'
.include 'dut.inc'
vdd vdd 0 1.2
vinp vinp 0 dc 0.75 ac 1
lfb vout nx 1g
cfb nx 0 1g
xota vdd 0 nx vinp vout fco_sedra
cl vout 0 1p
.op
.ac dec 20 1 100meg
.noise v(vout) vinp 20
.meas ac inoise_1k_v_rthz find inoise at=1k
.meas ac onoise_1k_v_rthz find onoise at=1k
.meas ac inoise_100k_v_rthz find inoise at=100k
.meas ac inoise_10_v_rthz find inoise at=10
.meas ac inoise_10meg_v_rthz find inoise at=10meg
.meas ac inoise_1meg_v_rthz find inoise at=1meg
.meas ac inpsd_int_100k_v2 integ par('inoise*inoise') from=1 to=100k
.meas ac inoise_int_100k_vrms param='sqrt(inpsd_int_100k_v2)'
.meas ac inpsd_int_10k_v2 integ par('inoise*inoise') from=1 to=10k
.meas ac inoise_int_10k_vrms param='sqrt(inpsd_int_10k_v2)'
.end
