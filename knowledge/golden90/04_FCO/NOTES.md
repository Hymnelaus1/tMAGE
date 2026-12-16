# 04_FCO — folded-cascode OTA (Sedra 13.2) golden notları

**Status:** `golden_candidate` (tüm 9 tb `status: ok`, `region_violations` boş, book-check'te `disagree` yok; `accepted_golden` için kullanıcı onayı gerekir).
**Book coverage:** full (Gm, Ro, A0, ft, fp, SR, ICMR, swing, power); CMRR yalnızca varsayıma bağlı (Sedra 9.3 mismatch formu); **PSRR ve noise için kitaplarda formül yok** (`not_covered`).

## DUT ve bias
- `dut.inc` = `fco_sedra`, pin sırası `vdd vss vinn vinp vout`. Sedra Fig. 13.10 numaralaması: Q1,Q2 NMOS giriş çifti (Q1=vinp), Q11 tail, Q9,Q10 PMOS katlama akım kaynakları (IB), Q3,Q4 PMOS cascode, Q5-Q8 wide-swing NMOS cascode mirror (Fig. 13.13b: Q5,Q6 gate = VBIAS4 = Vt+2Vov, Q7,Q8 gate = Q5 drain). Çıkış Q4/Q6 drain'i. HSPICE'ta `q*` BJT olduğu için eleman adları `mq1..mq11`.
- **Tek ideal Ibias = 20 µA (subckt içinde)**; VBIAS1-4 on-chip diode/mirror ağından: tail = 6x mirror (117 µA), IB = 5x (100 µA), VBIAS1 = diode mpd (Vsg = Vt+Vov3+Vov9 hedefi, W/L elle ayarlı), VBIAS4 = diode mn3 (Vt+2Vov). Bias ağı 82 µA çeker (toplam 282 µA, 0.338 mW).
- Sizing: tüm L = 0.3 µm; Q1,Q2 W=4 µm·nf2, Q3,Q4 12 µm, Q5-Q8 4 µm, Q9,Q10 12 µm×5. **Frozen**. Op (VCM 0.75 V): Id(Q1,Q2) = 59 µA, Id(Q3-Q8) = 41.5 µA, gm1 = 796 µS, Vov ≈ 0.1-0.16 V, Q7/Q8 Vds = 0.16 V (Vdsat 0.096 V). İlk deneme tüm Q9/Q10 ve Q7/Q8'i triode kenarında buldu (HSPICE `region` "Saturation" diyor ama gds 100-300 µS): `gds` kontrol edilip bias network (mpd, mn3, Q9 genişliği) iteratif düzeltildi.
- Ideal elemanlar: Ibias, CL 1 pF, giriş/VCM kaynakları, **DC servo L = 1 GH / C = 1 GF** (ac_loop, cmrr, psrr, noise), dc_transfer'de 2 MΩ dirençler.

## Golden metrikler (VCM 0.75 V)
A0 62.04 dB · BW_3dB 92.0 kHz · UGF 115.9 MHz · PM 80.1° (open-loop) / **80.24° (.lstb, birincil)**, GM 27.0 dB · Ad 62.04 dB, Acm −25.50 dB, **CMRR 87.5 dB** (1 Hz-1 MHz düz) · PSRR+ 67.7 / PSRR− 69.5 dB (1 kHz) · SR+ 102.8 / SR− 96.6 V/µs (max dV/dt; 20-80 %: 89.2 / 86.1), 1 % settling 6.5 / 8.3 ns · ICMR (sat.) 0.580–1.547 V, ICMR (5 mV hata) 0.366–1.311 V · çıkış swing 0.171–0.970 V · noise 450 nV/√Hz @1 kHz, 46 nV/√Hz @100 kHz, 12.2 nV/√Hz @10 MHz, 48.4 µVrms (1 Hz-100 kHz) · Idd 282 µA, P 0.338 mW, gate alanı 63.4 µm².

## Tanım/tb düzeltmeleri (naive/LLM kurulumlarına karşı)
1. **DC servo büyüklüğü:** ROADMAP'teki L=1 kH/C=1 kF bu OTA için yetersiz: Ro ≈ 1.6 MΩ olduğundan 10 Hz'de L (63 kΩ) çıkışı yükleyip A0'ı 33 dB gösteriyor (gerçek 62 dB). L = C = 1e9 ve AC 0.1-1 Hz'den başlıyor.
2. VCM = 0.75 V: ICMR alt sınırı Vgs1+Vdsat11 ≈ 0.58-0.62 V olduğundan 0.6 V tail'i triode kenarına koyar (DA'daki F1'in benzeri).
3. Slew: SR = **IB/CL** (Q9/Q10 akımı; tail I = 117 µA değil). Birincil max dV/dt (`i(CL)/CL`), 20-80 % ~%11 düşük (F6).
4. ICMR iki tanımla: kitap (Q11/Q1 saturation: `lv10()` = Vdsat) ve 5 mV çıkış-hatası. Follower sweep tek başına ICMR ve swing'i karıştırır (0.346-1.005 V); ICMR için çıkış 0.6 V'ta sabit tutan inverting düzen (C), swing için girişleri sabit tutan inverting kazanç −1 (B) kullanıldı. 100 kΩ geri besleme direnci çıkışı yükler (%3 kazanç hatası), 20 MΩ BSIM4 gate leakage'ı nedeniyle 10 mV offset yapar → 2 MΩ.
   - **Lead review notu:** ICMR üst sınırı (1.547 V sat., 1.311 V 5 mV kriteri) VDD = 1.2 V'un üstünde. Sedra 13.2.2 ile tutarlı (NMOS girişli folded cascode'da `VCMmax = VDD − Vov + Vtn`), ama bu yalnızca modelin söylediği; n12/p12 1.2 V thin-oxide cihazlar ve gate'e VDD'den (nominal +%10 = 1.32 V) yüksek gerilim güvenilirlik sınırını aşar. tMAGE kullanımında **pratik ICMR üst sınırı VDD (1.2 V)** alınmalı; 1.3–1.55 V yalnızca kitap-doğrulama amaçlı bilgi değeridir.
