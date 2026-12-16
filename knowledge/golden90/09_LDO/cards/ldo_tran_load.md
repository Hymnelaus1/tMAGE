# ldo_tran_load — Yük adımı

**Amaç:** 0.1↔5 mA, 1 µs kenar.

## Setup kuralları
- pwl yük akımı
- Tepki monoton; settling ±1 mV bandına girişle ölçülür

## Çalışan tb: `tb_ldo_tran_load.sp`

## .meas kalıbı
```
.meas tran v_lo_pre_v find v(vout) at=99u
.meas tran v_hi_v find v(vout) at=299u
.meas tran v_lo_post_v find v(vout) at=599u
.meas tran vmin_v min v(vout) from=100u to=300u
.meas tran vmax_v max v(vout) from=300u to=600u
.meas tran undershoot_mv param='(v_hi_v-vmin_v)*1e3'
.meas tran undershoot_vs_pre_mv param='(v_lo_pre_v-vmin_v)*1e3'
.meas tran overshoot_mv param='(vmax_v-v_lo_post_v)*1e3'
.meas tran t_us_s when v(vout)='v_hi_v+0.001' cross=last from=100u to=300u
.meas tran t_settle_up_s param='t_us_s-101u'
.meas tran t_os_s when v(vout)='v_lo_post_v-0.001' cross=last from=300u to=600u
.meas tran t_settle_dn_s param='t_os_s-301u'
```

## Beklenen aralık (golden ± tol)
- `v_lo_pre_v`: 0.996974 .. 1.01712 V
- `v_hi_v`: 0.988305 .. 1.00827 V
- `v_lo_post_v`: 0.996974 .. 1.01711 V
- `vmin_v`: 0.988305 .. 1.00827 V
- `vmax_v`: 0.996974 .. 1.01712 V
- `undershoot_mv`: 0.00034615 .. 0.000423072 mV
- `undershoot_vs_pre_mv`: 7.88133 .. 9.63273 mV
- `overshoot_mv`: 9.427e-07 .. 1.15219e-06 mV
- `t_us_s`: 9.79083e-05 .. 0.000108214 s
- `t_settle_up_s`: 1.95835e-06 .. 2.16449e-06 s
- `t_os_s`: 0.000304216 .. 0.000336238 s
- `t_settle_dn_s`: 1.82656e-05 .. 2.01883e-05 s

## LLM pitfall'ları
- "%1 settling" burada anlamsız (dip 8.8 mV < 10 mV); band tanımını yaz.
- `cross=last` ve from/to pencereleri kullan.
