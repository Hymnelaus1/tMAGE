# ldo_line — Line regulation

**Amaç:** Vin 1.1-1.32 V, ILOAD=1 mA.

## Setup kuralları
- 5 mA'de 1.1 V dropout'a girer; bu yüzden 1 mA

## Çalışan tb: `tb_ldo_line.sp`

## .meas kalıbı
```
.meas dc vout_nom_v find v(vout) at=1.2
.meas dc vout_1p1_v find v(vout) at=1.1
.meas dc vout_1p32_v find v(vout) at=1.32
.meas dc vg_1p1_v find v(xl.vg) at=1.1
.meas dc vg_1p32_v find v(xl.vg) at=1.32
.meas dc line_reg_mv_v param='(vout_1p32_v-vout_1p1_v)/0.22*1e3'
.meas dc line_reg_pct_v param='(vout_1p32_v-vout_1p1_v)/vout_nom_v/0.22*100'
```

## Beklenen aralık (golden ± tol)
- `vout_nom_v`: 0.992621 .. 1.01267 V
- `vout_1p1_v`: 0.99213 .. 1.01217 V
- `vout_1p32_v`: 0.992798 .. 1.01285 V
- `vg_1p1_v`: 0.682334 .. 0.696118 V
- `vg_1p32_v`: 0.942231 .. 0.961266 V
- `line_reg_mv_v`: 3.037 .. 3.09835 mV/V
- `line_reg_pct_v`: 0.302898 .. 0.309017 %/V

## LLM pitfall'ları
- 5 mA seçilirse 1.1 V'ta dropout nedeniyle yanlış büyük line reg çıkar.
