# 02_CM — NMOS current mirror (basic + cascode) golden notları

**Status:** `golden_candidate` (8 tb `ok`, book-check: 8 agree, 3 explainable, 0 disagree; cascode re-sized after lead review). **Book coverage:** full (Sedra 8.2/8.7, Razavi 9.1/9.2).

## DUT
- `dut.inc`: `cm_basic iref iout vss` (m1 diode, m2) ve `cm_cascode iref iout vss` (m3/m1 diode yığını, m4/m2 çıkış kolu; Sedra Fig 8.36). cm_basic W=1u L=0.5u (Vov 0.151 V). cm_cascode: m1,m2 W=3u, m3,m4 W=4u, L=0.5u (Vov 0.061/0.048 V, moderate inversion; kullanıcının 0.15–0.2 V Vov isteğinden bilinçli sapma: 1.2 V'ta stack sığması için).
- Ideal elemanlar: Iref 20 µA akım kaynağı (pin'e içeri), Vout test kaynağı, cm_iref_sweep'te diode-node'u izleyen VCVS (sadece mismatch-free kolu için).
- **Headroom:** cascode diode stack düğümü VGS1+VGS3 = 0.997 V ≤ VDD−0.2 V → gerçek PMOS Iref kaynağına ≥ 0.2 V kalır. Iref'in kendisi yine ideal.

## Golden
Basic: ratio 0.99996 (Vout=VGS 0.549 V), 1.0022 (0.6 V), Rout 1.162 MΩ (DC) / 1.164 MΩ (AC), compliance 1 %-band 0.399 V, tümü-saturated 0.16 V.
Cascode: stack node 0.997 V, ratio 0.99983 (Vout=stack), 0.99983 (1.0 V), Rout 248 MΩ (DC) / 248 MΩ (AC, 10 MHz'de 2.9 MΩ), compliance 1 %-band 0.324 V, tümü-saturated 0.52 V (book Vt+2Vov ≈ 0.52 V).
Iref sweep 2–100 µA: izleyen Vout ile max hata 74 ppm (basic) / 171 ppm (cascode); sabit Vout (basic 0.6 V, cascode 1.0 V): basic oran 1.0123 (2 µA) → 0.9908 (100 µA), cascode max hata 250 ppm.

## Tanımlar / düzeltmeler
- Plateau referansı: basic 0.6 V, cascode 1.0 V (cascode all-saturated compliance 0.52 V; 0.6 V sınıra yakın olduğu için temiz plateau için 1.0 V).
- Compliance iki tanım: (a) Iout ≥ 0.99·Iout(plateau) — `.meas dc ... when`; (b) tüm cihaz Saturation — `sweep_compliance.py` (20 mV grid, her noktada .op). Cascode'da (a)=0.42 V ≪ (b)=0.72 V (m4 triode'dayken m2 hâlâ doyumda, akım tutar) → ikisini ayrı raporla. Kitap Vt+2Vov = 0.700 V, (b) ile uyumlu (+2.9 %).
- AC Rout: `im(vo)` (kaynağın akımı); `im(i(vo))` HSPICE'ta syntax error.

## Book-check
Basic Rout = 1/gds2 (−0.3 %); cascode Rout = (1+gm4 ro2)ro4+ro2 = 297 MΩ vs 248 MΩ (−16.4 %, explainable: moderate inversion'da gds Vds ile artıyor, ±50 mV DC eğim formülün küçük-sinyal değerinin altında; gmb'li form daha da uzak; kalıntı nicelleştirilmedi). 1 %-band cascode compliance'ın closed-form'u yok: explainable (tanım farkı).

## Sınırlar
- Mismatch/MC yok; sıcaklık sadece 25 °C.
- `sweep_compliance.py` kendi HSPICE çağrısıyla koşar.
- Cascode `cm_iref_sweep` sabit-Vout oran sürüklenmesi (0.3 %) nedenini ayrıca teşhis etmedim.
