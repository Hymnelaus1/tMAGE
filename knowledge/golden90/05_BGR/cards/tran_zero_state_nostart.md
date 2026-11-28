# tran_zero_state_nostart — Negatif kontrol

**Amaç:** Startup devresi (msu) devre dışı (`su_m=1e-6`).

## Setup kuralları
- subckt parametresi `su_m`

## Çalışan tb: `tb_tran_zero_state_nostart.sp`

## .meas kalıbı
```
.meas tran vref_final_v find v(vref) at=290u
```

## Beklenen aralık (golden ± tol)
- `vref_final_v`: 0.613418 .. 0.62581 V

## LLM pitfall'ları
- Bu devrede startup olmadan da başlıyor (bulgu); gerçek donanımda sıfır nokta kaçak/gürültüyle ayrılır, startup yine de tutuldu.
