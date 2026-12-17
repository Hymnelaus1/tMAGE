# 60 — Rapor: ne yaptık, testbench'ler nasıl kuruluyor (17.12.2026)

Kendin için özet. Sayıların hepsi dosyalardan alındı; kaynak dosya parantez içinde. Motor durumu `tech-S2` etiketine göre
(S3a o sırada sürüyordu, onun değiştirdiği sabitler aşağıda "şu anki değer" olarak geçiyor).

---

## 1. Bir bakışta

- **tMAGE ne yapıyor:** kullanıcı bir op-amp/OTA netlist'i ve teknolojisini veriyor. Sistem devreyi tanıyor (kart), 6 testin
  testbench'ini kuruyor, HSPICE'ta koşuyor, sonucu ders kitabı sınırlarıyla kontrol ediyor ve raporluyor.
- **Testbench'i kim yazıyor:** başta LLM ham SPICE yazıyordu, çok bozuk çıktı. Şimdi deck'leri **betik** kuruyor; LLM yalnız
  parametre seçiyor (vcm, slew adımı vb.) ve betik o seçimi aralık ve guard'larla kontrol ediyor. LLM aritmetik yapmıyor.
- **Bugünkü durum:**
  - SAED90'da 15 devre × 6 test kararlı (3 tekrarda fark 0);
  - slew ölçümü bağımsız referansa %2,2 içinde;
  - 15/15 devre slew bandında;
  - motor artık GF180, SKY130, IHP ve PTM130 tanıyor ve transistörlerini okuyabiliyor.
- **En büyük açık:** LLM hâlâ kendi kararını vermiyor, betiğin önerisini kopyalıyor (0 bağımsız karar).

---

## 2. Akış (bir koşu nasıl ilerliyor)

```
netlist + teknoloji ──► kart (cardgen/autocard) ──► LLM plan (parametreler) ──► betik deck kurar (methods.py)
                                                                                     │
          rapor ◄── kontroller (ders kitabı, guard, aralık) ◄── HSPICE ◄────────────┘
```

1. **Kart:** netlist'ten pinler ve roller (giriş+, giriş−, çıkış, VDD, VSS, bias), topoloji, bias noktası, ICMR, Vov ve
   cihaz yolları çıkarılır.
   - Topolojiler: 5T diferansiyel yükselteç, iki katlı Miller (TSO), katlanmış kaskod (FCO).
   - Bu iş `cardgen.py`, `autocard.py` ve `topo.py`'de.
2. **Plan:** LLM her test için parametre seçer.
   - Betik ona önce `suggestions()` (önerilen değerler) ve `ranges()` (izinli aralıklar) gösterir.
   - Seçimi `check_params()` kontrol eder.
   - CMRR, PSRR ve offset'te vcm sabittir, LLM değiştiremez.
3. **Deck:** `methods.build(test, kart, subckt, parametreler)` testbench'i kurar. Tüm testlerde ortak olanlar:
   - DUT bir `.subckt` olarak bağlanır;
   - VSS ve bias kaynakları eklenir;
   - çıkışta C_L = 1 pF yük vardır;
   - teknoloji kaydından `.lib` satırı ve `.temp 25` gelir.
4. **HSPICE** koşar; `.lis` ve `.mt0` dosyaları okunur.
5. **Kontroller:**
   - ders kitabı / makullük kontrolü;
   - guard'lar (doyma marjı, vcm platosu);
   - LLM'in metnindeki sayıların yeniden kontrolü.
6. **Rapor:**
   - her metriğin kaynağı yazılır: agent_plan, script_default ya da copied_suggestion;
   - CMRR, PSRR ve Vos "sistematik (uyumsuzluk yok), TT, 25 °C" olarak etiketlenir.

---

## 3. Ölçüm testbench'leri nasıl kuruluyor (6 test)

Kod: `engine/methods.py`. Her testin bir "metot kartı" var: `ac_response`, `ac_rejection`, `slew_follower`, `offset_follower`
ve `supply_power`.

### 3.1 ac_loop: kazanç, bant genişliği, UGF, faz marjı (`build_ac_response`)

