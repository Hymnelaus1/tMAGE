# ldo_load — Load regulation

**Amaç:** ILOAD 0..5 mA.

## Setup kuralları
- `.dc iload 0 5m 0.1m`
- 0 mA'de bile ~80 µA (bleeder+divider)

## Çalışan tb: `tb_ldo_load.sp`

## .meas kalıbı
```
.meas dc vout_0ma_v find v(vout) at=0
.meas dc vout_1ma_v find v(vout) at=1m
.meas dc vout_5ma_v find v(vout) at=5m
.meas dc vout_4ma_v find v(vout) at=4m
.meas dc vout_0p2ma_v find v(vout) at=0.2m
.meas dc rout_5ma_ohm param='(vout_4ma_v-vout_5ma_v)/1m'
.meas dc rout_0ma_ohm param='(vout_0ma_v-vout_0p2ma_v)/0.2m'
.meas dc load_reg_mv_ma param='(vout_5ma_v-vout_0ma_v)/5*1e3'
.meas dc load_reg_pct param='(vout_5ma_v-vout_0ma_v)/vout_1ma_v*100'
.meas dc rout_cl_ohm param='abs(vout_5ma_v-vout_0ma_v)/5m'
```

## Beklenen aralık (golden ± tol)
- `vout_0ma_v`: 1.00125 .. 1.02148 V
- `vout_1ma_v`: 0.992621 .. 1.01267 V
- `vout_5ma_v`: 0.988305 .. 1.00827 V
- `vout_4ma_v`: 0.989311 .. 1.0093 V
- `vout_0p2ma_v`: 0.995525 .. 1.01564 V
- `rout_5ma_ohm`: 0.914502 .. 1.11772 ohm
- `rout_0ma_ohm`: 26.025 .. 31.8083 ohm
- `load_reg_mv_ma`: -2.87677 .. -2.35372 mV/mA
- `load_reg_pct`: -1.43458 .. -1.17375 %
- `rout_cl_ohm`: 2.35372 .. 2.87677 ohm

## LLM pitfall'ları
- İç bleeder olmadan 0 mA'de pass cihaz kapanamaz, Vout yükselir.
- Load reg. doğrusal değil (0-0.2 mA ≈ 29 ohm, 4-5 mA ≈ 1 ohm).
