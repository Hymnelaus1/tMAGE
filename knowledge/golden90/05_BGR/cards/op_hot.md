# op_hot — 125 C bölge kontrolü

**Amaç:** Sıcakta (VBE≈0.3 V) hiçbir cihazın doyumdan çıkmadığını göstermek.

## Setup kuralları
- `.temp 125`, aynı devre

## Çalışan tb: `tb_op_hot.sp`

## .meas kalıbı
```
.meas dc vref_v find v(vref) at=1.2
.meas dc va_v find v(xbgr.na) at=1.2
.meas dc vb_v find v(xbgr.nb) at=1.2
.meas dc idd_a find i(vdd) at=1.2
```

## Beklenen aralık (golden ± tol)
- `vref_v`: 0.6126 .. 0.624976 V
- `va_v`: 0.292705 .. 0.298618 V
- `vb_v`: 0.29253 .. 0.29844 V
- `idd_a`: -5.56221e-05 .. -5.34408e-05 A

## LLM pitfall'ları
- Sadece 25 C op bakmak yetmez: PMOS çift sıcakta triode eşiğine yaklaşır (ilk tasarımda mpb Vsd 0.09 V ~ vdsat, offset 35 mV oldu).
