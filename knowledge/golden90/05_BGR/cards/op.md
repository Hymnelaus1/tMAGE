# op — Banba BGR operating point

**Amaç:** Vref, VBE1, VB-VA offset, besleme akımı; tüm MOS doyumda.

## Setup kuralları
- `xbgr vdd 0 vbias vref bgr_banba` (pin sırası dut.inc başlığında)
- vbias=0.8 V declared bias pini, VDD=1.2 V
- `--expect-sat`: m1,m2,m3 ve op-amp 5 cihazı
- `.dc vdd 1.2 1.2 1` + `.meas dc ... find ... at=1.2` ile .op değerlerini .meas olarak al

## Çalışan tb: `tb_op.sp`

## .meas kalıbı
```
.meas dc vref_v find v(vref) at=1.2
.meas dc va_v find v(xbgr.na) at=1.2
.meas dc vb_v find v(xbgr.nb) at=1.2
.meas dc ve_v find v(xbgr.ne) at=1.2
.meas dc vg_v find v(xbgr.vg) at=1.2
.meas dc idd_a find i(vdd) at=1.2
```

## Beklenen aralık (golden ± tol)
- `vref_v`: 0.613455 .. 0.625848 V
- `va_v`: 0.509698 .. 0.519994 V
- `vb_v`: 0.510378 .. 0.520689 V
- `ve_v`: 0.456418 .. 0.465638 V
- `vg_v`: 0.588369 .. 0.600255 V
- `idd_a`: -6.11581e-05 .. -5.87597e-05 A

## LLM pitfall'ları
- vbias=0.6 V seçersen op-amp tail (mt) triode olur (denendi: vds -0.18 < vdsat -0.31).
- Op-amp polaritesi: vinp=B düğümü (R1 kolu), vinn=A (Q1 kolu); ters bağlarsan pozitif geri besleme.
- Q2 area=8 unutulursa ΔVBE=0.
