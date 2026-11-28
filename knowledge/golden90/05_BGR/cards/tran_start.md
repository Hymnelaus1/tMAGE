# tran_start — VDD rampı ve startup

**Amaç:** VDD 0→1.2 V / 10 µs; Vref final ve settling.

## Setup kuralları
- vdd ve vbias birlikte PWL ramp
- settle = max(last cross 0.99·Vfinal, last cross 1.01·Vfinal)
- Ramp sırasında Vref ~250 mV aşıyor (VDD ile birlikte yükselir)

## Çalışan tb: `tb_tran_start.sp`

## .meas kalıbı
```
.meas tran vref_final_v find v(vref) at=390u
.meas tran vref_max_v max v(vref) from=10u to=400u
.meas tran overshoot_mv param='(vref_max_v-vref_final_v)*1e3'
.meas tran t99_s when v(vref)='0.99*vref_final_v' cross=1
.meas tran t_hi_s when v(vref)='1.01*vref_final_v' cross=last
.meas tran t_lo_s when v(vref)='0.99*vref_final_v' cross=last
.meas tran t_settle_s param='max(t_lo_s,t_hi_s)'
.meas tran idd_final_a find i(vdd) at=390u
```

## Beklenen aralık (golden ± tol)
- `vref_final_v`: 0.613492 .. 0.625886 V
- `vref_max_v`: 0.861932 .. 0.879345 V
- `overshoot_mv`: 225.855 .. 276.045 mV
- `t99_s`: 6.01704e-06 .. 6.65041e-06 s
- `t_hi_s`: 1.15689e-05 .. 1.27867e-05 s
- `t_lo_s`: 6.01704e-06 .. 6.65041e-06 s
- `t_settle_s`: 1.15689e-05 .. 1.27867e-05 s
- `idd_final_a`: -6.116e-05 .. -5.87616e-05 A

## LLM pitfall'ları
- İlk geçiş (t99) ile settling aynı değil; `cross=last` kullan.
