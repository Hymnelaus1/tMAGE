# power_area — Güç

**Amaç:** IDD ve P=VDD·IDD.

## Setup kuralları
- `.dc vdd 1.2 1.2 1`
- i(vdd) negatif işaretli; abs al

## Çalışan tb: `tb_power_area.sp`

## .meas kalıbı
```
.meas dc idd_a find i(vdd) at=1.2
.meas dc pwr_w param='-idd_a*1.2'
.meas dc vref_v find v(vref) at=1.2
```

## Beklenen aralık (golden ± tol)
- `idd_a`: -6.11581e-05 .. -5.87597e-05 A
- `pwr_w`: 7.05117e-05 .. 7.33897e-05 W
- `vref_v`: 0.613455 .. 0.625848 V

## LLM pitfall'ları
- Alan dut.inc'ten W·L toplamı (ideal dirençler hariç).
