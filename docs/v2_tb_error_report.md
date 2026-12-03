# tMAGE testbench hata kataloğu (v3..v7 agent, tüm modeller)

Salt-okunur analiz, 2026-12-03. HSPICE/LLM çalıştırılmadı, /home/hym/tmage değişmedi. Makine-okunur kurallar: `/home/hym/tmage_v2/knowledge/pitfalls_v2.json` (33 kayıt).

## Kapsam (incelenen)
| Kaynak | Adet |
|---|---|
| runs/ run dizini | 435 (434 run.log, 416 stages/05_verify+report.md) |
| LLM çağrı JSON (logs/llm) | 3665 (3603 stimulus/measure, 57 agent, 5 spec/scenario); 15 model |
| work/ .sp / .lis | 7942 / 7507 (model yolu: 5910 .lis, "taslak" script-taslakları hariç) |
| batch/ | 28 öğe; 321 run.log runs/ ile birebir aynı (yeni bilgi yok) |
| bench/ | 7 dizin (Ekim, 59 .lis, 84 .sp; 8 farklı **error** satırı, yeni sınıf yok) |
| errcodes_tests / error_cards(_v2) | 13 test / 33+35 kart |
| Yedek 20261203-v1-case-history | 435 run + 27 geçici DA-lab koşusu (runs/ içinde olmayanlar da tarandı, yeni sınıf yok) |

