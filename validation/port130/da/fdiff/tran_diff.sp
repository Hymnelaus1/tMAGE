* 
.option post=2 measdgt=7
.temp 25
.include '/home/hym/tmagev3/knowledge/golden90/common/saed90_tt12.inc'
.include '/home/hym/tmagev3/circuits/da130/wide_amp_fdiff_90.inc'
vdd vdd 0 1.2
vss vss 0 0
vin vinp 0 pulse 0.18 0.5 20n 100p 100p 200n 500n
vin2 vinn 0 pulse 0.5 0.18 20n 100p 100p 200n 500n
xdut vinp vinn vout vdd vss wide_amp_fdiff_90
cl vout 0 1e-12
cder vout dsn 1e-15
vder dsn 0 0
.tran 5p 450n
.meas tran vstart find v(vout) at=15n
.meas tran vend_r find v(vout) at=215n
.meas tran vend_f find v(vout) at=445n
.meas tran v20r param='vstart+0.2*(vend_r-vstart)'
.meas tran v80r param='vstart+0.8*(vend_r-vstart)'
.meas tran t20r when v(vout)=v20r rise=1 td=20n
.meas tran t80r when v(vout)=v80r rise=1 td=20n
.meas tran sr_pos_pk max par('i(vder)/1e-15') from=t20r to=t80r
.meas tran sr_pos_avg param='(v80r-v20r)/(t80r-t20r)'
.meas tran t80f when v(vout)=v80r fall=1 td=220n
.meas tran t20f when v(vout)=v20r fall=1 td=220n
.meas tran sr_neg_pk min par('i(vder)/1e-15') from=t80f to=t20f
.meas tran sr_neg_avg param='(v80r-v20r)/(t20f-t80f)'
.meas tran itail_r max par('abs(i(vss))') from=20n to=100n
.meas tran itail_f max par('abs(i(vss))') from=220n to=300n
.meas tran itail_0 find par('abs(i(vss))') at=15n
.end