```
          vcm (DC)                       
   cm ────┬──[+0,5 V AC ∠0°]──► inp ─┐   
          │                          DUT ──► out ──┬── C_L 1 pF
          └──[0,5 V AC ∠180°]──► inn ─┘            │
                 ▲                                 │
                 └──── servo: L = 1 GH ────────────┘  (yalnız yüksek kazançta; C = 1 GF toprağa)
```

- **Uyarma:** iki girişe ters fazlı 0,5 V AC verilir, yani diferansiyel 1 V. Ortak mod vcm, DC olarak sabittir.
- **Açık döngü, ama DC noktası tutulmalı:** kazanç 60 dB'in üstündeyse küçük bir offset çıkışı raya yapıştırır.
  - Bu yüzden isteğe bağlı bir **DC servo** var: çıkıştan inn'e L = 1 GH, inn'den toprağa C = 1 GF.
  - DC'de döngü kapalıdır, çalışma noktası tutulur. AC'de (≥ 0,1 Hz) döngü açıktır.
  - Kaynak: TI Green, "Op Amp Stability Part 2" (L/C ile döngü kırma), `validation/sources/README.md`.
- **Analiz:** `.op` ve `.ac dec 20 flo … 10G`.
- **Ölçümler:**
  - `gain`: flo frekansında vdb(out);
  - `bw`: kazancın 3 dB düştüğü frekans;
  - `ugf`: vdb(out) = 0 noktası;
  - `phase_margin` = 180° + o noktadaki faz.

### 3.2 cmrr ve psrr: üç kopya, aynı çalışma noktası (`build_ac_rejection`)

Tek deck'te DUT'un üç kopyası var. Her kopyanın kendi VDD'si ve aynı vcm'i var, yani üçü de aynı DC noktasında:

| Kopya | Uyarma | Ölçülen |
|---|---|---|
| D | girişlere ±0,5 V AC (diferansiyel) | Ad = vdb(out_d) |
| C | iki girişe de aynı 1 V AC (ortak mod) | Acm = vdb(out_c) |
| S | yalnız VDD'ye 1 V AC, girişler sabit | Avdd = vdb(out_s) |

- **CMRR = Ad − Acm, PSRR = Ad − Avdd** (dB, flo frekansında).
- **Not:** netlist mükemmel eşleşmiş olduğu için bu sayı **sistematik** CMRR'dir. Gerçek CMRR'yi uyumsuzluk (mismatch)
  belirler. Bu yüzden derecelendirilmiyor; Pelgrom tahmini yalnız bilgi olarak gösteriliyor (Sansen Bölüm 12).
  PSRR yalnız PSRR+ (VDD).

### 3.3 tran_slew: kare dalga + birim kazançlı takipçi (`build_slew_follower`)

```
   vin: PULSE vl → vh (kare dalga)          
   ┌───────┐      ┌──── 
   │       │      │                  inp ─┐
 ──┘       └──────┘          vin ──────────► DUT ──► out ──┬── C_L
                                     inn ─┘          │     │
                                       ▲─────────────┘   (out = inn: takipçi)
```

- **Devre:** op-amp **birim kazançlı takipçi** olarak bağlanır (çıkış eksi girişe). Artı girişe bir **kare dalga (PULSE)**
  uygulanır.
- **Kare dalganın parametreleri** (S3a öncesi değerler):
  - gecikme TD = 5 ns;
  - kenar süresi TE_SLEW = 10 ps, çok hızlı; giriş eğimi hiçbir zaman sınırlamasın diye;
  - darbe genişliği PW = 20 ns (DA) veya 100 ns (TSO/FCO);
  - süre 2·TD + 2·PW.
  - S3a bunları devrenin kendi tahmini SR'sinden türetiyor. GF180'deki LPCAS 0,26 V/µs ile çok yavaş ve en az ~4 µs ister.
