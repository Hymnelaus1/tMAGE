# 10_BIO — capacitive-feedback biopotential amplifier (Harrison & Charles tarzı), SAED90 TT_12

**Status:** `golden_candidate` (book_coverage **partial**; `accepted_golden` için senin onayın gerek) · HSPICE X-2025.06-SP2, 25 °C, VDD = 1.2 V.

## DUT (`dut.inc`)
- `.subckt bio elecp elecn vout vdd vss vref ibias [mis=0] [ileak=2.18p]`. OTA = **dondurulmuş `../03_TSO/dut.inc`** (`tso`, değişmedi).
- elecp → C1 (20 pF) → OTA **vinn**, C2 (200 fF) vout→vinn; elecn → C1 → OTA **vinp**, C2 vinp→VREF. C1/C2 = 100 → −C1/C2 = 40 dB. VREF = 0.4 V (TSO ICMR 0.08–0.62 V içinde). C1, C2, CL ideal.
- CL = 1 pF: TSO'nun tasarlandığı yük (PM = 82°) ve tipik on-chip ADC/örnekleme girişi.
- **Pseudo-resistor:** diode-connected PMOS çiftleri (head-to-head, bulk = kendi source'u), 2 seri çift = 4 cihaz, `p12_hvt` W/L = 0.12/15 µm (`TT_12_HVT` bölümü dut.inc içinde include edilir). `p12` ile 1 µm/2 µm bile ≈ 0.76 GΩ verdi (Vth çok düşük, ~0.28 V); HVT + uzun L ≈ 0.5 TΩ. Kitapta yok → **partial**.
- `mis` parametresi yalnızca `cmrr` tb'sindeki etiketli %1 C1-mismatch varyantı içindir.

## Bulgu F9 — gate leakage (en önemli sürpriz)
TSO'nun PMOS input gate'i DC'de **2.18 pA** (VCM = 0.4 V'ta, `tb_gate_leak`) akım enjekte ediyor. TΩ'luk pseudo-R ile bu, giriş düğümünü 0.75 V'a (ICMR dışı, m5 triode) iter. Ayrıca **gevşek `.op` toleransı yanlış DC çözümü veriyor** (0.42 V gibi, sonra `.tran` 10 s içinde 0.76 V'a kayıyor): `abstol=1e-20 gmin=1e-20 reltol=1e-9 vntol=1e-9 itl1=500` zorunlu. Çözüm: iki giriş düğümüne **ideal 2.18 pA DC sink** (`ileak`, ideal_elements'te). Sonuç: HPF köşesi **1.63 Hz** (sub-Hz hedefi bu OTA ile sağlanamadı: pseudo-R ≈ 510 GΩ, kaçak iletkenlik 2.9 pS).

## Golden metrikler (`golden.json`)
Gain 39.87 dB @1 kHz (ideal 40; Cin + sonlu A0: −0.08 dB beklenir, −0.13 dB ölçülür) · HPF 1.63 Hz · LPF 419 kHz · CMRR **93.2 dB (simetrik, gerçekçi değil)**, **77.3 dB (%1 C1 mismatch, gerçekçi; 50/60 Hz/1 kHz'de düz)** · PSRR+ 96.1 dB, PSRR− 85.5 dB (100 Hz; 10 kHz'de 72 dB) · noise 282 nV/√Hz @1 kHz (diferansiyel girişe referanslı, flicker), 28.8 µVrms (1 Hz–10 kHz), **NEF = 132** (Itot = 141 µA; formül Steyaert/Harrison, kitap dışı) · |Zin,elecp| = 800 MΩ @10 Hz, 8.0 MΩ @1 kHz; **|Zin,elecn| = 64 GΩ @10 Hz** (asimetrik) · Itot = 141 µA, P = 170 µW.
Offset toleransı (`bio_offset_tol`): ±300 mV **diferansiyel** offset çıkışı rail'e kilitler (−C1/C2·0.3 V = 30 V ≫ besleme): çıkış 0.66 s (negatif kenar) / 0.29 s (pozitif) sonra sinyal bandına döner; recovery sonrası 10 Hz tone kazancı offset'siz referansla aynı (oran 0.9999). **Ortak-mod** +300 mV offset: çıkış sapması en çok 32 mV, saturasyon yok.

## Testbench düzeltmeleri / tuzaklar
1. CM analizinde Cin = cgtot kullanmak CMRR'ı 2 dB yanlış verir: PMOS tail common-mode'da gate'i izler → Cgs bootstrap, Cin,cm = cgtot − cgs.
2. Roadmap'teki `|Zin| = 1/(2πfC1)` yalnızca elecp (virtual ground) için; elecn tarafı C1 ile (C2‖Cin) serisi (10 Hz'te 80× büyük).
3. Offset testi: tek kopya + pk-pk ölçümü kullanılamaz (TΩ düğümlerinde mV mertebesinde yavaş dalgalanma, pk-pk %30'a kadar sapıyor) → sin/cos senkron detection + offsetsiz **referans kopya**; ilk 25 s düğümleri oturtur. Büyük (1 mV pk) tone pseudo-R'de rectification yapar.
4. PSRR/CMRR kopyalarının her birinin **kendi Ibias**'ı olmalı.

## Book-check — 17 agree, 2 explainable, 0 disagree
Sedra 2.5.1 (Z2/Z1, PDF 118), 2.7.2 (finite A, Eq. 2.51, PDF 138–139), CMRR tanımı (PDF 109, 642) + nodal kapasitif-bölücü teorisi (TSO golden değerleriyle). CMRR_mis tahmini 77.9 vs sim 77.3 dB. Explainable: `offset_step_output_v` (lineer −30 V formülü rail'de clip olur), `offset_recovery_s` (5τ kuralı, pseudo-R lineer değil). **Kapsam dışı/kitapsız:** pseudo-R, HPF (nodal model + .op gp ile 1.56 vs 1.63 Hz), noise/NEF (sadece TSO'dan referanslama ve NEF yeniden hesabı).

## Sınırlar
Pseudo-R kaçak/junction/sıcaklık davranışı yalnızca TT/25 °C; ideal leak-compensation gerçek bir tasarımda trim gerektirir; transient'te hâlâ ~1 mV'luk yavaş dalgalanma var; mismatch yalnızca C1'de deterministik %1.
Çalıştırma: `10_BIO/run_bio.sh`, sonra `book_check.py`, `gen_ref.py` (03_TSO önce koşulmuş olmalı).
