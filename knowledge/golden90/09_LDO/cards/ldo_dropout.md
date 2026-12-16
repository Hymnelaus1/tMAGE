# ldo_dropout — Dropout

**Amaç:** Vout nominalin %1 altına indiğinde Vin-Vout, 5 mA.

## Setup kuralları
- Vout_nom=Vout(Vin=1.2 V,5 mA); Vin aşağıdan yukarı süpürülür, `cross=1`

## Çalışan tb: `tb_ldo_dropout.sp`

## .meas kalıbı
```
.meas dc vout_nom_v find v(vout) at=1.2
.meas dc vin_do_v when v(vout)='0.99*vout_nom_v' cross=1
.meas dc vdropout_v param='vin_do_v-0.99*vout_nom_v'
```

## Beklenen aralık (golden ± tol)
- `vout_nom_v`: 0.988305 .. 1.00827 V
- `vin_do_v`: 1.10207 .. 1.12434 V
- `vdropout_v`: 0.122899 .. 0.126899 V

## LLM pitfall'ları
- Tanım (%1, yük akımı) yazılmazsa "dropout" belirsiz.
