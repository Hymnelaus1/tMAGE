# Koşular, farklı PDK'larda (18.12.2026, fix öncesi durum)

Bu belgedeki hiçbir sayı elle girilmedi.
- Kaynak: validation/xpdk/reference.json (motor tech-S3db; slew değerleri S3d-c ile aynı).
- Yabancı devreler: validation/tech/S3d_c/REPORT.md.
- Uygulanmamış S3e denemesi: ~/tmagev3-s3e/validation/tech/S3e/REPORT.md (commit edilmedi).

## 1. Kendi devrelerimiz (SAED90 golden'dan uyarlandı): 3 topoloji × 5 PDK
Sütunların anlamı:
- **el/kitap:** bizim elle yazdığımız HSPICE testbench'inin sonucu bölü A&H 2e formülü. DA için Denk. 5.2-21 s.188, 5.2-32 s.191, 5.2-36 s.193. TSO için s.261, 264, 270. FCO için s.304–307.
- **kitap eşiği:** kazanç, UGF ve SR için ±%15.
- **motor/el:** tMAGE motoru bölü bizim testbench'imiz, aynı çalışma noktasında. Değer motorun en kötü sapması.
- **motor SR / (I/C):** motorun slew kontrolünün baktığı oran. Kontrol sınırları 0.90–1.2 (deneysel).

