# op_cold — -40 C bölge kontrolü

**Amaç:** Soğukta (VBE≈0.65 V) bölge kontrolü.

## Setup kuralları
- `.temp -40`

## Çalışan tb: `tb_op_cold.sp`

## .meas kalıbı
```
.meas dc vref_v find v(vref) at=1.2
.meas dc va_v find v(xbgr.na) at=1.2
.meas dc vb_v find v(xbgr.nb) at=1.2
.meas dc idd_a find i(vdd) at=1.2
```

## Beklenen aralık (golden ± tol)
- `vref_v`: 0.609021 .. 0.621325 V
- `va_v`: 0.647468 .. 0.660548 V
- `vb_v`: 0.648434 .. 0.661533 V
- `idd_a`: -6.84428e-05 .. -6.57588e-05 A

## LLM pitfall'ları
- Soğukta VA yükselir; PMOS çift tail headroomu azalır.