- **Adım büyüklüğü (vl → vh):** giriş çiftini tamamen bir tarafa çevirecek kadar büyük olmalı. Ancak o zaman çıkışı yalnız
  kuyruk akımı şarj eder, bu da slew'in tanımı.
  - **DA:** ICMR'nin bir ucundan diğerine.
  - **TSO:** vcm ± h, h = 3,54·max(Vov_giriş, 0,075 V).
    - Kaynak: Razavi, *Fundamentals of Microelectronics*, Bölüm 10, Denklem 10.146 (çift √2·Vov'da tam anahtarlanır),
      Sansen Bölüm 3 s.102–103.
    - 0,4 çarpanı, 20–80 % penceresinden geliyor (√2 / 0,4 = 3,54).
    - 0,075 V alt sınırı: Sansen Bölüm 1 s.19 (2nkT/q, zayıf/orta evirtim).
  - **FCO:** ICMR ± 0,20 V, raylarla kırpılır. **Kaynak yok (ampirik, E14).**
- **Benzetim:** `.option method=gear` ve `.tran`.
  - Gear kullanıyoruz, çünkü trapez integrasyon türevde salınım yapıyordu (E21/E22).
  - Eski yöntemde 1 fF'lık akım sensörü vardı ve eğimi %31'e kadar şişiriyordu.
- **Pencere:** çıkışın **gerçekte ulaştığı** salınımın %20–80'i (vout_lo…vout_hi). Çıkış kendi aralığının ucunda durabilir;
  pencere ona göre kayar.
- **Ölçüm:**
  - `sr_rise` = pencerede deriv(v(out))'un maksimumu;
  - `sr_fall` = düşen kenarda aynısı;
  - **SR = min(sr_rise, sr_fall)**;
  - bilgi için ayrıca %20–80 ortalama eğim (veri sayfası tarzı) de ölçülür.
- **Kontroller:**
  1. **Ders kitabı sınırı:**
     - oran = SR / (I / C_toplam) ve 0,90–1,20 bandında olmalı;
     - I: DA'da I_kuyruk, TSO'da min(I_kuyruk/Cc, I_çıkış/C_toplam), FCO'da her kenar için katlama akımları (Sedra 13.2.5,
       E17);
     - **C_toplam** = çıkış düğümünün toplam kapasitesi (C_L + cihaz kapasiteleri). HSPICE `.option captab` ile adımın ortasında
       ölçülür. Bugün eklendi (S0c).
     - Kaynak: Allen & Holberg 2e, Bölüm 5.2, s.193, Denklem 5.2-36: "Slew rate = Iss/C", C = "çıkış düğümünden AC toprağa
       kapasite".
  2. **Çift tam anahtarlandı mı:** pencerede kapalı taraftaki giriş transistörü I_kuyruk'un %20'sinden az taşımalı
     (`pair_steer`).
  3. **Takip:** çıkış her iki seviyeye 30 mV içinde oturmalı.
- **Yedek yol (rail step):** aralık içi adım ölçülemezse 0 → VDD tam ray adımı kullanılır. Pratikte hiç kullanılmadı; S3b'de
  güvenlik ağı olarak yeniden bağlanacak.

### 3.4 offset (`build_offset_follower`)

- Yine birim kazançlı takipçi, ama giriş **DC = vcm**.
- `.dc vin vcm±0,05`, **Vos = v(out) − v(vin)**, vcm noktasında.
- Bu da **sistematik** offset (uyumsuzluk yok). Rastgele offset için A_VT/√(WL) tahmini ayrı gösteriliyor.

### 3.5 power (`build_supply_power`)

- Tek kopya, girişler vcm'de, `.dc`.
- **P = VDD · |I(VDD)|**. Kaynaktan çekilen bias akımları da dahildir.

### 3.6 Guard'lar: yanlış çalışma noktasını yakalamak (`engine/guards.py`)

- **(a) Doyma marjı:** testin DC noktasında (`.op`) DUT'taki her MOS için |Vds| − |Vdsat| ≥ **50 mV** olmalı.
  - ac_loop, cmrr, psrr ve power'da engelleyicidir.
  - slew/offset takipçi noktasında yalnız ölçülür (senin kararın, madde 6). Slew adımı cihazları bilerek triyoda sokuyor.
- **(b) vcm kazanç platosu:** LLM'in seçtiği vcm, birkaç sonda noktası arasında doymuş en iyi noktadan **3 dB'den fazla**
  düşük kazanç veriyorsa plan reddedilir. Bu kontrol TSO/FCO'da.
