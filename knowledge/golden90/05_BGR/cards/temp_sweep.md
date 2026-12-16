# temp_sweep — Sıcaklık süpürmesi / box-method TC

**Amaç:** Vref(T), TC ppm/C.

## Setup kuralları
- `.dc temp -40 125 5`
- TC=(Vmax-Vmin)/(Vref(25C)·165)·1e6

## Çalışan tb: `tb_temp_sweep.sp`

## .meas kalıbı
```
.meas dc vref_max_v max v(vref)
.meas dc vref_min_v min v(vref)
.meas dc vref_25c_v find v(vref) at=25
.meas dc vref_m40c_v find v(vref) at=-40
.meas dc vref_125c_v find v(vref) at=125
.meas dc vref_tc_ppm_c param='(vref_max_v-vref_min_v)/(vref_25c_v*165)*1e6'
.meas dc vbe1_25c_v find v(xbgr.na) at=25
.meas dc vbe1_m40c_v find v(xbgr.na) at=-40
.meas dc vbe1_125c_v find v(xbgr.na) at=125
.meas dc vref_tmin_c when v(vref)=vref_min_v
.meas dc vref_tmax_c when v(vref)=vref_max_v
```

## Beklenen aralık (golden ± tol)
- `vref_max_v`: 0.61535 .. 0.627782 V
- `vref_min_v`: 0.609021 .. 0.621325 V
- `vref_25c_v`: 0.613455 .. 0.625848 V
- `vref_m40c_v`: 0.609021 .. 0.621325 V
- `vref_125c_v`: 0.6126 .. 0.624976 V
- `vref_tc_ppm_c`: 56.2758 .. 68.7815 ppm/C
- `vbe1_25c_v`: 0.509698 .. 0.519994 V
- `vbe1_m40c_v`: 0.647468 .. 0.660548 V
- `vbe1_125c_v`: 0.292705 .. 0.298618 V
- `vref_tmin_c`: -44 .. -36 C
- `vref_tmax_c`: 72 .. 88 C

## LLM pitfall'ları
- Dirençler ideal (TC=0); poly direnç TC'yi değiştirir.
- Tepe ~80 C (parabolik); sadece uç noktalara bakma, min/max .meas kullan.