| Topoloji / PDK | VDD | 6 test (ac cm ps sr off pw) | el/kitap: kazanç UGF SR↑ SR↓ | kitap eşiği | motor/el (ac,cm,ps,off,güç) | motor/el SR↑ SR↓ | motor SR / (I/C) ↑ ↓ | not |
|---|---|---|---|---|---|---|---|---|
| da/saed90 | 1.2 | ✓ ✓ ✓ ✓ ✓ ✓ | 0.97 0.95 0.94 0.89 | PASS | ≤0.0 % | 1.00 1.00 | 1.09 / 1.06 |  |
| tso/saed90 | 1.2 | ✓ ✓ ✓ ✓ ✓ ✓ | 0.96 0.97 0.83 0.96 | FAIL | ≤0.0 % | – – | 0.94 / 1.07 | hand TB vs textbook gate FAILED on SR rise (0.83); engine co |
| fco/saed90 | 1.2 | ✓ ✓ ✓ ✓ ✓ ✓ | 1.00 0.93 1.04 1.01 | PASS | ≤0.0 % | – – | 1.04 / 1.02 |  |
| da/sky130 | 1.8 | ✓ ✓ ✓ ✓ ✓ ✓ | 0.98 0.94 0.98 0.93 | PASS | ≤0.1 % | 0.90 1.00 | 1.18 / 1.15 |  |
| tso/sky130 | 1.8 | ✓ ✓ ✓ ✓ ✓ ✓ | 1.00 0.93 0.80 0.88 | FAIL | ≤0.0 % | – – | – | hand TB vs textbook gate FAILED on SR rise (0.80); engine co |
| fco/sky130 | 1.8 | ✓ ✓ ✓ ✓ ✓ ✓ | 1.00 0.82 0.92 0.96 | FAIL | ≤32.1 % | – – | 1.22 / 1.13 | hand TB vs textbook gate FAILED on UGF (0.82); engine compar |
| da/gf180 | 3.3 | ✓ ✓ ✓ ✓ ✓ ✓ | 1.00 0.91 0.93 0.77 | FAIL | ≤0.0 % | 0.42 0.39 | 1.19 / 1.03 | hand TB vs textbook gate FAILED on SR fall (0.77, mirror pol |
| tso/gf180 | 3.3 | ✓ ✓ ✓ ✓ ✓ ✓ | 1.00 0.90 0.73 0.81 | FAIL | ≤0.0 % | – – | 0.94 / 1.18 | hand TB vs textbook gate FAILED on SR rise (0.73), SR fall ( |
| fco/gf180 | 3.3 | ✓ ✓ ✓ ✓ ✓ ✓ | 0.91 0.81 1.00 0.97 | FAIL | ≤0.0 % | – – | – | hand TB vs textbook gate FAILED on UGF (0.81); engine compar |
| da/ihp | 1.5 | ✓ ✓ ✓ ✗ ✓ ✓ | 0.99 0.93 1.00 0.89 | PASS | ≤0.0 % | 1.00 1.00 | 1.43 / 1.28 |  |
| tso/ihp | 1.5 | ✓ ✓ ✓ ✓ ✓ ✓ | 0.98 0.88 0.75 0.96 | FAIL | ≤5.8 % | – – | – | hand TB vs textbook gate FAILED on SR rise (0.75); engine co |
| fco/ihp | 1.5 | ✓ ✓ ✓ ✓ ✓ ✓ | 0.99 0.87 1.11 1.05 | PASS | ≤24.0 % | – – | 1.28 / 1.13 |  |
| da/ptm130 | 1.2 | ✓ ✓ ✓ ✓ ✓ ✓ | 0.98 0.96 0.92 0.88 | PASS | ≤0.0 % | 1.00 1.00 | 1.06 / 1.03 |  |
| tso/ptm130 | 1.2 | ✓ ✓ ✓ ✓ ✓ ✓ | 0.99 0.96 0.82 0.97 | FAIL | ≤0.0 % | – – | 0.93 / 1.10 | hand TB vs textbook gate FAILED on SR rise (0.82); engine co |
| fco/ptm130 | 1.2 | ✓ ✓ ✓ ✓ ✓ ✓ | 1.00 0.92 1.03 0.99 | PASS | ≤0.0 % | – – | 1.05 / 0.99 |  |

## 2. Yabancı devreler (elle kart onayı yok, LLM yok, tech-S3dc)
| Devre (PDK) | 6 test | Not |
|---|---|---|
| kburp (SKY130) | 6/6 | kazanç / yayınlanan = 1.061 |
| BAIcO FC (PTM130) | 6/6 | kazanç / referans = 0.949 (servo VCM 1.15 V) |
| LPCAS (GF180) | 6/6 (xm3/xm4 30 mV → uyarı) | kazanç 0.991, UGF 1.001, PM 1.000, PSRR 0.989, güç 0.922 |
| JKU 5T (IHP) | 4/6 (ac_loop, tran_slew FAIL) | Bizim testbench'imiz de motorla aynı sonucu verdi. Yine de UGF/kitap = 0.537; referans DA/IHP'de bu oran 0.935. ICMR 0.21 V. m5 servo noktasında triyotta |

## 3. Slew kontrolünün geçmişi: aynı devre, farklı adımlar
| Devre | S3d-c (adım öncesi I_tail) | S3e-1 (ortalama I_tail) | S3e-2 (kenar başına I_tail) |
|---|---|---|---|
| DA/IHP (bizim) | 1.43 / 1.28 → FAIL | 1.11 / 0.99 → ölçüldü | ölçüldü |
| da5_nmos_res (SAED90) | 0.96 iniş → ölçüldü | 0.899 → FAIL | 0.904 / 0.911 → ölçüldü (kıl payı) |
| DA90_small (SAED90) | 1.07 / 1.18 → ölçüldü | 0.82 çıkış | 0.79 çıkış → FAIL |

SR değerleri üç sütunda da aynı. Değişen yalnızca kontrolün paydası, yani hangi I_tail'in okunduğu.

## 4. Gözlemler (karar değil, düşünmek için)
1. **Motor ölçümü her yerde doğru.** Motor ile bizim testbench'imiz 15 devrenin hepsinde aynı çalışma noktasında ~%0.1 içinde aynı. Sapmalar gate'in çalışma noktası farkından geliyor: FCO/SKY130 %32, FCO/IHP %24, TSO/IHP %6.
2. **Kırılan yer ölçüm değil, kontrol kuralı.** Slew kontrolü, ölçülen SR'yi birinci derece formülle (I/C) karşılaştırıp 0.90–1.2 bandına sokuyor. Bu oranın kaynakları:
   - **Kendi devrelerimiz:** 0.93 ile 1.43 arası, PDK'ya ve topolojiye göre.
   - **Kitap formülü bizim testbench'imizde bile tutmuyor:** TSO SR çıkış kenarı 5 PDK'nın hepsinde 0.73–0.83, golden dahil. GF180 DA SR inişi 0.77.

   Yani bant gerçek devrelerin dağılımından dar. Her kural değişikliği bir devreyi bandın bir tarafından öbür tarafına itiyor (bölüm 3).
3. **Kontrol iki soruyu karıştırıyor:**
   - (a) "ölçüm geçerli mi?" (adım akımla sınırlı mı, çift tam anahtarlandı mı);
   - (b) "devre birinci derece formüle uyuyor mu?" (ayna kutbu, m6'nın tam kapanmaması, kenar sızıntısı).

   (a) bir FAIL sebebi. (b) ise devrenin özelliği, ölçüm hatası değil.
4. **Payda da belirsiz.** I_tail'in ne zaman okunacağı (adım öncesi, ortalama, kenar başına) ve C_out,tot'un nasıl kestirileceği (captab) oranı ±%20–40 kaydırıyor.
5. **JKU tek gerçek "devre" sorunu.** Bizim testbench'imiz motorla aynı sonucu veriyor, ama referansla karşılaştırınca UGF ve SR çok farklı. Sebep netlistte: ayna kutbu 13 MHz, ICMR 0.21 V, m5 triyotta.
