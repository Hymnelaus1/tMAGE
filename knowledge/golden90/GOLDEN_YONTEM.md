# Golden modeller nasıl çıkarıldı

tMAGE Golden90 · SAED90 `TT_12` · VDD 1.2 V · 25 °C · HSPICE X-2025.06-SP2 · 2026-11-26/28

Bu doküman 10 golden topolojinin (DA, CM, TSO, FCO, BGR, LNA, COMP, OSC, LDO, BIO) hangi adımlarla üretildiğini, hangi kontrollerden geçtiğini ve her modelin cihaz/proses değerlerini (W/L, µ0, Cox, CL) özetler. Ayrıntılar her klasörün `NOTES.md`, `golden.json` ve `book_check.json` dosyalarında; sonuç özeti `GOLDEN_SUMMARY.md`.

## 1. Hedef ve kaynaklar

- **Hedef:** tMAGE'in küçük LLM'lerinin yazdığı testbench ve `.meas` çıktılarını puanlamak için referans ("golden") ölçümler.
- **Proses:** SAED90 PDK, `SAED90nm.lib` section `TT_12` (n12/p12, BSIM4 level 54). BIO'daki pseudo-resistor için `TT_12_HVT` (`p12_hvt`).
- **Simülatör:** HSPICE X-2025.06-SP2 (lisans GTU VPN üzerinden).
- **Kitaplar (hakem):** Sedra/Smith *Microelectronic Circuits*, Razavi *Fundamentals of Microelectronics*, Weste/Harris *CMOS VLSI Design*. Metin olarak `books/*.txt`, arama `tools/book_find.py`.
- **İş bölümü:** Yol haritası ve son kontrol Opus 5.5; simülasyon ve kitap karşılaştırması 5 Sonnet 5.5 ajanı.

## 2. Adımlar

### 2.1 Topoloji ve DUT
- DA senin CC şemandan alındı (`01_DA/dut.inc`) ve **boyutları değiştirilmedi**. LDO'nun error amp'i yine bu DA, OSC ise senin HW2 inverter'ından (`common/inverter_hw2.inc`) kuruldu.
- Diğer topolojiler kitap şekillerinden kuruldu (aşağıdaki tablo). Boyutlandırma basit el hesabıyla yapıldı (Vov ≈ 0.1–0.2 V, gm/Id hedefi, kitaptaki akım oranları), sonra **donduruldu**. Sizing ve optimizasyon tMAGE'in kapsamı dışında.
- Pin sırası her DUT'ta `.subckt` satırında sabit ve `ref_*.json` içinde `pin_order` olarak tutuluyor.

| # | Topoloji | DUT kaynağı | Kitap |
|---|---|---|---|
| 01_DA | Diferansiyel amplifikatör (5T OTA) | Senin CC şeman `diffamp_basic`, **değiştirilmedi** | Sedra 9.5 / Razavi 10.6 |
| 02_CM | Akım aynası: basic + cascode | Kitap topolojisi, 20 µA referans | Sedra 8.2 / 8.5, Razavi 9 |
| 03_TSO | İki katlı Miller OTA | Sedra Fig. 13.1 | Sedra 13.1 |
| 04_FCO | Folded-cascode OTA | Sedra Fig. 13.10, wide-swing ayna | Sedra 13.2 |
| 05_BGR | Bandgap referans (Banba) | VPNP ×1/×8, akım-modlu | Razavi/Sedra PTAT-CTAT (kısmi) |
| 06_LNA | LNA, L-dejenereli cascode, 2.4 GHz | İdeal L/C (Q = 10) | Kitaplarda yok (kısmi) |
| 07_COMP | StrongARM karşılaştırıcı + SR latch | 500 MHz saat | Weste/Harris, Razavi latch |
| 08_OSC | Halka osilatör | 5 × senin HW2 inverter'ın | Weste/Harris 4 (gecikme), Razavi |
| 09_LDO | LDO, PMOS pass | Error amp = senin DA'n | Kitaplarda yok (kısmi) |
| 10_BIO | Biyopotansiyel amplifikatör (Harrison) | Kapasitif geri besleme, OTA = TSO | Sedra (kapasitif FB), kısmi |

