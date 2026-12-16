# op — LDO operating point

**Amaç:** Vout ve bölgeler, ILOAD=1 mA.

## Setup kuralları
- vref=0.75 V, vbias=0.5 V, Vin=1.2 V
- `xl vin 0 vbias vref vout ldo_pmos`
- EXPECT_SAT: EA m0,m2,m5,m6 (m4 hafif yükte triode kenarı; pass cihaz 5 mA'de triode kenarı)

## Çalışan tb: `tb_op.sp`

## .meas kalıbı
```
.meas dc vout_v find v(vout) at=1.2
.meas dc vg_v find v(xl.vg) at=1.2
.meas dc iin_a find i(vin) at=1.2
```

## Beklenen aralık (golden ± tol)
- `vout_v`: 0.992621 .. 1.01267 V
- `vg_v`: 0.811256 .. 0.827645 V
- `iin_a`: -0.00126386 .. -0.0012143 A

## LLM pitfall'ları
- Feedback düğümünü vinn'e bağlamak pozitif geri besleme (PMOS pass tersler): fb → vinp.
- dut zaten `../01_DA/dut.inc` include eder.
