# Farklı PDK'larda neden çalışmıyor? (18.12.2026)

Kaynaklar:
- validation/system_1218/REPORT.md (sistem testi, düzeltmeler öncesi motor);
- validation/tech/S3fix/REPORT.md;
- bugünkü demo koşuları (runs/*_demo_*);
- koşuların toplu görünümü: runs/gallery/index.html.

## 1. Kısa cevap
Motorun **hesapları doğru**. Ölçebildiği yerde sonuçlar yayınlanmış değerlerle uyuşuyor:
- LPCAS: kazanç 0.985, UGF 1.003, PM 1.000, PSRR 0.988, güç 0.924 oranında;
- kburp: kazanç 1.012 oranında.

Kırılan, **hesaba giden yol**. Dört kök neden var:
1. **Doyma kuralı fazla katı:** bias zinciri ve dummy transistörlerini de sayıyor.
2. **Çalışma noktası (VCM) yanlış seçiliyor:** devrenin sistematik offseti varsa yanlış nokta bulunuyor.
3. **Slew adımı bazı devrelerde yetersiz:** çift tam anahtarlanmıyor ya da çıkış yeterince salınmıyor.
4. **Netlist giriş biçimi:** düz üst seviye, sadece şematik, ilk alt devrenin DUT sanılması.

SAED90'da bunlar görünmüyordu. Oradaki devreler temiz: dummy yok, bias zinciri dışarıda, offset küçük.

## 2. Devre devre

| Devre (PDK) | En iyi sonuç | Neden kırılıyor | Hangi kök neden |
|---|---|---|---|
| **kburp** (SKY130) | 6/6 ölçüldü, ama sadece elle onaylı kartla | Otomatik kart reddediliyor: 70 transistör "doymada değil" görünüyor. Bunlar dummy'ler ve bias üreteci, sinyal yolunda değiller | 1 |
| **LPCAS** (GF180) | 1/6 | Kart reddi. Kart zorlansa bile 4 test FAIL: xm15/17/19/20'nin marjı −144 ile −248 mV arasında. Bunlar da bias zinciri cihazları. Slew'de giriş çifti tam anahtarlanmıyor (kapalı taraf I_tail'in %42'sini tutuyor) | 1, 3 |
| **BAIcO FC** (PTM130) | 5/6, ama **yanlış noktada** | Kart VCM'i 2.32 V seçiyor, tasarım noktası 1.65 V. Bu yüzden ölçülen kazanç 22.65 dB; 1.65 V'ta kazanç 88.4 dB. Yani "ölçüldü" görünse de sonuç yanlış çalışma noktasından. Slew sınırın 0.84'ü (adım akım sınırlı değil) | 2, 3 |
| **JKU 5T** (IHP) | 4/6 (düzeltmelerden sonra) | Slew: çıkış salınımı 0.2 V, ICMR sadece 0.21 V çıkıyor. AC: UGF 33.9 MHz, ilk derece kitap tahmini 63 MHz (%15'ten fazla sapma, sistem kendisi işaretledi). Nedeni henüz bilinmiyor; şüphe elle yazılmış netlistin bias / VCM değerlerinde | 2 (muhtemelen), 3 |
| JKU improved (IHP) | koşmadı | Sadece xschem şematiği var, netlist yok | 4 |
| BAIcO SSV OTA (PTM130) | koşmadı | Tam diferansiyel, CMFB'li; şu an kapsam dışı | kapsam |

## 3. Kök nedenler, kaynakları ve çözümleri

### 1) Doyma kuralı bias ve dummy transistörlerini de sayıyor
- **Şu an:** kural "tüm MOSFET'ler en az 50 mV marjla doymada olmalı" diyor. Bu kural hem kart seçimini hem test kontrolünü etkiliyor.
- **Sorun:** bias zincirindeki bazı transistörler tasarım gereği doyma dışında çalışabilir. Dummy'lerin bütün uçları raya bağlı. İkisi de sinyali taşımıyor.
- **Kaynak:**
  - Gray, Hurst, Lewis, Meyer 4e, s.483: doyma marjı olarak 100 mV kullanıyor (sinyal yolu cihazları için).
  - Bias zincirindeki triyot cihaz istisnasının kitap sayfası **henüz doğrulanmadı**; çözüm adımında eklenecek.
  - Bizim 50 mV değerimizin kaynağı yok.
- **Çözüm:**
  - Kural sadece sinyal yolundaki transistörlere uygulanacak.
  - Dummy'ler (bütün uçları raya bağlı) ve bias zinciri ayrı listelenecek.
  - Pin güveni ile bias doyması ayrı değerlendirilecek.
  - 50 mV ve 100 mV ikisi de ölçülecek; hangisinin kullanılacağına sen karar vereceksin.
- **Etkisi:** kburp, LPCAS ve BAIcO'nun kart reddi kalkar; LPCAS'ın 4 test FAIL'i çözülür.

### 2) VCM (çalışma noktası) seçimi
- **Şu an:** kart üretici ICMR'yi çıkışı besleme ortasında tutarak tarıyor.
- **Sorun:** devrenin sistematik offseti varsa (BAIcO'da 1.65 V'ta çıkış 1.18 V), bu tarama sadece bir uç noktada doymayı buluyor ve yanlış VCM'i seçiyor.
- **Kaynak:**
  - ICMR tanımı: Allen & Holberg 2e s.186.
  - Sistematik offset: A&H 2e s.312, Şekil 6.6-4; Gray 4e s.428.
- **Çözüm:**
  - ICMR taraması da testlerdeki gibi DC servo ile yapılacak.
  - Ya da kullanıcı VCM'i pin panelinde verecek (bias değerleri gibi), kaynağı "kullanıcıdan" diye kaydedilecek.
- **Etkisi:** BAIcO doğru noktada ölçülür. Muhtemelen JKU'nun dar ICMR'si de düzelir.

### 3) Slew adımı ve "çift tam anahtarlandı mı" kontrolü
- **Şu an:** adım, giriş ve çıkış aralığının içinde seçiliyor (A&H 2e Bölüm 6.6 s.316–317).
- **Sorun:** aralık dar olunca adım küçük kalıyor ve çift tam anahtarlanmıyor (LPCAS %42, BAIcO 0.84×). JKU'da ICMR 0.21 V çıktığı için çıkış ancak 0.2 V salınıyor.
- **Çözüm:**
  - Follower toleransı devrenin kazancından türetilecek (Razavi 2e Bölüm 8.1.1 s.276, Denk. 8.5–8.6).
  - "Çift anahtarlandı" kuralının, kenarı sabit bir akım kaynağıyla sınırlanan devreler (LPCAS gibi) için bir sürümü yazılacak.
  - 2. kök neden düzelince ICMR genişler ve JKU'nun adımı da büyür.

### 4) Netlist giriş biçimi
- **LPCAS:** dosya düz bir üst seviye (alt devre yok). Sarmalayıcı yazmak gerekiyor.
- **JKU improved:** sadece şematik var.
- **kburp:**
  - 4 bias pini var, arayüzde 3 yuva var;
  - ilk alt devre DUT değil (bu kısım düzeltildi, DUT artık pin haritasından alınıyor).
- **BAIcO:** bias akım pini diyotun kaynak ucunda. Kart üreticisi önceden çöküyordu; artık açık bir mesaj veriyor.
- **Çözüm (arayüz adımı):**
  - Kullanıcı PDK'yı, pinleri ve DUT'u arayüzden seçecek.
  - Arayüze 4. bias yuvası eklenecek.
  - Düz netlist için otomatik sarmalayıcı yazılacak.
  - Sadece şematik varsa "netlist gerekli" mesajı verilecek.

## 4. Zaten düzeltilenler (bugün)
- IHP'de PMOS marjı ters işaretle okunuyordu (−1048 mV, gerçek değer +405 mV). PSP modelinin .op çıktısındaki iki blok karışıyordu. Düzeltildi; JKU 1/6'dan 4/6'ya çıktı.
- BAIcO'da kart üreticisi çöküyordu; artık "Sorun / Neden / Ne yapmalı" mesajı veriyor.
- PDK ve DUT artık kullanıcıdan alınıyor; tahmin yok.

## 5. Önerilen sıra
1. **Doyma kuralı** (1. kök neden): en çok devreyi açan değişiklik. kburp, LPCAS ve BAIcO kart aşamasını kendiliğinden geçer.
2. **VCM seçimi** (2. kök neden): BAIcO'yu ve muhtemelen JKU'yu doğru noktaya getirir.
3. **Slew adımı ve follower toleransı** (3. kök neden).
4. **Arayüz:** PDK, pin, DUT ve 4. bias yuvası (4. kök neden).
5. Hepsinden sonra yabancı devreler uçtan uca tekrar koşulacak ve galeri sayfası güncellenecek.

Her adımda kabul kriteri önce yazılacak, küçük testler eklenecek ve SAED90'ın 15 devresi aynı kalmak zorunda olacak.

## 6. Dikkat
"Ölçüldü" her zaman "doğru" demek değil. BAIcO'nun 5/6'sı yanlış çalışma noktasında ölçüldü. Galeride yeşil görünen bir hücre, değerin yayınlananla ya da kitap tahminiyle karşılaştırılmasıyla birlikte okunmalı.
