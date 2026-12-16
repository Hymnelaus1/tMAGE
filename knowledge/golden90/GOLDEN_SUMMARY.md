# tMAGE Golden90 — Sonuç Özeti (2026-11-26)

SAED90 `TT_12`, VDD 1.2 V, 25 °C, HSPICE X-2025.06-SP2. Plan: Opus 5.5 · Simülasyon + book-check: 5 × Sonnet 5.5 · Lead review + tekrar-koşu: Opus 5.5.
Ayrıntılar her klasörün `NOTES.md` dosyasında; makine-okunur özet `GOLDEN_INDEX.json`, tekrar-koşu raporu `REPRO_REPORT.json`.

## Doğrulama durumu

| Kontrol | Sonuç |
|---|---|
| Sıfırdan yeniden koşu (`tools/run_all.py --regen`) | 90/90 tb `ok`, 0 region violation |
| Üretici script'lerle golden yeniden üretimi | 286 metrik, **0 fark** |
| `ref_*.json` öz-tutarlılık (`tools/check_refs.py`) | 557 ölçüm, 0 aralık dışı, 0 eksik, pin sırası 10/10 doğru |
| Book-check | 94 agree · 35 explainable_deviation · **0 disagree** · 4 not_covered · 1 info |

Hepsi `golden_candidate`. `accepted_golden` için senin onayın gerekiyor.

## Topoloji × ana metrikler

| # | DUT | Ana golden değerler | Book cov. |
|---|---|---|---|
| 01 DA | **senin `diffamp_basic`'in (değişmedi)**, VCM 0.90 V | Ad 36.50 dB · BW 2.24 MHz · UGF 148.8 MHz · PM 87.8° · CMRR 74.5 dB · SR +149/−142 V/µs · Vos −3.98 mV · 195.5 µW | partial (noise) |
| 02 CM | basic + cascode NMOS, 20 µA | ratio 0.99996 / 0.99983 · Rout 1.16 MΩ / 248 MΩ · compliance 0.16 V / 0.52 V (sat.) | full |
| 03 TSO | Sedra Fig.13.1 Miller OTA | A0 85.0 dB · UGF 41.6 MHz · PM 82.1° · CMRR 93.7 dB · SR +36.5/−40.0 V/µs · Vos 15.5 µV | full |
| 04 FCO | Sedra Fig.13.10, wide-swing mirror | A0 62.0 dB · UGF 115.9 MHz · PM 80.2° · CMRR 87.5 dB · swing 0.17–0.97 V · 0.338 mW | full |
| 05 BGR | Banba, VPNP ×1/×8 | Vref 0.6197 V · TC 62.5 ppm/°C · line 22 mV/V · PSRR 35.9 dB @1 kHz · startup 12.2 µs | partial |
| 06 LNA | L-degenerated cascode, 2.4 GHz | S11 −18.6 · S21 19.8 · S12 −43.7 dB · NF 1.58 dB · µmin 1.017 · P1dB,in −13.4 dBm | partial |
| 07 COMP | StrongARM + SR latch, 500 MHz | delay 34.8–107 ps (Vid 100 mV–0.1 mV) · τ 10.2 ps · kickback 16.2 mV diff · 58.9 fJ/karar | full |
| 08 OSC | 5 × senin HW2 inverter'ın | f 9.768 GHz · Kvdd 6.43 GHz/V · tpd 10.0 ps · FO4 21.9 ps · 37.2 fJ/cycle | full |
| 09 LDO | PMOS pass + **senin DA'n error amp** | Vout 1.0026 V @1 mA · load −2.6 mV/mA · line 3.07 mV/V · dropout 0.125 V · PM 91–101° · PSRR 55 dB @1 kHz | partial |
| 10 BIO | Harrison tipi kapasitif FB, OTA = TSO | gain 39.87 dB · HPF 1.63 Hz · LPF 419 kHz · CMRR 77.3 dB (1 % C1 mismatch) · 28.8 µVrms (1 Hz–10 kHz) · NEF 132 | partial |

## tMAGE için bulgular (LLM pitfall / sistem düzeltmesi)

