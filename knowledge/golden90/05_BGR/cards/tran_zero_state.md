# tran_zero_state — Sıfır-akım durumu

**Amaç:** .ic ile sıfır-akım durumuna zorla; devre kendi başlamalı.

## Setup kuralları
- `.tran ... uic`, `.ic v(vg)=1.2 ...`

## Çalışan tb: `tb_tran_zero_state.sp`

## .meas kalıbı
```
.meas tran vref_final_v find v(vref) at=290u
```

## Beklenen aralık (golden ± tol)
- `vref_final_v`: 0.613412 .. 0.625804 V

## LLM pitfall'ları
- uic olmadan .ic etkisiz kalabilir.
