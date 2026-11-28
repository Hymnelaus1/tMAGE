# stb_min — Döngü PM (min yük)

**Amaç:** ILOAD=0.

## Setup kuralları
- `.lstb mode=single vsource=xl.vbrk`, `.ac dec 20 0.01 1g`
- DC loop gain HSPICE .lis'te `loop_gain_at_min_freq(dB)`

## Çalışan tb: `tb_stb_min.sp`

## .meas kalıbı
```
.meas lstb pm_deg phase_margin
.meas lstb ugf_hz unity_gain_freq
```

## Beklenen aralık (golden ± tol)
- `pm_deg`: 89.2921 .. 93.2921 deg
- `ugf_hz`: 1666.47 .. 1841.89 Hz

## LLM pitfall'ları
- 100 pF cap-less: PM ~0-5° (1-5 mA) kararsız; 1 µF harici ile PM>90°.
- `.alter` run_tb ile uyumsuz → min/max ayrı tb.
