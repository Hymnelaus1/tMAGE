# 08_OSC — 5-stage ring oscillator (kullanıcının HW2 inverter'ı, SAED90 TT_12)

**Status: `golden_candidate`** (`disagree` yok; `accepted_golden` için kullanıcı onayı gerekir). `book_coverage: full` (Weste/Harris 4.4, Sedra 18.4.1). Phase noise (osc_pn) **yapılmadı**, aşağıya bak.

## DUT (`dut.inc`)
`osc out vdd vss` = 5 × `inverter` (`../common/inverter_hw2.inc`: p12 W=1u, n12 W=0.5u, L=0.1u — Custom Compiler netlist'i olduğu gibi, AD/AS/PD/PS **yok**, yani junction cap'ler model default'u). `osc11` = 11 aşamalı varyant (scaling kontrolü). Ideal eleman yok (kaynaklar hariç). Çizilmiş gate alanı 5 × 0.15 µm² = 0.75 µm².

## Testbench'ler
tb_osc_tran, tb_osc_supply, tb_osc_temp, tb_inv_tpd, tb_power_area, tb_osc_scaling (11-stage). Hepsi `status: ok`, `EXPECT_SAT: none` (digital, saturasyon şartı yok). Sweep'li tb'lerde (`supply`, `temp`) tüm noktalar `.mt0`'da; `sweep_tools.py` okur. Başlatma: `.ic` ile n1'de 50 mV dengesizlik (DC çözüm simetrik metastable noktayı verir; osilasyon sayısal gürültüye bırakılmadı).

## Golden sonuçlar
| metrik | değer |
|---|---|
| f (VDD 1.2 V, 25 °C) | 9.768 GHz (T = 102.4 ps), duty 49.7 % |
| Vswing | 1.300 V (max 1.268, min −0.032: Cgd aşımı) |
| startup | 57 ps (.ic'e bağlı, fiziksel değil) |
| f vs VDD | 8.927 (1.08 V) … 10.466 GHz (1.32 V); Kvdd = 6.43 GHz/V |
| f vs T | 14.25 (−40 °C), 9.768 (25), 5.640 GHz (125 °C) |
| tpHL / tpLH / tpd FO1 | 10.00 / 10.01 / 10.01 ps |
| tpd FO4 | 21.92 ps |
| tpd FO1, ideal 1 ps step | 7.71 ps |
| P, E/cycle | 363 µW, 37.2 fJ |
| 11-stage f | 4.432 GHz |

## Book-check (6 satır): 4 agree, 2 explainable, 0 disagree
- f = 1/(2N tpd) (WH Ex. 4.11, PDF p.185–186; Sedra Eq. 18.34, PDF p.1259): tpd(FO1, inverter-driven) = 10.0 ps → 9.99 GHz, sim 9.768 GHz (−2.2 %) **agree**.
- Aynı formül, 1 ps ideal adım girişli tpd (7.71 ps) → 12.97 GHz, −24.7 % **explainable**: ring kenarları 15–19 ps; tpd giriş eğimine bağlı. (Sedra 18.4.1 kenarları sıfır varsayar.)
- Logical effort: FO4 = 5τ (WH p.179, 185) → τ = 4.38 ps, f = 1/(4Nτ) = 11.41 GHz, −14.4 % **agree** (sınırda).
- p_inv = 1.52 (τ = (FO4−FO1)/3 = 3.97 ps ile) vs kitap ≈1 → **explainable**; step girişli FO1 ile p = 0.94 ≈ 1 olur, yani fazlalık giriş eğimi etkisi (op'tan sığa oranı p < 1 verir; kapasitans etkisi değil).
- 11 aşama: f5·5/11 = 4.440 GHz, sim 4.432 GHz (−0.2 %) **agree**.
- E/cycle = N·C·VDD² (WH Eq. 5.9, PDF p.211; C = op'tan self + yük + Miller) = 33.3 fJ, sim 37.2 fJ (+11.6 %) **agree** (kısa-devre akımı).

## Düzeltmeler (naif tb'ye göre)
1. **Paylaşılan sürücü hatası:** ilk inv_tpd'de tek sürücü FO1 ve FO4 DUT'larını birden yüklüyordu (FO2) → tpd 11.5 ps (ring'den −11 % uyumsuz). Her zincire ayrı, tek-yüklü sürücü verilince 10.0 ps, ring ile −2.2 %.
2. .ic ile deterministik başlatma; startup sonrası 20 döngü ortalaması; VDD sweep'te eşik ve .ic VDD ile ölçeklenir.
3. HSPICE sweep sözdizimi `poi N …` (`list` geçersiz).

## osc_pn (HB) — YAPILMADI
`.hbosc` / `.hbnoise` bir kez denendi (lisans hatası yok, HB özelliği checkout edildi) fakat sözdizimi (`HB_ERR.8 bad hb keyword "="`, `.hbosc` satırı) 4 denemede çözülemedi; başarısız deck `osc_pn_draft_FAILED.txt` olarak saklandı, golden'a girmedi. Lisansın HB'yi desteklediği doğrulanmadı da reddedilmedi — sadece keyword hatası.

## Sınırlar
Çıkış yüklü değil; MC/mismatch yok (SAED90 lib'inde yok); tek corner (TT_12); startup süresi .ic'e bağlı; aşım (rail üstü) devre/kuplaj özelliğidir, vswing > VDD.
