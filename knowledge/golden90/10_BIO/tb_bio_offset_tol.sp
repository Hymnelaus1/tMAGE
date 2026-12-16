* 10_BIO bio_offset_tol: 10 Hz differential test tone (0.2 mV pk diff = +-0.1 mV on each electrode; a bigger tone rectifies/compresses in the pseudo-resistor) plus a +-300 mV electrode DC offset step at t=25 s (the first 25 s let the TOhm pseudo-resistor nodes and the tone start-up settle) (1 ms edge).
*  xdp : +300 mV on elecp only (differential offset, worst case: 100x gain would be 30 V -> output clips)
*  xdn : -300 mV on elecp only
*  xcm : +300 mV on BOTH electrodes (common-mode offset, e.g. a shifted skin potential)
* Tran 0..50 s: HPF tau is ~0.1 s (fhp~1.6 Hz) but the pseudo-resistor is TOhm and non-linear after a large step, so 50 s is used to see full recovery.
* Windows: pre = 24..25 s, post = 49..50 s (10 cycles each); vmin/vmax_post use 47..50 s (after recovery). Tone gain = synchronous (sin/cos) detection of the 10 Hz component over 10 whole cycles / 0.2 mV (pk-pk is unusable: slow ~mV wobble of the TOhm nodes).
* Recovery time = time after the step (t=25 s) when vout re-enters the signal band (rises through 0.35 V after the negative clip, falls through 0.45 V after the positive clip).
* EXPECT_SAT: xdp.xota.m1,xdp.xota.m2,xdp.xota.m3,xdp.xota.m4,xdp.xota.m5,xdp.xota.m6,xdp.xota.m7,xdp.xota.m8,xdn.xota.m1,xdn.xota.m2,xdn.xota.m3,xdn.xota.m4,xdn.xota.m5,xdn.xota.m6,xdn.xota.m7,xdn.xota.m8,xcm.xota.m1,xcm.xota.m2,xcm.xota.m3,xcm.xota.m4,xcm.xota.m5,xcm.xota.m6,xcm.xota.m7,xcm.xota.m8,xrf.xota.m1,xrf.xota.m2,xrf.xota.m3,xrf.xota.m4,xrf.xota.m5,xrf.xota.m6,xrf.xota.m7,xrf.xota.m8
.option post=2 measdgt=7 abstol=1e-20 gmin=1e-20 reltol=1e-9 vntol=1e-9 itl1=500
.temp 25
.include '../common/saed90_tt12.inc'
.include 'dut.inc'
vdd vdd 0 1.2
vss vss 0 0
vref vref 0 0.4
* offset waveforms (relative to VREF)
vo_p op 0 pwl(0 0 25 0 25.001 0.3)
vo_n on 0 pwl(0 0 25 0 25.001 -0.3)
* differential-offset copy (+300 mV on elecp)
ibdp ibdp vss 20u
ep_dp epdp 0 vol='v(vref)+v(op)+0.1m*sin(6.283185307*10*time)'
en_dp endp 0 vol='v(vref)-0.1m*sin(6.283185307*10*time)'
xdp epdp endp vodp vdd vss vref ibdp bio
cldp vodp 0 1p
ibdn ibdn vss 20u
ep_dn epdn 0 vol='v(vref)+v(on)+0.1m*sin(6.283185307*10*time)'
en_dn endn 0 vol='v(vref)-0.1m*sin(6.283185307*10*time)'
xdn epdn endn vodn vdd vss vref ibdn bio
cldn vodn 0 1p
ibcm ibcm vss 20u
ep_cm epcm 0 vol='v(vref)+v(op)+0.1m*sin(6.283185307*10*time)'
en_cm encm 0 vol='v(vref)+v(op)-0.1m*sin(6.283185307*10*time)'
xcm epcm encm vocm vdd vss vref ibcm bio
clcm vocm 0 1p
* reference copy: same tone, NO offset step (the gain keeps creeping slowly as the TOhm nodes settle, so the step response is judged against this copy)
ibrf ibrf vss 20u
ep_rf eprf 0 vol='v(vref)+0.1m*sin(6.283185307*10*time)'
en_rf enrf 0 vol='v(vref)-0.1m*sin(6.283185307*10*time)'
xrf eprf enrf vorf vdd vss vref ibrf bio
clrf vorf 0 1p
.op
.tran 2m 50 
.meas tran vmin_post_dp_v min v(vodp) from=47 to=50
.meas tran vmax_post_dp_v max v(vodp) from=47 to=50
.meas tran vmean_post_dp_v avg v(vodp) from=47 to=50
.meas tran vmin_step_dp_v min v(vodp) from=25 to=50
.meas tran vmax_step_dp_v max v(vodp) from=25 to=50
.meas tran vmin_post_dn_v min v(vodn) from=47 to=50
.meas tran vmax_post_dn_v max v(vodn) from=47 to=50
.meas tran vmean_post_dn_v avg v(vodn) from=47 to=50
.meas tran vmin_step_dn_v min v(vodn) from=25 to=50
.meas tran vmax_step_dn_v max v(vodn) from=25 to=50
.meas tran vmin_post_cm_v min v(vocm) from=47 to=50
.meas tran vmax_post_cm_v max v(vocm) from=47 to=50
.meas tran vmean_post_cm_v avg v(vocm) from=47 to=50
.meas tran vmin_step_cm_v min v(vocm) from=25 to=50
.meas tran vmax_step_cm_v max v(vocm) from=25 to=50
.meas tran trec_dp_s when v(vodp)=0.35 rise=1 td=25.01
.meas tran trec_dn_s when v(vodn)=0.45 fall=1 td=25.01
.meas tran vdev_cm_v max par('abs(v(vocm)-0.4)') from=25.01 to=50
.meas tran vsat_dp_v min v(vodp) from=25 to=26
.meas tran vsat_dn_v max v(vodn) from=25 to=26
.meas tran isin_pre_dp_v integ par('(v(vodp)-v(vref))*sin(6.283185307*10*time)') from=24 to=25
.meas tran icos_pre_dp_v integ par('(v(vodp)-v(vref))*cos(6.283185307*10*time)') from=24 to=25
.meas tran tone_gain_pre_dp_v_v param='2*sqrt(isin_pre_dp_v*isin_pre_dp_v+icos_pre_dp_v*icos_pre_dp_v)/0.2m'
.meas tran isin_post_dp_v integ par('(v(vodp)-v(vref))*sin(6.283185307*10*time)') from=49 to=50
.meas tran icos_post_dp_v integ par('(v(vodp)-v(vref))*cos(6.283185307*10*time)') from=49 to=50
.meas tran tone_gain_post_dp_v_v param='2*sqrt(isin_post_dp_v*isin_post_dp_v+icos_post_dp_v*icos_post_dp_v)/0.2m'
.meas tran gain_vs_ref_dp_v_v param='tone_gain_post_dp_v_v/tone_gain_post_rf_v_v'
.meas tran gain_vs_pre_dp_v_v param='tone_gain_post_dp_v_v/tone_gain_pre_dp_v_v'
.meas tran isin_pre_dn_v integ par('(v(vodn)-v(vref))*sin(6.283185307*10*time)') from=24 to=25
.meas tran icos_pre_dn_v integ par('(v(vodn)-v(vref))*cos(6.283185307*10*time)') from=24 to=25
.meas tran tone_gain_pre_dn_v_v param='2*sqrt(isin_pre_dn_v*isin_pre_dn_v+icos_pre_dn_v*icos_pre_dn_v)/0.2m'
.meas tran isin_post_dn_v integ par('(v(vodn)-v(vref))*sin(6.283185307*10*time)') from=49 to=50
.meas tran icos_post_dn_v integ par('(v(vodn)-v(vref))*cos(6.283185307*10*time)') from=49 to=50
.meas tran tone_gain_post_dn_v_v param='2*sqrt(isin_post_dn_v*isin_post_dn_v+icos_post_dn_v*icos_post_dn_v)/0.2m'
.meas tran gain_vs_ref_dn_v_v param='tone_gain_post_dn_v_v/tone_gain_post_rf_v_v'
.meas tran gain_vs_pre_dn_v_v param='tone_gain_post_dn_v_v/tone_gain_pre_dn_v_v'
.meas tran isin_pre_cm_v integ par('(v(vocm)-v(vref))*sin(6.283185307*10*time)') from=24 to=25
.meas tran icos_pre_cm_v integ par('(v(vocm)-v(vref))*cos(6.283185307*10*time)') from=24 to=25
.meas tran tone_gain_pre_cm_v_v param='2*sqrt(isin_pre_cm_v*isin_pre_cm_v+icos_pre_cm_v*icos_pre_cm_v)/0.2m'
.meas tran isin_post_cm_v integ par('(v(vocm)-v(vref))*sin(6.283185307*10*time)') from=49 to=50
.meas tran icos_post_cm_v integ par('(v(vocm)-v(vref))*cos(6.283185307*10*time)') from=49 to=50
.meas tran tone_gain_post_cm_v_v param='2*sqrt(isin_post_cm_v*isin_post_cm_v+icos_post_cm_v*icos_post_cm_v)/0.2m'
.meas tran gain_vs_ref_cm_v_v param='tone_gain_post_cm_v_v/tone_gain_post_rf_v_v'
.meas tran gain_vs_pre_cm_v_v param='tone_gain_post_cm_v_v/tone_gain_pre_cm_v_v'
.meas tran isin_pre_rf_v integ par('(v(vorf)-v(vref))*sin(6.283185307*10*time)') from=24 to=25
.meas tran icos_pre_rf_v integ par('(v(vorf)-v(vref))*cos(6.283185307*10*time)') from=24 to=25
.meas tran tone_gain_pre_rf_v_v param='2*sqrt(isin_pre_rf_v*isin_pre_rf_v+icos_pre_rf_v*icos_pre_rf_v)/0.2m'
.meas tran isin_post_rf_v integ par('(v(vorf)-v(vref))*sin(6.283185307*10*time)') from=49 to=50
.meas tran icos_post_rf_v integ par('(v(vorf)-v(vref))*cos(6.283185307*10*time)') from=49 to=50
.meas tran tone_gain_post_rf_v_v param='2*sqrt(isin_post_rf_v*isin_post_rf_v+icos_post_rf_v*icos_post_rf_v)/0.2m'
.meas tran trec_dp_rel_s param='trec_dp_s-25'
.meas tran trec_dn_rel_s param='trec_dn_s-25'
.end
