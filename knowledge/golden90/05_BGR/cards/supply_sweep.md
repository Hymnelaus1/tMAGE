# supply_sweep — Line regulation ve minimum besleme

**Amaç:** Vref(VDD) 1.08-1.32 V; Vref'in %99 olduğu VDD.

## Setup kuralları
- `.dc vdd 0.6 1.4 0.01` (aşağıdan yukarı)
- vdd_min: `when v(vref)=0.99*vref_nom cross=1`

## Çalışan tb: `tb_supply_sweep.sp`

## .meas kalıbı
```
.meas dc vref_nom_v find v(vref) at=1.2
.meas dc vref_lo_v find v(vref) at=1.08
.meas dc vref_hi_v find v(vref) at=1.32
.meas dc line_reg_mv_v param='(vref_hi_v-vref_lo_v)/0.24*1e3'
.meas dc line_reg_pct_v param='(vref_hi_v-vref_lo_v)/vref_nom_v/0.24*100'
.meas dc vdd_min_v when v(vref)='0.99*vref_nom_v' cross=1
.meas dc vref_at_0p6_v find v(vref) at=0.6
```

## Beklenen aralık (golden ± tol)
- `vref_nom_v`: 0.613455 .. 0.625848 V
- `vref_lo_v`: 0.612159 .. 0.624526 V
- `vref_hi_v`: 0.617385 .. 0.629858 V
- `line_reg_mv_v`: 21.776 .. 22.2159 mV/V
- `line_reg_pct_v`: 3.51423 .. 3.58522 %/V
- `vdd_min_v`: 0.956411 .. 0.975732 V
- `vref_at_0p6_v`: 0.434224 .. 0.442996 V

## LLM pitfall'ları
- mV/V ve %/V ayrı birim.
- Min besleme tanımı (%99) yazılmazsa belirsiz.
