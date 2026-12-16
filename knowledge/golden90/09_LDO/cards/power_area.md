# power_area — Iq

**Amaç:** Yüksüz besleme akımı.

## Setup kuralları
- `.dc vin 1.2 1.2 1`; Iq=-i(vin)

## Çalışan tb: `tb_power_area.sp`

## .meas kalıbı
```
.meas dc iq_a param='-iin_a'
.meas dc iin_a find i(vin) at=1.2
.meas dc pwr_w param='iq_a*1.2'
.meas dc vout_v find v(vout) at=1.2
```

## Beklenen aralık (golden ± tol)
- `iq_a`: 0.00023511 .. 0.000244707 A
- `iin_a`: -0.000244707 .. -0.00023511 A
- `pwr_w`: 0.000282132 .. 0.000293648 W
- `vout_v`: 1.00125 .. 1.02148 V

## LLM pitfall'ları
- Iq: EA tail (~136 µA) + bleeder (~67 µA) + divider (12.5 µA) dahil.