Sürüm dağılımı (job.json): öncesi/legacy 230 (10/25-11/20, 130nm'den uyarlanmış eski devreler), v3 10, v4 ham 122, v4 defaults/slots 25, v5 2, v6 recipes 8, v7 agent 30. Modeller: qwen3:8b, qwen3:4b-instruct (+q8, 2507), command-r7b, deepseek-coder:6.7b, qwen3.5:4b(+q8), gemma4:e4b, nemotron-3-nano:4b, llama3.1:8b, qwen2.5:7b, qwen2.5-coder:7b, glm4:9b, ministral-3:8b, yi-coder:9b.
Sayım birimi sınıfa göre farklı: "yanıt" (LLM reply'ında validator hatası), ".lis" (dosya), "olay" (run.log satırı), "deck". Çakışan/aday-tekrarlı sayımlar olabilir; sayılar tahmin değil, betikle çıkarıldı. Sınıflama regex'tir, kesin değildir.

Genel: run.log'larda `Run finished SUCCESS` 321, `no valid candidate` 86. "Stage did not produce valid output in 3 attempts" 277 olay / 152 run. Modelin yazmadığı stimulus testbench'i script taslağından tamamlama: 1421 olay / 131 run; measure: 1241 / 164 (en çok power_area, offset, tran_slew, vos_temp). Yani başarı sayıları çoğu yerde model değil taslak.

## Sınıflar (sıra: sıklık x şiddet)
| # | Sınıf | Sayı | Sürüm/Model/Test | Gerçek örnek | Kök neden | Pitfall kuralı | Script yakalar mı |
|---|---|---|---|---|---|---|---|
| P02 | JSON token sınırında kesildi / tekrar döngüsü | 708 yanıt (+11 E_REPEAT_LOOP, 18 "aynı yanıt" ) | hepsi; 4b-instruct 133, command-r7b 124, deepseek-coder 91, yi-coder 57, glm4 50, gemma4 50, qwen3:8b 25 | runs/20261025_202536_da_prompt_testi/logs/llm/001_stimulus_c0_a1.json | tek çağrıda tüm testler, tekrar döngüsü | tek satırlık kompakt JSON, her testi bir kez yaz | Evet (var) |
| P01 | .meas başka dosyadaki ismi kullanıyor (gain, ad_db, bw_*, ph, t20) | 632 .lis / 218 run | tüm topoloji; tran_slew 182, cmrr 169, ac_loop 119 | 20261025_194626_da_ui_deneme cmrr.lis `Undefined ... "gainvv"` | her test ayrı dosya, model paylaşımlı sanıyor | .meas yalnız aynı deck'te tanımlı isim kullan | Evet (isim tara) |
| P07 | Yüzen giriş/bias (vinn, vinp, vbias DC yolu yok) | 151 .lis "singular supplies 1 meg" / 65 run; power_area'da vinn yüzen 81 deck/69 run, offset 44 | DA90/FCO90/TSO90/lab; qwen3:8b vbias 12 yanıt | 20261203_103617_da_lab_chk_103558 power_area.sp: sadece `vin vin 0 0.9`, power 32.6 uW (golden 195.5) | pin sadece X satırında | her giriş/bias pini V kaynağıyla sür | Evet (pin-eleman grafiği + .lis uyarısı) |
| P04 | PSRR'de AC supply'da değil | 155 mesaj (157 yanıt) / 57 run | command-r7b 41, qwen3:8b 90 (v4), 4b 13 | 20261027_024235_batch_DA_r1 stimulus 010 | AC giriş kaynağına konmuş | AC 1 supply kaynağında, girişte AC yok | Evet (var) |
| P05 | DUT satırında düğüm sayısı yanlış | 152 yanıt / 52 run; HSPICE 14 .lis (eski) | command-r7b 102, 4b 27, 8b 23; DA90 58, FCO90 39, TSO90 32 | 20261128_204550_batch_TSO90_r1 `5 nodes, tso needs 6 (…ibias)` | bias/ibias pini unutuldu | kart pin listesini aynen kopyala | Evet (var) |
| P09 | Twin-DUT'ta tekrar eden eleman/.ac ismi | 225 .lis / 69 run (cmrr 102, psrr 103); autofix `cl->cl_2` 83 | v4+ SAED90 twin yöntemi: TSO90 66, FCO90 64, DA90 55 | 20261129_021708_batch_DA90_r1 cmrr.lis `attempts to redefine cl` | kopya isimleri değiştirilmedi | her kopyaya ayrı isim, tek .ac | Evet |
| P08 | `max deriv(v(vout))` HSPICE'ta yok | 156 .lis / 81 run (155 deck) | DA90 41, TSO90 46, FCO90 49; her tran_slew taslağa düştü | 20261128_193615_batch_DA90_r1 tran_slew.sp | prompt v4 metni deriv öğretiyordu (12-01'e kadar) | iki crossing ile eğim | Evet (regex) |
| P10 | CMRR/PSRR klon deck (ad=acm, cmrr=0 kabul) | 8 validator yanıtı (+docs 38: v4'te hiç doğru üretilmedi) | v4/v5; qwen3:8b ve 4b | 20261202_220352_da_lab_chk_220331 "two DUT copies share one output node" | ortak-mod kaynağı yok, tek çıkış ölçülüyor | CM kopya + diferansiyel kopya, farklı çıkış | Kısmen (çıkış sayısı, cmrr==0) |
| P15 | Yüksek kazançta servo yok / DC nokta | 674 ac_loop deck servosuz, 26 servolu (regex): DA 233, TSO 226, FCO 215 | pre-1128 ve v3/v4 | docs/34: TSO kazanç 43.2 dB vs 59.7 dB servoyla | open-loop çıkış raya | >60 dB ise kartın servosu, 5T'de servo koyma | Evet (open-loop gain probe) |
| P12 | Analiz var .meas tipi uyuşmuyor ("analysis omitted") | 305 .lis / 142 run (tran_slew 158) | tüm | 20261025_201059 cmrr.lis `no ac outputs specified` | .meas yanlış tipte | her analiz kartına aynı tipte .meas | Evet |
| P11 | .meas sözdizimi (if/then, `find vp() when`, rakamla başlayan isim) | 233 .lis / 105 run; if/then 32 deck | ac_loop 104; TSO90/FCO90 | 20261129_010114_batch_TSO90_r3 ac_loop.lis | SPICE olmayan yapı | yalnız find..at= / when..cross=1 | Evet |
| P13 | Olmayan düğüm ölçülüyor (vout5, vout_cm, vout_ps) | 135 .lis / 75 run | offset 46, cmrr 32, psrr 29 | 20261025_204154_batch_DA_r1 cmrr.lis | isim uydurma | deck'teki düğümleri kullan | Evet |
| P14 | at= sweep dışında (vos=25) | 69 .lis + 46 deck / 27-46 run | FCO ağırlıklı (41) | 20261025_230041_batch_FCO_r1 offset.sp `.dc Vin -0.05 0.05`, `at=0.6` | sabit değer kopya | at= sweep içinde | Evet |
| P18 | Sanity aralığı dışı (sentinel 25, ±560, 5e-11, 586) | vos 201 deneme (+144/27 run, -57/16), cl_gain -560: 54/14, power 5e-11: 19/8, cmrr 16/7 | legacy ve v3/v4 | 20261026_121951_batch_DA_r1 cl_gain.sp `Rf vout f 0 1k` | eleman sözdizimi, yanlış probe | probe/kaynak/direnç kontrol | Evet (var: E_RANGE) |
| P17 | Sanity'yi geçen ama fiziksel yanlış | power 32.6 vs 195.5 uW; vos +0.1358 / -0.0525 V (golden -3.98 mV); cmrr=0 kabul; SR 71.4 (V/s birim kayması) | v4, v7 (4b power); docs 38, 42 | 20261203_103617_da_lab_chk_103558 | aralık geniş; floating giriş; birim | birinci mertebe çapraz kontrol | Kısmen (textbook katmanı) |
| P03 | JSON sözdizimi | 166 yanıt (Expecting ',' 106, Extra data 30, Unterminated 23) | command-r7b 149, deepseek 143, gemma4 85 | 20261027_030125_batch_DA_r2 measure 015 | satır sonu/kaçış | \n kaçış, fence yok | Evet |
| P06 | DUT instance eksik | 139 yanıt | command-r7b 85, 4b 22 | 20261025_202536 stimulus 002 | yalnız kaynak yazıldı | X satırı şart | Evet |
| P27 | Slew: yetersiz adım, kenar spike, birim, dar ICMR | v7: 35 tran_slew turu başarısız / 19 ok; textbook uyuşmazlık 12/6 run; 12/108 bench kaçışı | PMOS-giriş, DAX, dar ICMR | 20261203_105134_da_lab_chk_105114 (peak 2.5x ortalama) | adım <0.25 V, çıkış 80%'e ulaşmıyor | adım >=0.25 V, Itail/Ctot kontrolü | Evet (agent doğrular) |
| P16 | Yanlış DC nokta/VCM | docs/34: DA VCM 0.6 ICMR dışı; FCO 4 cihaz triode | tüm topoloji | docs/34 bölüm 3 | VCM tahmini | kart VCM, .op'ta tümü saturation | Evet (E_TRIODE) |
| P28 | Agent plan alanı aralık metni ("0.03..0.63 V") | ≥11 tur / 4 run | v7, PMOS/own netlist, 4b | 20261203_101316_own_netlist_pmos2 | prompt'tan aralığı kopyaladı | tek sayı yaz | Evet (float parse) |
| P31 | Test atlandı | 1421+1241 olay | hepsi | docs/38 P8 | model durdu/kesildi | her test id için bir giriş | Evet |
| P21,P22,P23,P24,P25,P26 | .print/.plot (117 deck), çoklu .ac (56 .lis), .meas yeniden tanımı (48), bilinmeyen komut (27), V-kaynak döngüsü (21), HSPICE düğüm uyuşmazlığı (14) | bkz. JSON | | | | | Evet |
| P19,P20,P29,P30,P32,P33 | direnç değer alanı (11), .tran adım/stop ters (11 deck), yanlış bw/PM tanımı, expect min>max (114/112 run), placeholder/fence (~111), altyapı HTTP 400/ref/kapanma (80) | bkz. JSON | | | | | Çoğu evet |

Timeout: LLM zaman aşımı 4 olay (2 run, "Connection timed out"); HTTP 400 45 olay/6 run (1 sn'de, Kasım 20 FCO, neden doğrulanmadı); bağlantı reddi 11, karşı taraf kapattı 11, HTTP 500 9. Her başarısız stimulus run 7-17 dk israf.

## Topolojiye bağlı olanlar (bilinmeyen şematiğe de yarar)
- **PMOS giriş / yön:** AC polarity ve pin eşlemesi (DAX90 reddedildi); dar ICMR (0.27-0.32 V) nedeniyle slew adımı (P27); `psrr_equals_ad` yalnız NMOS-giriş+PMOS-ayna (P17/P29).
- **5T:** open-loop ~36 dB, servo koyma (P15); twin-DUT CMRR/PSRR (P10).
- **İki kademe / folded cascode:** >60 dB (85 / 67 dB) servo şart (P15); ibias pini yüzünden pin sayısı (P05); FCO'da kaskod ayna triode (P16); FCO90 tran_slew V-kaynak döngüsü (P25).
- Diğerleri (P01-P04, P08, P11-P14, P18-P33) topolojiden bağımsız, sözdizimi/yapı hataları.

## Notlar ve sınırlar
- Eski (pre-1128) sayımlar 130nm'den uyarlanmış devreler; ölçüm kalitesi için Golden90 referans alınmalı. pre-1128'de pin sayısı validator'ı yoktu (P05 oradan 0).
- "Acde ... too small in BSIM4" uyarısı 6884 satır: zararsız, hata sayılmadı. `.param Lcmd/pVDD/pVSS` 4270 deck'te var (devre bağlamından yankı); zararsız kabul edildi, ayrıca doğrulanmadı.
- Servo ve klon tespitleri regex tahminidir (P15, P10); kesin sayı docs/34, docs/38 kanıtına dayanır.
- Yineleyen tran_slew hatası (P08) 12-01 sonrası prompt düzeltmesiyle azaldı; çoğu run (155 deck) v4-öncesi.