- **Sonuç:** Phase-0'daki 9 kötü planın 9'u reddedildi, iyi planlardan hiçbiri reddedilmedi (W17, `validation/guards`).

---

## 4. Kronoloji (sürümler)

| Dönem | Testbench'i kim yazıyor | Ana sonuç | Sonraki adıma iten sorun |
|---|---|---|---|
| Ekim – 21 Kasım: ham LLM, Jetson/Ollama | LLM (betik taslağını düzeltiyor), 3 aday + oylama | 15 model denendi. qwen3:4b-instruct 9/9 temiz çoğunluk; command-r7b 9/9 (v3 prompt). Oylama en iyi tek modeli geçemedi (en iyi üçlü 7/9) | Çıktı kesilmesi; slew/offset/cmrr sık sık betik taslağına düşüyordu (doc 23, 27, 28, 31, 32) |
| 20–29 Kasım: golden 90 nm + modüler RAG | LLM + golden kartlar (leave-one-out) | Eski 130 nm'den taşınan referans kazançta 6 dB (DA), 41 dB (TSO), 32 dB (FCO) yanlış çıktı. LLM'in kendi metrikleri tolerans içinde: DA90 1/81, TSO90 8/81 | 26 koşunun 12'si sonuçsuz; "6/6 testbench" aslında çoğu betik taslağıydı (doc 33, 34, 38) |
| 2–3 Aralık: metot / ajan modu | betik deck kuruyor, LLM metot + parametre | Bozuk CMRR/PSRR/slew sonuçları (0 dB, −560 dB, sözdizimi hatası) bitti. DA90 18/18, tekrar farkı 0; DA90 9/9 golden tolerans içinde (doc 39, 41, 42) | Dar aralıkta slew; slew'in tek tanımı yok |
| 3 Aralık: V1 kontrol noktası | aynı | Anlık görüntü + yol haritası (doc 43) | Hatalar tekrarlanamıyor, format dağınık |
| 3–12 Aralık: V3 | analiz başına üretim; ajan planlar, betik kurar | Checkpoint, tek SPICE formatı. DA matrisi 38/72 → 72/72 koşu, metriklerin %94'ü doğru (doc 44, 46) | Slew değerleri yöntemler arasında 1,5–4 kat farklı; modeller öneriyi kopyalıyor |
| 13–17 Aralık: V4 / W serisi | betik; LLM yalnız parametre | Slew yöntemi C: referansa %2,2 (önce %31 şişme). Guard 9/9. 45 koşu, fark 0. TSO/FCO eklendi (doc 47–58) | SAED90 motora gömülü; LLM 0 bağımsız karar |
| 17 Aralık: teknoloji bağımsızlığı | aynı | aşağıda §5 | |

**Toplam:** 787 tarihî koşu, 7.018 LLM çağrısı (doc 44).

**Not:** "V1/V3/V4" adları dokümanlarda hem prompt sürümü hem kod sürümü için kullanılmış. Yukarıdaki tablo kod sürümlerini
kastediyor.

---

## 5. Bugün (17 Aralık) yapılanlar

Hepsi git dalı `tech-indep` üzerinde, yerel commit ve etiketlerle. Hiçbir şey push edilmedi.

1. **Senin kararların (docs/58 §4):**
   - follower guard yalnız ölçüm olarak kalıyor;
   - rail-step yedeği S3b'de güvenlik ağı olarak bağlanacak;
   - eskimiş 3 test güncellenecek (sona alındı);
   - fcpml analizini ben yapacaktım (yapıldı).
2. **fcpml_90 slew 0,842 çözüldü:**
   - Ölçüm doğruydu; sınır formülü yalnız C_L'ye bölüyordu.
   - Çıkış düğümünde 0,193 pF cihaz kapasitesi var: m16 drain 96 fF, m2 gate 87 fF, m8 drain 10 fF.
   - C_L taraması 0,5–4 pF: eski oran 0,73–0,96, düzeltilmiş oran 1,002–1,013 (`validation/fcpml_slew/REPORT.md`).