| # | Bulgu | tMAGE'e etkisi |
|---|---|---|
| F1 | Senin CC tb bias'ında (VCM 0.6 V) DA tail'i **triode**; CMRR 74.5 → 47.2 dB düşüyor, Ad ise "doğru görünüyor" | Bias spec'siz LLM tb'si sağlıklı görünür ama yanlıştır → `.op` region kontrolü zorunlu |
| F2 | Kitap formülleri `.op` gm/gds ile simülasyonu tutuyor (Ad: 36.55 vs 36.50 dB) | Book-check, LLM sonucunu hakemlemek için kullanılabilir |
| F3 | HSPICE `x` = 10⁶ son eki; Codex'in `run.py`'ı bunu okuyamıyor | tMAGE `engine/sim.py` parser'ı kontrol edilmeli |
| F4/F5 | catalog DA'yı "diode-loaded" diyor; portlarda `vbias` yok | catalog düzeltilmeli; `pin_order` zorunlu |
| F6 | SR: max dV/dt ≠ 20–80 % (DA: 149 vs 100 V/µs); türev penceresi kenardan sonra başlamalı (TSO'da 54 V/µs Cgd spike) | `tran_slew` tanımı netleşmeli |
| F7 | CM uyarımı 0.5 V ise ham `vdb` CMRR'ı 6 dB şişirir | normalizasyon kuralı |
| F8 | Kitaplarda LNA/NF, LDO, bandgap devre teorisi yok | bu üçü `partial` |
| F9 | 1 kH/1 kF DC servo yüksek-Ro OTA'larda gain'i düşürüyor (FCO 33 dB, TSO 59.7 dB) → 1 GH/1 GF | `ac_loop` taslağı güncellenmeli |
| F10 | HSPICE'ta `.meas noise` yok → `.meas ac ... inoise`; `.noise` satırında `dec` yok | prompt pitfall |
| F11 | `i(VDD)` negatif; bazı golden'lar |I| saklıyor | işaret kuralı açık yazılmalı |
| F12 | CMRR/PSRR ikiz DUT kopyaları **ayrı Ibias** ister (ortak Ibias akımı yarıya böler) | stimulus kuralı |
| F13 | HSPICE `q*` isimlerini BJT sayar → `mq1` | isimlendirme kuralı |
| F14 | HSPICE `mu_stability_factor` LNA'da 0.009 verdi (K = 6.5); µ S-parametrelerinden elle hesaplandı | built-in değere güvenme |

## Açık konular / riskler (dürüst liste)

- **Sadece TT / 25 °C** (DA'da temp yok; OSC ve BGR'de temp var). SAED90'da **mismatch/Monte-Carlo modeli yok** → random offset simüle edilemiyor.
- **BIO:** TSO gate leakage'ı (2.2 pA) TΩ pseudo-resistor'larla girişi ICMR dışına itiyor; her girişe **ideal 2.18 pA sink** eklendi (yapay). Pseudo-resistor `p12_hvt`. HPF 1.63 Hz (sub-Hz hedefi tutmadı). Sıkı `.op` toleransları zorunlu.
- **BGR:** TC 62.5 ppm/°C (< 50 hedefi tutmadı). Startup'sız sıfır-akım durumu tuzak olarak kanıtlanamadı (startup sigorta olarak duruyor). Op-amp senin DA'n değil: NMOS giriş 125 °C'de VBE = 0.30 V'u kapsamıyor.
- **LDO:** "0 mA" aslında iç bleeder ile ~80 µA. Line-regulation book-check'i yalnızca nitel. 1 µF + 0.2 Ω ESR harici kapasitör (cap-less PM ≈ 0°).
- **LNA:** ideal L/C (Q = 10 seri R) → NF iyimser; S21 tepesi 2.23 GHz (2.4 değil); IIP3, `.hb` ve corner'lar yok.
- **OSC:** phase noise (`.hbosc`) keyword hatasıyla yapılamadı (`08_OSC/osc_pn_draft_FAILED.txt`).
- **FCO:** ICMR üst sınırı 1.31–1.55 V > VDD: kitapla tutarlı ama thin-oxide güvenilirlik sınırını aşar → pratikte üst sınırı VDD al.
- **CM cascode:** headroom düzeltmesi sonrası Vov ≈ 0.05–0.06 V (moderate inversion); Rout kitaptan −16 %.
- **DA:** SR+ ≠ SR− nedeni yalnızca hipotez; noise kitap dışı.

## Tekrar koşmak için

```bash
cd ~/Desktop/tMAGE_Golden90
/usr/bin/python3 -I tools/run_all.py --regen     # tüm tb'ler + golden yeniden üretim + fark raporu
/usr/bin/python3 -I tools/check_refs.py          # ref_*.json öz-tutarlılık
/usr/bin/python3 -I tools/build_index.py         # GOLDEN_INDEX.json
/usr/bin/python3 -I 01_DA/sweep_icmr.py 0.3 1.2 0.01   # DA ICMR sweep (argümanlı)
```
VPN license must be up (VPN lisansı açık olmalı).