5. CMRR/PSRR: aynı deck'te ayrı özdeş DUT'lar, 1 V normalizasyon; PSRR− için CL AC-toprağa (VSS'e bağlanırsa HF PSRR− 41 dB'e çöker, tb artifact).
6. Noise: `.noise` + `.ac`, `.meas ac ... find inoise`; integral için `integ par('inoise*inoise')` + sqrt.
7. `.meas` içinde başka bir `.meas` sonucuna referans veren ifade (sweep sırasında bilinmiyor) sessizce "failed" döner → E-source hata düğümleri.

## Book-check (23 satır: 15 agree, 5 explainable, 0 disagree, 2 not_covered, 1 info_only)
- Ro/A0/fp/ft: Sedra formülleri (13.56-13.69) A0'ı −1.6 dB, ft'yi +8 %, fp'yi +24 % farkla veriyor; **body effect** (Q4/Q6'da gmb, Ro +%19) ve **katlama düğümünde sinyal kaybı** (gds2+gds10)/(gm4+gmb4) = %6.9 ekleyince A0 61.34 dB (−0.7 dB), ft −1.5 %, fp −8.8 %.
- PM: Sedra yalnızca "non-dominant pole >> ft" der; standart cascode pol tahmini (folding düğümü 0.88 GHz, mirror düğümü 2.25 GHz + doublet) 80.25° vs sim 80.11°. .lstb ile açık-çevrim PM 0.13° fark.
- SR 100.1 V/µs (IB/CL) vs 102.8 (+2.7 %); SR− sim 96.6 (−3.5 %).
- ICMR üst 1.529 vs 1.547 V (+1.2 %); alt 0.617 vs 0.580 V (−6 %, kenarda tail akımı düştüğü için Vgs1 daha küçük). Çıkış max 0.924 vs 0.970 V (+5 %), min (wide-swing 2Vov) 0.193 vs 0.171 V (−11 %). Klasik cascode mirror Vomin = 0.625 V olurdu (info satırı).
- CMRR: 1 % mismatch varsayımıyla Sedra 9.3 formülü 78.0 dB, sim 87.5 dB → ima edilen mismatch 0.34 %; tahmin varsayım-güdümlü (explainable).
- Power: Sedra Ex. 13.2 yalnızca 2·IB sayar (0.240 mW); bias ağı 82 µA eklenince 0.3383 vs 0.3384 mW.
- Noise: 8kTγ/gm1(1+gm9/gm1+gm7/gm1), γ=2/3 → 10.0 nV/√Hz vs sim 12.15 (+%21; kitap dışı, kontrol amaçlı). 1 kHz'de flicker baskın (450 nV/√Hz).

## Bilinen sınırlar / riskler
- PM 80° hedeften (≥60°) bol: CL = 1 pF yükü baskın kutup; GM 27 dB.
- Q9/Q10 Vds ≈ 0.18 V, Vdsat 0.116 V: gds ≈ 35 µS (kısa kanal + kenar); bu Ro4'ü sınırlar (Ro4 1.5 MΩ). Daha fazla A0 için Q9/Q10 uzatılabilir (kapsam: "simple sizing").
- HSPICE `region` etiketi güvenilir değil (Q7/Q8, Q9/Q10 için gds kontrol edildi).
- Mismatch/Monte Carlo yok; yalnızca TT/25 °C/1.2 V. Temp/VDD sweep yok.
- `tb_psrr` PSRR'ı Ad/Aps olarak tanımlar (kitaplarda PSRR formülü yok).
- Tüm tb'ler `* EXPECT_SAT:` satırı taşır; `book_check.py` ve `gen_ref.py` → `book_check.json`, `golden.json`, `ref_fco.json`.
