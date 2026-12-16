# stb — Döngü kazancı / PM

**Amaç:** Op-amp çıkışında döngüyü kır.

## Setup kuralları
- `vbrk` dut içinde 0 V kaynak
- `.lstb mode=single vsource=xbgr.vbrk` + ayrı `.ac`
- PM>0 → negatif geri besleme

## Çalışan tb: `tb_stb.sp`

## .meas kalıbı
```
.meas lstb pm_deg phase_margin
.meas lstb ugf_hz unity_gain_freq
.meas lstb gm_db gain_margin
```

## Beklenen aralık (golden ± tol)
- `pm_deg`: 58.8817 .. 62.8817 deg
- `ugf_hz`: 1.65481e+07 .. 1.829e+07 Hz
- `gm_db`: 12.155 .. 13.155 dB

## LLM pitfall'ları
- Yanlış düğümde kırmak PM'yi anlamsız yapar.
- Faz -180'i geçmiyorsa `gain_margin` .meas "failed" olur.
