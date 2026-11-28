# stb_max — Döngü PM (max yük)

**Amaç:** ILOAD=5 mA.

## Setup kuralları
- aynı, iload=5 mA

## Çalışan tb: `tb_stb_max.sp`

## .meas kalıbı
```
.meas lstb pm_deg phase_margin
.meas lstb ugf_hz unity_gain_freq
```

## Beklenen aralık (golden ± tol)
- `pm_deg`: 98.9185 .. 102.919 deg
- `ugf_hz`: 141594 .. 156499 Hz

## LLM pitfall'ları
- Tek yükte PM bakmak yetmez: UGF 1.7 kHz (0 mA) → 149 kHz (5 mA).
