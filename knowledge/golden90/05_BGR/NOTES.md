# 05_BGR — Banba sub-1 V bandgap (SAED90 TT_12, VPNP x1 / x8)

**Status:** `golden_candidate` (book_check: 4 agree, 1 explainable_deviation, 0 disagree; `book_coverage: partial`). `accepted_golden` için senin onayın gerekir.

## DUT (`dut.inc`)
- `bgr_banba vdd vss vbias vref`: M1/M2/M3 PMOS (6u/2u) akım kaynakları, gate'leri op-amp çıkışı. Düğüm A: Q1 (VPNP area=1) ∥ R2; düğüm B: R1 + Q2 (VPNP area=8) ∥ R2; M3 → R3 → Vref. Q'ların collector'ı = substrate = vss.
- R1=7.5k, R2=100k, R3=50k **ideal direnç (TC=0)**. Poly direnç TC'si gerçek TC'yi değiştirir (belgelendi).
- **Op-amp yerel PMOS-girişli 5T** (`bgr_ota5`), `01_DA` kullanılmadı: VBE(125 C)=0.30 V, VBE(-40 C)=0.65 V; DA'nın NMOS girişi için VCM ≳ 0.65-0.7 V gerekir (F1) → 125 C'de ICMR dışı. vbias = 0.8 V ideal declared pin.
- Geri besleme polaritesi: vinp = B (R1 kolu), vinn = A (Q1 kolu). `.lstb` ile doğrulandı (PM = 60.9°, UGF = 17.4 MHz).
- Startup: zayıf uzun PMOS (`mpu`) ∥ akım-sense (`m4`+`rs` → `mn`) ile op-amp çıkışını `msu` ile çeker. **Bulgu:** negatif kontrol (`msu` devre dışı, `.ic` ile sıfır-akım durumu) bu devrede de başlıyor; yani sıfır-akım durumu bu op-amp ile DC-kararlı değil. Startup yine de bırakıldı (kaçak/gürültüye bağımlı olmamak için). Tam "kanıt" değil, gözlem.

## Tasarım iterasyonlarında bulunan düzeltmeler
1. İlk op-amp'ta 125 C'de VB−VA = 35 mV (Vref 0.895 V'a kaçtı): sebep op-amp çıkış tarafı pair cihazının (mpb) triode'a girmesi. Çözüm: pair W=60u, M1-M3 W=6u/L=2u (Vsg yüksek → gate daha düşük), vbias 0.6→0.8 V (tail doyuma geldi). Offset < 1 mV.
2. R1, TC'ye göre ayarlandı (7.5k); R3 = 50k ile Vref ≈ 0.62 V.

## Sonuçlar (golden.json'dan)
Vref = 0.6197 V, TC = 62.5 ppm/C (box, −40…125 C; hedef <50 ppm/C **sağlanmadı**, tepe ≈ 80 C), VBE1 = 0.515 V, IDD = 60 µA (P = 72 µW), line regulation 22 mV/V (3.5 %/V — zayıf), VDD_min (%99) = 0.97 V, PSRR 35.9 dB @1 kHz / 16.2 dB @1 MHz, PM = 60.9°, start-up settling 12.2 µs (10 µs rampa dahil), ramp sırasında +251 mV aşım. Tüm MOS −40/25/125 C'de doyumda (`op`, `op_hot`, `op_cold`).

## Book-check (kısmi)
Kitap: VT = kT/q (Sedra PDF p.180), VBE'nin ~−2 mV/°C eğimi (Sedra PDF p.937), ΔVBE = VT ln N, Weste/Harris PDF p.153 (vertical pnp). Banba denklemi kitapta yok (Banba et al., JSSC 1999 — dış kaynak, sayfa yok). ΔVBE, dVBE/dT, PTAT eğimi, Banba Vref formülü: agree. TC sıfır koşulu (ortalama eğim): tahmin 109 µV/K, sim 22 µV/K — iki terim ±1.2 mV/K ve birbirini götürüyor, bağıl hata anlamsız → explainable_deviation; nedeni ayrıştırılmadı (mirror Vds uyumsuzluğu/offset sıcaklık değişimi, VBE eğriliği).

## Sınırlar
Sadece TT, VDD=1.2 V; TC 62 ppm/C; line regulation zayıf; direnç TC yok; `vbias` ideal.
