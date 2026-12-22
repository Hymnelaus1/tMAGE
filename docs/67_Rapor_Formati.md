# docs/67: tMAGE rapor formatı (report.md) — tasarım 2026-12-22

Planlayıcı: Opus. Kullanıcı kararı (2026-12-22): "rapora sadece LLM kendi yorumlarını katabilir, değerler dümdüz script'ten gelsin".

## Kurallar

1. Raporun tamamı tek bir veri nesnesinden (`report_data.json`, koşu klasöründe) deterministik bir şablonla üretilir. Aynı veri, byte olarak aynı raporu verir.
2. Raporda görünen her sayı, birim, eşik, durum (M/F/N/WARN), neden sıralaması, seçenek metni ve gözlem metni **script'ten** gelir. Gözlem ve neden cümleleri script'in sabit metin şablonlarıdır (değer ve eşik yerleştirilir). LLM bu metinleri yazamaz, değiştiremez, silemez.
3. LLM yalnızca **yorum alanlarını** doldurur (Bölüm 10 ve tablolardaki "LLM yorumu" sütunu). Her yorum cümlesi docs/62 (b) kontrol 2'den geçer: cümledeki her sayı ve isim `report_data.json` içinde bulunmalı, türetilmiş sayı (fark, oran, toplam) yasak. Geçmeyen cümle atılır; atılan cümle sayısı raporda yazılır. LLM yoksa ya da ulaşılamazsa bölüm "LLM kullanılmadı" der; raporun geri kalanı değişmez.
4. Dil: Türkçe başlıklar ve sabit metinler. Metrik adları Türkçe + parantez içinde kod adı (örn. "Kazanç (gain)").
5. Birimler: script SI ön ekleriyle biçimler (dB, MHz/kHz, °, V/µs, µW/mW, mV, fF/pF, µA). Ham değer (SI tabanı, tam hassasiyet) `report_data.json`'da kalır. Ham sayı (2.176e+07 gibi) raporda gösterilmez.
6. Her girdi değerinin kaynağı yazılır: `kullanıcı`, `PDK varsayılanı (config/tech/<id>.json)`, `script araması`, `script kuralı (<kural adı>)`, `LLM seçimi (menü <id>, script doğruladı)`, `HSPICE ölçümü`.
7. Bir uyarıyı LLM gizleyemez: script'in her uyarısı Bölüm 6'da her zaman çıkar.

8. (Görev 2, 2026-12-22) LLM yorum cümlesi yalnızca şu maddelerden birine bağlıysa kalır ve cümlede o maddenin kimliğini taşır: uyarı `W#`, tasarım gözlemi `O#`, teşhis bloğu `G#`, ikinci VCM ölçümü `V1`, başarısız/ölçülemeyen testin test kimliği, tamam olmayan teknoloji kontrolü `c#`. Düz "ok" ölçümler hakkındaki cümle atılır. Test altındaki yorum, o teste dokunan bir maddeyi anmalıdır.
9. Yorumlar Türkçe olmalıdır. Sezgisel kontrol (deneysel, kaynak yok; `engine/commentcheck.py`): en az 2 Türkçe işaret (Türkçe harf ya da sık Türkçe sözcük) ve Türkçe işaretler İngilizce işlev sözcüklerinden çok.
10. Yalnız değeri tekrar eden cümle atılır. Sezgisel kontrol (deneysel): kimliğin yanında bir neden/sonuç kökü (çünkü, nedeniyle, yüzünden, bozar, azaltır, sapma, risk ...) bulunmalı. Sorular bu kuraldan muaftır.
11. Teknoloji özeti çıkarımı yalnız tamam olmayan bir kontrolün dokunduğu test için olur (`techbrief.CHECK_TESTS`, deneysel); temiz özette çıkarım yoktur. Özet cümleleri de Türkçe olmalıdır.
12. Atılan cümleler gerekçe başına sayılır ve raporun 10. bölümünde ("Türkçe değil: 2; yalnız değeri tekrarlıyor: 1 ...") yazılır.

## Bölümler (sıra sabit)

### 0. Başlık
`# tMAGE raporu: <iş adı>`, tarih-saat, tMAGE sürümü (git kısa commit), koşu klasörü, LLM: model@uç nokta ya da "kullanılmadı".

