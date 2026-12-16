# 03_TSO — two-stage Miller OTA (Sedra Fig. 13.1), SAED90 TT_12

**Status:** `golden_candidate` (book_checked; `accepted_golden` için senin onayın gerek) · Simulator HSPICE X-2025.06-SP2, 25 °C, VDD = 1.2 V.

## DUT (`dut.inc`, donduruldu — 10_BIO bunu include eder)
- `.subckt tso vinp vinn vout vdd vss ibias` (pin sırası zorunlu). Sedra numaralandırması: m1/m2 PMOS input pair (m1 gate = **vinn**, m2 gate = **vinp**), m3/m4 NMOS mirror (m3 diode), m5 PMOS tail, m6 NMOS CS 2. kat, m7 PMOS akım kaynağı, m8 PMOS bias diode.
- Bias: ideal **Ibias = 20 µA** `ibias` pininden vss'e çekilir (ideal element). Mirror oranları: m5/m8 = 2 (I5 = 40 µA), m7/m8 = 4 (I6 = I7 = 80 µA). Toplam ≈ 141 µA, 170 µW.
- Ölçüler (µm, L = 0.5 µm hepsinde): m1,m2 = 16 · m3,m4 = 4 · m5 = 16 · m6 = 16 · m7 = 32 · m8 = 8. Cc = 1 pF, Rz = 1.5 kΩ (ideal R/C, Rz > 1/gm6 = 0.77 kΩ → zero LHP), CL = 1 pF.
- **Sedra Eq. 9.144 (systematic offset koşulu):** (W/L)6/(W/L)4 = 4 = 2·(W/L)7/(W/L)5 → tam sağlanıyor; simüle Vos = 15.5 µV.
- VCM = 0.4 V. ICMR (saturation kenarları) 0.08–0.62 V; PMOS-input olduğu için ICMR düşük taraf — DA'nın (NMOS) 0.65–1.15 V aralığından farklı. Output swing ≈ 0.014–1.18 V (10 mV doğruluk kriteri).
- Sizing iterasyonu: ilk deneme m8 = 4 µm idi (|Vov5| = 0.23 V, ICMR üst sınırı 0.53 V); m8/m5/m7 ikiye katlanınca |Vov5| = 0.155 V, ICMR üstü 0.62 V oldu. NMOS aygıtlar moderate inversion'da (Vgs−Vth ≈ 44 mV) — HSPICE Vdsat (92 mV) > Sedra Vov.

## Golden metrikler (özet, tam liste `golden.json`)
A0 = 84.98 dB · fp1 = 2.36 kHz · UGF = 41.6 MHz · **PM (.lstb) = 82.1°** (ac_loop 82.8°) · GM = 26.6 dB · CMRR = 93.7 dB (100 Hz) · PSRR+ = 96.6 dB, PSRR− = 85.9 dB (100 Hz; 100 kHz'de 52.5 dB) · SR+ = 36.5, SR− = −40.0 V/µs · 1 % settling 13 ns · gain-of-2 hata −0.003 dB, BW 25.8 MHz · Vos = 15.5 µV · noise 277 nV/√Hz @1 kHz (flicker), 30.1 µVrms (1 Hz–100 kHz).

## Testbench düzeltmeleri (naif / LLM tarzı kurulumlara karşı)
1. **DC servo:** L = 1 kH / C = 1 kF HSPICE .ac'de yetersiz (1 Hz'te kazanç 59.7 dB okunuyor, gerçek 85.9 dB). 1 MH / 1 MF yakınsıyor ve `.lstb` LG0 (84.98 dB) ile eşleşiyor.
2. **PM:** birincil `stb` (.lstb); ac_loop'ta PM = 180 + faz(UGF). İkisi 0.65° farklı.
3. **CMRR / PSRR:** aynı DUT'tan bağımsız kopyalar (her birinin kendi Ibias'ı!) → Ad ve Acm aynı 1 V AC'den. Tek Ibias paylaşımı bias akımını yarıya indirir (ilk denemede 93.7 yerine 96.3 dB çıktı).
4. **Slew:** max dV/dt, giriş kenarından 2 ns sonra başlayan pencerede; kenardaki Cgd/Cc feedthrough 54 V/µs sahte tepe veriyor (sürekli eğim ≈ 34–36 V/µs). 20–80 % (32.4 V/µs) tMAGE tanımı ayrıca rapor edilir (F6).
5. **Noise:** HSPICE'ta `.meas noise` yok; `.meas ac ... par('inoise')` kullanılıyor.

## Book-check (Sedra 9.5.5, 9.6.1, 13.1, 2.7.2) — 17 agree, 8 explainable, 0 disagree
Önemli explainable: **PM** (formül 88.9°, sim 82.1°): Eq. 13.30'daki yaklaşık fp2 ve ek kutuplar (C1'li kesin fp2, mirror pole/zero, Rz–C1 kutbu) → rafine tahmin 84.2°. **CMRR** (87.7 vs 93.7 dB): Acm küçük terimlerin farkı; PMOS çiftinin gmb'si birinci dereceden (bulk'ı tail'e bağlayınca +9.7 dB) — kitap ihmal ediyor. **PSRR−** (89.9 vs 85.9 dB): Eq. 13.49 sadece Q6/Q7 bölücüsünü içerir. SR 20–80 %, ICMR/swing kenarları: kriter farkı (HSPICE Vdsat vs Vov; 10 mV doğruluk vs saturation kenarı).

## Sınırlar / açık noktalar
- Noise: üç kitapta MOS noise türetimi yok → book_check sadece 1/f eğim tutarlılığı (√10). Flicker 100 kHz'e kadar baskın (SAED90 model KF'si).
- PSRR− 100 kHz'de 52 dB: Cc, VSS'i çıkışa doğrudan kuplajlıyor (bilinen Miller OTA zayıflığı).
- Cc/Rz ideal; poly resistör/MIM kapasitör parazitikleri yok. Mismatch/corner/temperature taraması yok.
- `run_tso.sh` tüm tb'leri koşturur; sonra `book_check.py`, `gen_ref.py`.