3. **S0, referans:** SAED90'ın 324 dosyası (kartlar ve deck'ler) sha256 ile donduruldu. `validation/tech/gate.sh` iki kez
   0 fark verdi.
4. **S0c, slew sınırı = I / C_toplam:** 15 devrenin hepsi bantta. Önce 13/15'ti; fcpml 0,842 → 1,006, da5_pmos_ref
   0,896 → 0,917.
   - Gerçek koşu parametreleriyle yeniden ölçüldü; eski oranlar %0,01 içinde tekrarlandı.
   - Diğer testlerin deck'leri bayt bayt aynı (`validation/tech/S0c/REPORT.md`).
5. **S1, teknoloji kayıtları:**
   - `config/tech/{saed90,gf180,sky130,ihp,ptm130}.json`.
   - SAED90'a özel durdurmalar kaldırıldı. VDD ve sıcaklık kayıttan geliyor, 1,2 V varsayılanı yok.
   - Motor ilk kez **GF180**'de koştu: LPCAS Idd 18,760 µA, referans 18,77 µA.
   - Ham IHP modelinde HSPICE 0 MOSFET kuruyordu; motor artık "no MOSFET" hatasıyla duruyor.
6. **S2, PDK alt devreleri içinde transistör bulma (`engine/mospath.py`):**
   - PTM130 14/14, SKY130 104/104, IHP 5/5 transistör bulundu.
   - GF180'de 20 gerçek transistör + 13 dummy var; dummy'leri HSPICE atıyor.
   - Motor LPCAS için kendi kartını kurabildi (katlanmış kaskod, ICMR 0,87–3,3 V).
   - Guard LPCAS'ta 4 bias-zinciri cihazını triyotta buldu (−250…−144 mV).
7. **Sunum:** `~/Downloads/tMAGE_ara_sunum_v2.pptx`.
8. **Şu an:** S3a, yani zaman sabitlerinin (slew darbe süresi, tran adımı, AC aralığı) devreden türetilmesi, sürüyor.

---

## 6. Açık konular ve sıradakiler

- **LLM:** 0 bağımsız karar. Oylama, LLM görülmemiş bir devrede gerçek bir karar verene kadar anlamsız.
- **S3a–S3e:**
  - 1,2 V'a ayarlı sabitler: slew adımı (FCO'nun 0,20 V'u kaynaksız), takip toleransı, guard marjı ve sonda ofsetleri,
    detdecks varsayılanları.
  - LPCAS'taki triyot cihazlar için hangi cihazlara doyma kuralının uygulanacağı S3d'de belirlenecek.
- **S4:** cihaz karakterizasyonu; A_VT, PDK'nın mismatch modellerinden okunacak.
- **S3f:** bias aramasının sabitleri.
- **S5:** pin eşleme.
- **S6:** hold-out koşuları. LPCAS yayımlanmış değerleri: 79,8 dB, 381 kHz, 89°, 0,26 V/µs.
  - **Koşmadan önce kabul ölçütlerini sen onaylayacaksın.**
- **Sonra:** eskimiş testlerin güncellenmesi ve tam test taraması.
- **vcm seçimi (E14):** FCO90 +1,87 dB, fcpml +2,37 dB sapma hâlâ açık; LLM kararı olacak.

---

## 7. Nerede ne var

| Ne | Dosya |
|---|---|
| Testbench kurucuları | `engine/methods.py` |
| Topoloji ve slew sınırı | `engine/topo.py` |
| Guard'lar | `engine/guards.py` |
| Cihaz yolları (S2) | `engine/mospath.py` |
| Teknoloji kayıtları (S1) | `config/tech/*.json`, `engine/tech.py` |
| Plan ve adımlar | `docs/59_Plan_Tech_Independence_2026-12-17.md` |
| Önceki devir | `docs/58_Status_and_Handoff_2026-12-17.md` |
| Kararlar günlüğü | `docs/recommendations_log.md` |
| Her adımın ölçüt ve raporu | `validation/tech/S*/CRITERIA.md`, `REPORT.md` |
| SAED90 kapısı | `validation/tech/gate.sh`, `validation/tech/baseline/` |