### 2.2 Bias noktası
- Her DUT için önce `.op` koşuldu ve **bütün transistörlerin saturasyonda olduğu** nokta seçildi. Testbench'te `* EXPECT_SAT:` satırı bu cihazları listeliyor; `tools/run_tb.py` her koşuda bölgeyi kontrol ediyor.
- DA'da senin testbench'indeki bias (VCM 0.6 V) tail m2'yi triode'a düşürüyordu (bulgu F1). ICMR (0.65–1.15 V) taranıp orta nokta **VCM 0.90 V** golden bias olarak alındı. Senin bias'ın da `tb_user_bias_*` olarak ayrıca ölçüldü.
- HSPICE'ın `region` etiketine körü körüne güvenilmedi; kenardaki cihazlarda gds ve Vds − Vdsat de kontrol edildi (FCO notu).

### 2.3 Testbench'ler
- Her metrik için ayrı bir deck (`NN_*/tb_<test>.sp`); analizler tMAGE kataloğundaki ID'lerle eşleşiyor (op, ac_loop, cmrr, psrr, noise, tran_slew, offset, dc_transfer, temp_sweep, supply_sweep, rf_sparam, comp_tran, ...).
- Ölçüm tanımları kitaba göre yazıldı ve tipik LLM hatalarına karşı düzeltildi:
  - AC uyarım toplam 1 V; Ad için ±0.5 V dengeli sürüş (F7).
  - CMRR/PSRR aynı deck'te ikiz DUT ile; ikiz kopyaların bias akımları ayrı (F12).
  - PM için `.lstb` (birincil) ve açık-çevrim faz.
  - SR için iki tanım: max dV/dt (1 fF türev sensörü) ve %20–80 (F6).
  - Gürültü `.meas ac … inoise` ile; HSPICE'ta `.meas noise` yok (F10).
  - Besleme akımı `abs(i(vdd))` (F11); `.op` değerleri için tek noktalı `.dc`.
  - Açık-çevrim ölçümlerde ideal DC servo L = C = 1 G (1 k değerleri yüksek-Ro OTA'larda kazancı düşürüyordu, F9).
- İdeal elemanlar (kaynaklar, CL, servo, LNA'daki L/C) her topolojinin `ref_*.json → golden_meta.ideal_elements` alanında açıkça yazılı.

### 2.4 Simülasyon
- `tools/run_tb.py` HSPICE'ı çalıştırıyor, `.meas` değerlerini okuyor (HSPICE'ın 1e6 için kullandığı `x` ekini çözerek) ve `.op` tablosunu cihaz bazında `result.json`'a yazıyor. Durumlar: ok / measurement_failed / simulation_error / license_unavailable.
- Süpürülen analizler (sweep, `.alter`, `.data`) için nokta nokta değerler `.ma0/.ms0/.mt0` dosyalarından üretici script'lerle alındı (ör. `01_DA/sweep_icmr.py`, `02_CM/sweep_compliance.py`).

### 2.5 Kitap kontrolü (book-check)
- Her metrik için kitap formülü, simülasyonun kendi `.op` değerleriyle (gm, gds, kapasiteler, akımlar) hesaplandı ve simülasyonla karşılaştırıldı (`NN_*/book_check.py` → `book_check.json`). Örnek: DA Ad = gm1·(ro4||ro6) = 36.55 dB, sim 36.50 dB.
- Karar kuralı: fark ≤ %15 veya ≤ 1.5 dB → **agree**. Daha büyükse ve nedeni gösterilebiliyorsa (body effect, kısa kanal, katlama düğümü kaybı…) → **explainable_deviation**, gösterilemiyorsa **disagree**. Kitapta formül yoksa **not_covered**.
- Sonuç (10 topoloji): 01_DA 18, 02_CM 11, 03_TSO 25, 04_FCO 23, 05_BGR 5, 06_LNA 15, 07_COMP 5, 08_OSC 6, 09_LDO 7, 10_BIO 19 satır; toplam 94 agree, 35 explainable, **0 disagree**, 4 not_covered, 1 info.

### 2.6 Golden değerlerin yazılması
- `golden.json`: her metrik için `{value, unit, test_id, tb, tol, definition, book_ref}`. Toleranslar: dB ±0.5, frekans ±%5, faz ±2°, gerilim ±%1 (en az 2 mV), akım ±%2, zaman ±%5, ppm ±%10, gürültü ±%10.
- `ref_<topo>.json`: tMAGE şemasında (spec / scenario / stimulus / measure) referans; her ölçümün `expect [min,max]` aralığı golden ± tol.
- `cards/*.md`: tMAGE RAG için "recipe card" taslakları.

### 2.7 Bağımsız doğrulama
- `tools/run_all.py --regen`: 90 testbench sıfırdan koşuldu, üretici script'ler yeniden çalıştırıldı ve 286 golden değer saklananla karşılaştırıldı → **90/90 ok, 0 bölge ihlali, 0 fark**.
- `tools/check_refs.py`: 10 `ref_*.json` içindeki 557 ölçüm kendi aralığında, pin sıraları DUT ile aynı.
- Ajan çıktıları lead review'dan geçti; örneğin CM cascode'da VDD üstüne çıkan bir referans düğümü (1.217 V) bulundu ve geri gönderildi.
- DA için ayrıca: CC şematiğinden alınan netlist HSPICE'ta 13/13 testbench'te **birebir aynı** sonucu verdi; FineSimPro ile 11/13 tb %1 içinde (tran_slew %1–2, `.lstb` fazı FineSim'de farklı).

### 2.8 Durum
- Bütün topolojiler **`golden_candidate`**. `accepted_golden` için senin incelemen ve onayın gerekiyor.
- Açık konular `GOLDEN_SUMMARY.md` içinde: yalnız TT/25 °C, SAED90'da mismatch modeli yok, BIO'da ideal 2.18 pA leakage sink, BGR TC hedefi (62.5 > 50 ppm/°C), LNA ideal L/C ve IIP3 yok, OSC phase noise yok, FCO ICMR üst sınırı VDD'nin üstünde.

## 3. Proses parametreleri (SAED90 model kartı, TT)

| Model | Tip | VTH0 (V) | toxe (nm) | Cox (fF/µm²) | µ0 (cm²/Vs) | µ0·Cox (µA/V²) |
|---|---|---|---|---|---|---|
| `n12` | NMOS | 0.397 | 2.05 | 16.8 | 547 | 921.4 |
| `p12` | PMOS | -0.276 | 2.15 | 16.1 | 71.1 | 114.2 |
| `p12_hvt` | PMOS | -0.3312 | 2.15 | 16.1 | 71.1 | 114.2 |

- **Cox = εox / toxe**, εox = 3.9 · ε0. **µ0** BSIM4 düşük-alan mobilitesi (model kartındaki `u0`).
- Gerçek çalışmada mobilite dikey alanla düşer. Bu yüzden tablolarda ayrıca **k′eff = β · L / W** verildi; β, HSPICE `.op` tablosundaki `beta` (= µeff · Cox · Weff / Leff). Ör. DA m0: µ0·Cox = 921 µA/V², k′eff = 861 µA/V².
- `p12_hvt`: `TT_12_HVT` section'ı VTH0'ı ×1.2 ölçekliyor (−0.276 → −0.331 V).
- **Kısa kanal uyarısı:** k′eff çizim W/L ile hesaplandı. Model kartında xl = −40 nm ve lint = 7.5 nm olduğu için L = 0.1 µm'de Leff ≈ 0.045 µm; bu yüzden L = 0.1 µm cihazlarda (LNA, LDO pass, inverter) k′eff µ0·Cox'tan büyük görünür. L ≥ 0.3 µm'de fark küçük. Startup cihazlarında (BGR m4/msu) Linear/Subth bölgesi beklenen durum (startup kapalı).

## 4. Topoloji bazında cihazlar ve kapasiteler

Değerler `tools/device_table.py` ile DUT dosyalarından ve golden `.op` koşusundan otomatik çıkarıldı (`DEVICE_TABLE.json`). W, nf parmaklarının toplam genişliği; W/L çizim değerleri; Id, Vov, gm ve k′eff golden bias'taki `.op` değerleri.

### 01_DA — Diferansiyel amplifikatör (5T OTA)

Çalışma noktası koşusu: `tb_op`

| Alt devre | Eleman | Model | W (µm) | L (µm) | nf | m | W/L | Bölge | Id | Vov (V) | gm | k′eff (µA/V²) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| diffamp_basic | m2 | `n12` | 8 | 0.3 | 2 | 1 | 26.67 | Saturation | 163 µA | 0.102 | 1.97 mS | 931.6 |
| diffamp_basic | m6 | `n12` | 4 | 0.3 | 2 | 1 | 13.33 | Saturation | 81.5 µA | 0.108 | 964 µS | 861.2 |
| diffamp_basic | m0 | `n12` | 4 | 0.3 | 2 | 1 | 13.33 | Saturation | 81.5 µA | 0.108 | 964 µS | 861.2 |
| diffamp_basic | m4 | `p12` | 8 | 0.3 | 2 | 1 | 26.67 | Saturation | 81.5 µA | -0.249 | 559 µS | 96.99 |
| diffamp_basic | m5 | `p12` | 8 | 0.3 | 2 | 1 | 26.67 | Saturation | 81.5 µA | -0.249 | 559 µS | 96.99 |

**Kapasiteler (CL vb.):**
- `cl` = **1 pF** (vout–0, testbench; 13 dosyada)
- `cl2` = **1 pF** (vout2–0, testbench; 3 dosyada)

### 02_CM — Akım aynası: basic + cascode

Çalışma noktası koşusu: `tb_op_basic`, `tb_op_casc`

| Alt devre | Eleman | Model | W (µm) | L (µm) | nf | m | W/L | Bölge | Id | Vov (V) | gm | k′eff (µA/V²) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| cm_basic | m1 | `n12` | 1 | 0.5 | 1 | 1 | 2 | Saturation | 20 µA | 0.151 | 198 µS | 836.2 |
| cm_basic | m2 | `n12` | 1 | 0.5 | 1 | 1 | 2 | Saturation | 20 µA | 0.151 | 199 µS | 836.2 |
| cm_cascode | m3 | `n12` | 4 | 0.5 | 1 | 1 | 8 | Saturation | 20 µA | 0.0482 | 314 µS | 781.7 |
| cm_cascode | m1 | `n12` | 3 | 0.5 | 1 | 1 | 6 | Saturation | 20 µA | 0.0612 | 297 µS | 862.4 |
| cm_cascode | m4 | `n12` | 4 | 0.5 | 1 | 1 | 8 | Saturation | 20 µA | 0.0482 | 314 µS | 781.7 |
| cm_cascode | m2 | `n12` | 3 | 0.5 | 1 | 1 | 6 | Saturation | 20 µA | 0.0612 | 297 µS | 862.4 |

**Kapasiteler (CL vb.):**
- Testbench'lerde yük kapasitesi yok (akım aynası / karşılaştırıcı / osilatör kendi yüküyle).

### 03_TSO — İki katlı Miller OTA

Çalışma noktası koşusu: `tb_op`

| Alt devre | Eleman | Model | W (µm) | L (µm) | nf | m | W/L | Bölge | Id | Vov (V) | gm | k′eff (µA/V²) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| tso | m8 | `p12` | 8 | 0.5 | 4 | 1 | 16 | Saturation | 20 µA | -0.155 | 207 µS | 90.89 |
| tso | m5 | `p12` | 16 | 0.5 | 8 | 1 | 32 | Saturation | 39.8 µA | -0.155 | 413 µS | 90.89 |
| tso | m7 | `p12` | 32 | 0.5 | 8 | 1 | 64 | Saturation | 81.6 µA | -0.155 | 845 µS | 91.13 |
| tso | m1 | `p12` | 16 | 0.5 | 4 | 1 | 32 | Saturation | 19.9 µA | -0.0988 | 269 µS | 84.1 |
| tso | m2 | `p12` | 16 | 0.5 | 4 | 1 | 32 | Saturation | 19.9 µA | -0.0988 | 269 µS | 84.1 |
| tso | m3 | `n12` | 4 | 0.5 | 2 | 1 | 8 | Saturation | 19.9 µA | 0.0424 | 318 µS | 864.3 |
| tso | m4 | `n12` | 4 | 0.5 | 2 | 1 | 8 | Saturation | 19.9 µA | 0.0424 | 318 µS | 864.3 |
| tso | m6 | `n12` | 16 | 0.5 | 4 | 1 | 32 | Saturation | 81.6 µA | 0.0439 | 1.3 mS | 866.2 |

**Kapasiteler (CL vb.):**
- `cl` = **1 pF** (vout–0, testbench; 9 dosyada)
- `clc` = **1 pF** (voc–0, testbench; 1 dosyada)
- `cld` = **1 pF** (vod–0, testbench; 2 dosyada)
- `clf` = **1 pF** (vo–0, testbench; 1 dosyada)
- `cln` = **1 pF** (von–0, testbench; 1 dosyada)
- `clp` = **1 pF** (vop–0, testbench; 1 dosyada)
- `cc` = **1 pF** (nz–vout, DUT (tso); 1 dosyada)
- İdeal DC-servo / AC-kısa devre elemanları: cc, cd, cdiff, cfb, cn, cp = 1 F, 1 MF (fiziksel değil; açık-çevrim ölçümde DC noktayı sabitlemek için)

### 04_FCO — Folded-cascode OTA

Çalışma noktası koşusu: `tb_op`

| Alt devre | Eleman | Model | W (µm) | L (µm) | nf | m | W/L | Bölge | Id | Vov (V) | gm | k′eff (µA/V²) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| fco_sedra | mb0 | `n12` | 2 | 0.3 | 2 | 1 | 6.667 | Saturation | 20 µA | 0.0502 | 305 µS | 936 |
| fco_sedra | mn1 | `n12` | 2 | 0.3 | 2 | 1 | 6.667 | Saturation | 20.6 µA | 0.0508 | 313 µS | 936.4 |
| fco_sedra | mp0 | `p12` | 12 | 0.3 | 2 | 1 | 40 | Saturation | 20.6 µA | -0.0767 | 306 µS | 99.73 |
| fco_sedra | mn2 | `n12` | 2 | 0.3 | 2 | 1 | 6.667 | Saturation | 20.2 µA | 0.0504 | 308 µS | 936.1 |
| fco_sedra | mpd | `p12` | 1.1 | 0.3 | 2 | 1 | 3.667 | Saturation | 20.2 µA | -0.354 | 96.6 µS | 91.99 |
| fco_sedra | mp4 | `p12` | 12 | 0.3 | 2 | 1 | 40 | Saturation | 21 µA | -0.0771 | 311 µS | 99.78 |
| fco_sedra | mn3 | `n12` | 0.3 | 0.3 | 2 | 1 | 1 | Saturation | 21 µA | 0.247 | 132 µS | 830.4 |
| fco_sedra | mq11 | `n12` | 2 | 0.3 | 2 | 6 | 6.667 | Saturation | 117 µA | 0.0499 | 1.79 mS | 935.8 |
| fco_sedra | mq1 | `n12` | 4 | 0.3 | 2 | 1 | 13.33 | Saturation | 58.6 µA | 0.0781 | 795 µS | 887.6 |
| fco_sedra | mq2 | `n12` | 4 | 0.3 | 2 | 1 | 13.33 | Saturation | 58.5 µA | 0.078 | 794 µS | 887.6 |
| fco_sedra | mq9 | `p12` | 12 | 0.3 | 2 | 5 | 40 | Saturation | 100 µA | -0.0764 | 1.48 mS | 99.7 |
| fco_sedra | mq10 | `p12` | 12 | 0.3 | 2 | 5 | 40 | Saturation | 100 µA | -0.0764 | 1.47 mS | 99.7 |
| fco_sedra | mq3 | `p12` | 12 | 0.3 | 2 | 1 | 40 | Saturation | 41.5 µA | -0.13 | 481 µS | 95.3 |
| fco_sedra | mq4 | `p12` | 12 | 0.3 | 2 | 1 | 40 | Saturation | 41.5 µA | -0.132 | 474 µS | 95.27 |
| fco_sedra | mq5 | `n12` | 4 | 0.3 | 2 | 1 | 13.33 | Saturation | 41.5 µA | 0.055 | 622 µS | 905.5 |
| fco_sedra | mq6 | `n12` | 4 | 0.3 | 2 | 1 | 13.33 | Saturation | 41.5 µA | 0.0538 | 626 µS | 905.9 |
| fco_sedra | mq7 | `n12` | 4 | 0.3 | 2 | 1 | 13.33 | Saturation | 41.5 µA | 0.0548 | 615 µS | 939.5 |
| fco_sedra | mq8 | `n12` | 4 | 0.3 | 2 | 1 | 13.33 | Saturation | 41.5 µA | 0.0548 | 615 µS | 939.5 |

**Kapasiteler (CL vb.):**
- `cl` = **1 pF** (vout–0, testbench; 6 dosyada)
- `clc` = **1 pF** (voc–0, testbench; 2 dosyada)
- `cld` = **1 pF** (vod–0, testbench; 2 dosyada)
- `clf` = **1 pF** (vof–0, testbench; 1 dosyada)
- `cli` = **1 pF** (voi–0, testbench; 1 dosyada)
- `cln` = **1 pF** (von–0, testbench; 1 dosyada)
- `clp` = **1 pF** (vop–0, testbench; 1 dosyada)
- İdeal DC-servo / AC-kısa devre elemanları: cfb, cfc, cfd, cfn, cfp = 1 GF (fiziksel değil; açık-çevrim ölçümde DC noktayı sabitlemek için)

### 05_BGR — Bandgap referans (Banba)

Çalışma noktası koşusu: `tb_op`

| Alt devre | Eleman | Model | W (µm) | L (µm) | nf | m | W/L | Bölge | Id | Vov (V) | gm | k′eff (µA/V²) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| bgr_ota5 | mt | `p12` | 10 | 0.5 | 1 | 1 | 20 | Saturation | 17.4 µA | -0.123 | 210 µS | 91.61 |
| bgr_ota5 | mpa | `p12` | 60 | 1 | 1 | 1 | 60 | Saturation | 8.7 µA | -0.0135 | 166 µS | 78.41 |
| bgr_ota5 | mpb | `p12` | 60 | 1 | 1 | 1 | 60 | Saturation | 8.74 µA | -0.0142 | 167 µS | 78.43 |
| bgr_ota5 | mna | `n12` | 8 | 2 | 1 | 1 | 4 | Saturation | 8.69 µA | 0.0387 | 143 µS | 794.6 |
| bgr_ota5 | mnb | `n12` | 8 | 2 | 1 | 1 | 4 | Saturation | 8.74 µA | 0.0387 | 144 µS | 794.6 |
| bgr_banba | m1 | `p12` | 6 | 2 | 1 | 1 | 3 | Saturation | 12.4 µA | -0.329 | 65.8 µS | 79.22 |
| bgr_banba | m2 | `p12` | 6 | 2 | 1 | 1 | 3 | Saturation | 12.4 µA | -0.329 | 65.8 µS | 79.22 |
| bgr_banba | m3 | `p12` | 6 | 2 | 1 | 1 | 3 | Saturation | 12.4 µA | -0.329 | 65.6 µS | 79.22 |
| bgr_banba | mpu | `p12` | 0.2 | 5 | 1 | 1 | 0.04 | Saturation | 872 nA | -0.923 | 1.48 µS | 58.25 |
| bgr_banba | m4 | `p12` | 2 | 1 | 1 | 1 | 2 | Linear | 4.41 µA | -0.329 | 14.5 µS | 81.25 |
| bgr_banba | mn | `n12` | 4 | 0.1 | 1 | 1 | 40 | Linear | 885 nA | 0.698 | 348 nS | 1324 |
| bgr_banba | msu | `n12` | 1 | 0.5 | 1 | 'su_m' | 2 | Subth | 170 pA | -0.398 | 4.58 nS | 880.4 |

**Kapasiteler (CL vb.):**
- `cl` = **1 pF** (vref–0, testbench; 3 dosyada)

### 06_LNA — LNA, L-dejenereli cascode, 2.4 GHz

Çalışma noktası koşusu: `tb_op`

| Alt devre | Eleman | Model | W (µm) | L (µm) | nf | m | W/L | Bölge | Id | Vov (V) | gm | k′eff (µA/V²) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| lna_cs_casc | m1 | `n12` | 240 | 0.1 | 120 | 1 | 2400 | Saturation | 8.11 mA | 0.0288 | 119 mS | 1774 |
| lna_cs_casc | m2 | `n12` | 240 | 0.1 | 120 | 1 | 2400 | Saturation | 8.11 mA | 0.0377 | 117 mS | 1526 |
| lna_cs_casc | m3 | `n12` | 12 | 0.1 | 6 | 1 | 120 | Saturation | 330 µA | 0.0175 | 5.11 mS | 1753 |

**Kapasiteler (CL vb.):**
- `cd` = **900 fF** (vo–vss, DUT (lna_cs_casc); 1 dosyada)
- `cdmp` = **10 pF** (vo–ndmp, DUT (lna_cs_casc); 1 dosyada)
- `cin` = **10 pF** (rfin–nin, DUT (lna_cs_casc); 1 dosyada)
- `cout` = **10 pF** (vo–rfout, DUT (lna_cs_casc); 1 dosyada)

### 07_COMP — StrongARM karşılaştırıcı + SR latch

Çalışma noktası koşusu: `tb_comp_meta_op`

| Alt devre | Eleman | Model | W (µm) | L (µm) | nf | m | W/L | Bölge | Id | Vov (V) | gm | k′eff (µA/V²) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| comp | mtail | `n12` | 2 | 0.1 | 1 | 1 | 20 | Linear | 303 µA | 0.803 | 109 µS | 1263 |
| comp | mi1 | `n12` | 2 | 0.1 | 1 | 1 | 20 | Linear | 151 µA | 0.246 | 408 µS | 1589 |
| comp | mi2 | `n12` | 2 | 0.1 | 1 | 1 | 20 | Linear | 151 µA | 0.246 | 408 µS | 1589 |
| comp | mn1 | `n12` | 1 | 0.1 | 1 | 1 | 10 | Saturation | 151 µA | 0.176 | 1.04 mS | 1656 |
| comp | mn2 | `n12` | 1 | 0.1 | 1 | 1 | 10 | Saturation | 151 µA | 0.176 | 1.04 mS | 1656 |
| comp | mp1 | `p12` | 2 | 0.1 | 1 | 1 | 20 | Saturation | 151 µA | -0.308 | 760 µS | 179.2 |
| comp | mp2 | `p12` | 2 | 0.1 | 1 | 1 | 20 | Saturation | 151 µA | -0.308 | 760 µS | 179.2 |
| comp | mpc1 | `p12` | 0.5 | 0.1 | 1 | 1 | 5 | Subth | 4.79 nA | 0.242 | 127 nS | 181.2 |
| comp | mpc2 | `p12` | 0.5 | 0.1 | 1 | 1 | 5 | Subth | 4.79 nA | 0.242 | 127 nS | 181.2 |
| comp | mpc3 | `p12` | 0.5 | 0.1 | 1 | 1 | 5 | Subth | 14.3 nA | 0.205 | 369 nS | 190.9 |
| comp | mpc4 | `p12` | 0.5 | 0.1 | 1 | 1 | 5 | Subth | 14.3 nA | 0.205 | 369 nS | 190.9 |
| comp | mnd1a | `n12` | 0.5 | 0.1 | 1 | 1 | 5 | Saturation | 88.8 µA | 0.199 | 543 µS | 1646 |
| comp | mnd1b | `n12` | 0.5 | 0.1 | 1 | 1 | 5 | Linear | 88.8 µA | 0.417 | 118 µS | 1478 |
| comp | mpd1a | `p12` | 1 | 0.1 | 1 | 1 | 10 | Saturation | 68.4 µA | -0.297 | 352 µS | 176.7 |
| comp | mpd1b | `p12` | 1 | 0.1 | 1 | 1 | 10 | Saturation | 20.4 µA | -0.135 | 218 µS | 185 |
| comp | mnd2a | `n12` | 0.5 | 0.1 | 1 | 1 | 5 | Saturation | 88.8 µA | 0.199 | 543 µS | 1646 |
| comp | mnd2b | `n12` | 0.5 | 0.1 | 1 | 1 | 5 | Linear | 88.8 µA | 0.417 | 118 µS | 1478 |
| comp | mpd2a | `p12` | 1 | 0.1 | 1 | 1 | 10 | Saturation | 68.4 µA | -0.297 | 352 µS | 176.7 |
| comp | mpd2b | `p12` | 1 | 0.1 | 1 | 1 | 10 | Saturation | 20.4 µA | -0.135 | 218 µS | 185 |

**Kapasiteler (CL vb.):**
- Testbench'lerde yük kapasitesi yok (akım aynası / karşılaştırıcı / osilatör kendi yüküyle).

### 08_OSC — Halka osilatör

Çalışma noktası koşusu: yok (dijital halka; statik DC noktasının analog anlamı yok)

| Alt devre | Eleman | Model | W (µm) | L (µm) | nf | m | W/L | Bölge | Id | Vov (V) | gm | k′eff (µA/V²) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| inverter | m0 | `p12` | 1 | 0.1 | 1 | 1 | 10 | — | — | — | — | — |
| inverter | m1 | `n12` | 0.5 | 0.1 | 1 | 1 | 5 | — | — | — | — | — |

**Kapasiteler (CL vb.):**
- Testbench'lerde yük kapasitesi yok (akım aynası / karşılaştırıcı / osilatör kendi yüküyle).

### 09_LDO — LDO, PMOS pass

Çalışma noktası koşusu: `tb_op`

| Alt devre | Eleman | Model | W (µm) | L (µm) | nf | m | W/L | Bölge | Id | Vov (V) | gm | k′eff (µA/V²) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| diffamp_basic | m2 | `n12` | 8 | 0.3 | 2 | 1 | 26.67 | Saturation | 160 µA | 0.102 | 1.92 mS | 931.5 |
| diffamp_basic | m6 | `n12` | 4 | 0.3 | 2 | 1 | 13.33 | Saturation | 79.3 µA | 0.102 | 964 µS | 885.9 |
| diffamp_basic | m0 | `n12` | 4 | 0.3 | 2 | 1 | 13.33 | Saturation | 80.4 µA | 0.104 | 969 µS | 885.3 |
| diffamp_basic | m4 | `p12` | 8 | 0.3 | 2 | 1 | 26.67 | Saturation | 79.3 µA | -0.247 | 546 µS | 97.03 |
| diffamp_basic | m5 | `p12` | 8 | 0.3 | 2 | 1 | 26.67 | Saturation | 80.4 µA | -0.247 | 556 µS | 97.05 |
| ldo_pmos | mp | `p12` | 70 | 0.1 | 1 | 1 | 700 | Saturation | 1.08 mA | -0.116 | 12.4 mS | 184.2 |

**Kapasiteler (CL vb.):**
- `cc` = **1 µF** (vout–nesr, DUT (ldo_pmos); 1 dosyada)

### 10_BIO — Biyopotansiyel amplifikatör (Harrison)

Çalışma noktası koşusu: `tb_op`

| Alt devre | Eleman | Model | W (µm) | L (µm) | nf | m | W/L | Bölge | Id | Vov (V) | gm | k′eff (µA/V²) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| tso | m8 | `p12` | 8 | 0.5 | 4 | 1 | 16 | Saturation | 20 µA | -0.155 | 207 µS | 90.89 |
| tso | m5 | `p12` | 16 | 0.5 | 8 | 1 | 32 | Saturation | 39.8 µA | -0.155 | 413 µS | 90.89 |
| tso | m7 | `p12` | 32 | 0.5 | 8 | 1 | 64 | Saturation | 81.6 µA | -0.155 | 845 µS | 91.13 |
| tso | m1 | `p12` | 16 | 0.5 | 4 | 1 | 32 | Saturation | 19.9 µA | -0.0988 | 269 µS | 84.11 |
| tso | m2 | `p12` | 16 | 0.5 | 4 | 1 | 32 | Saturation | 19.9 µA | -0.0988 | 269 µS | 84.11 |
| tso | m3 | `n12` | 4 | 0.5 | 2 | 1 | 8 | Saturation | 19.9 µA | 0.0424 | 318 µS | 864.3 |
| tso | m4 | `n12` | 4 | 0.5 | 2 | 1 | 8 | Saturation | 19.9 µA | 0.0424 | 318 µS | 864.3 |
| tso | m6 | `n12` | 16 | 0.5 | 4 | 1 | 32 | Saturation | 81.6 µA | 0.0439 | 1.3 mS | 866.2 |
| pseudo_r | mp1 | `p12_hvt` | 0.12 | 15 | 1 | 1 | 0.008 | Subth | 1.1 fA | 0.332 | 30.3 fS | 67.95 |
| pseudo_r | mp2 | `p12_hvt` | 0.12 | 15 | 1 | 1 | 0.008 | Subth | 1.1 fA | 0.332 | 30.3 fS | 67.95 |
| pseudo_r | mp3 | `p12_hvt` | 0.12 | 15 | 1 | 1 | 0.008 | Subth | 1.1 fA | 0.332 | 30.3 fS | 67.95 |
| pseudo_r | mp4 | `p12_hvt` | 0.12 | 15 | 1 | 1 | 0.008 | Subth | 1.1 fA | 0.332 | 30.3 fS | 67.95 |

**Kapasiteler (CL vb.):**
- `cl` = **1 pF** (vout–0, testbench; 5 dosyada)
- `clc0` = **1 pF** (voc0–0, testbench; 1 dosyada)
- `clc1` = **1 pF** (voc1–0, testbench; 1 dosyada)
- `clcm` = **1 pF** (vocm–0, testbench; 1 dosyada)
- `cld` = **1 pF** (vod–0, testbench; 2 dosyada)
- `cldn` = **1 pF** (vodn–0, testbench; 1 dosyada)
- `cldp` = **1 pF** (vodp–0, testbench; 1 dosyada)
- `cln` = **1 pF** (voutn–0, testbench; 1 dosyada)
- `clp` = **1 pF** (voutp–0, testbench; 1 dosyada)
- `clrf` = **1 pF** (vorf–0, testbench; 1 dosyada)
- `c1n` = **20 pF** (elecn–ninp, DUT (bio); 1 dosyada)
- `c1p` = **20 pF** (elecp–ninn, DUT (bio); 1 dosyada)
- `c2n` = **200 fF** (ninp–vref, DUT (bio); 1 dosyada)
- `c2p` = **200 fF** (ninn–vout, DUT (bio); 1 dosyada)

## 5. Tekrar üretmek

```bash
cd ~/Desktop/tMAGE_Golden90
/usr/bin/python3 -I tools/run_all.py --regen        # tüm tb + golden yeniden üretim + fark raporu
/usr/bin/python3 -I tools/check_refs.py             # ref_*.json tutarlılığı
/usr/bin/python3 -I tools/device_table.py           # cihaz/proses tablosu (DEVICE_TABLE.json)
/usr/bin/python3 -I tools/write_method_md.py        # bu doküman
```