### 1. Özet (script)
| Test | Durum | Ana sonuç | Not |
Test başına bir satır (ac_loop, cmrr, psrr, tran_slew, offset, power_area); Durum: Ölçüldü / Başarısız / Ölçülemez (N) / Ölçüldü-uyarı. Altında tek satır: "6 testten X'i ölçüldü, Y uyarı, Z başarısız."

### 2. Girdiler ve kaynakları
| Parametre | Değer | Kaynak |
VDD, VSS, sıcaklık, köşe, PDK/tech id, DUT alt devresi, pin rolleri, VCM, bias pinleri (her biri), CL, slew adım seviyeleri, simülatör.
Kullanıcı VDD/VSS vermediyse değer tech kaydından alınır ve kaynak "PDK varsayılanı (config/tech/<id>.json)" yazılır.

### 3. Devre kartı (script)
Topoloji sınıfı ve güven, ICMR (tarama), güvenli VCM aralığı (ICMR, kenarlardan %10 içeride; A&H 2e Sec 5.2 p.186; %10 deneysel), çıkış aralığı, PDK pasifleri (model, HSPICE ile ölçülen değer), bias değerleri ve nasıl bulunduğu.

### 4. Ölçümler
| Ölçüm | Değer | Birim | Beklenen / sınır | Durum | Yöntem ve kaynak | LLM yorumu |
Sabit sıra: Kazanç, UGF, Faz payı, Bant genişliği, CMRR, PSRR, SR+ / SR−, SR oranı (ölçülen / I/C sınırı, bant 0.90–1.20), Giriş offseti, Güç. "Beklenen" kullanıcı spesifikasyonu ya da kitap sınırı; yoksa "—". Sistematik (eşleşmesiz) değerler için not: "bilgi, notlanmaz".
Kullanıcı VCM'i güvenli aralık dışındaysa ikinci ölçüm (script VCM'i) ayrı alt tabloda, aynı sütunlarla.

### 5. Kontroller (script)
- Doyma payı: | Cihaz | VDS−VDSAT (mV) | 50 mV (FAIL, deneysel) | 100 mV (WARN, Gray 4e p.483) | Durum |, yalnız sinyal yolu cihazları, test başına en kötü 3.
- Slew: sınır formülü ve kaynağı (topolojiye göre), I, C, oran, bant, pair steering.
- İşaret / yakınsama kontrolleri, servo kararı ve kuralı.

### 6. Uyarılar (script, gizlenemez)
Madde listesi; her madde kaynağıyla.

### 7. Başarısız ve ölçülemeyen testler: teşhis
Test başına: **Problem** (script mesajı) / **Neden** (script sıralaması, sabit metin) / **Seçenekler** (2–4, script tablosu) / **Kaynak** / **Kanıt** (script sayıları, birimli). LLM'in seçtiği neden veya geri dönüş varsa ayrı satır: "LLM seçimi: <menü id> (<köken>)", gerekçesi Bölüm 8'de.

### 8. Kararlar
| Karar | Soru | Script varsayılanı | Seçilen | Köken | Çağrılan skill'ler | Gerekçe (LLM) |
Köken: user_given / script_default / llm_agree / llm_pick / llm_rejected (neden) / llm_ask_user. Kullanıcı değeri olan kararlar "user_given" satırı olarak görünür, LLM'e sorulmadığı yazılır. Kaynak: decisions.json.

### 9. Tasarım gözlemleri (script)
"Ölçüm doğruysa zayıf tasarım tasarımcının sorunudur; bunlar FAIL değildir."
| # | Gözlem (script sabit metni) | Değer | Eşik | Kaynak |

### 10. LLM yorumu (etiketli, ayrı kutu)
Başlık altında sabit not: "Bu bölümü LLM yazdı. Sayılar yukarıdaki tablolardan alınmıştır; script her cümleyi kontrol etti. Ölçüm ve karar değildir."
LLM çıktısı JSON: `{"genel": "<en fazla 4 cümle>", "testler": {"<tid>": "<en fazla 2 cümle>"}, "gozlemler": "<en fazla 3 cümle>", "kullaniciya_sorular": ["..."]}`. Atılan cümle sayısı: "N cümle kontrolden geçmedi ve atıldı."

### 11. Dosyalar
Deck'ler, .lis, diagnostics.json, decisions.json, report_data.json, logs/llm yolları.

Son satır: "_Bu rapor script tarafından üretildi; sayılar doğrudan HSPICE çıktısından alındı. LLM yalnız Bölüm 10'u ve 'LLM yorumu'/'Gerekçe' alanlarını yazdı._"
