# tMAGE Golden90 — 10 topoloji için SAED90 golden testbench yol haritası

**Tarih:** 2026-11-26 · **Planlama:** Claude Opus 5.5 (high) · **Simülasyon / book-check:** Claude Sonnet 5.5 alt-ajanları
**Teknoloji:** SAED90 `TT_12` (n12/p12, VDD = 1.2 V), 25 °C · **Simulator:** HSPICE X-2025.06-SP2 · **License:** VPN license must be up

## 0. Amaç ve sınırlar

tMAGE'in LLM'lerle ürettiği testbench'leri puanlamak için her topolojide **elle doğrulanmış (golden) referans** gerekiyor. Bu klasör her topoloji için şunları üretir:

1. Native SAED90 DUT (`dut.inc`): DA için senin Custom Compiler şeman **değiştirilmeden**, diğerleri için kitaptaki standart topoloji SAED90'da kurulmuş hâliyle.
2. Her analiz için ayrı bir `tb_<test_id>.sp`, içinde `.meas` ölçümleri.
3. HSPICE ile gerçek koşu sonuçları (`runs/<tb>/result.json`).
4. **Book-check**: her metrik için kitaptaki el analizi formülü, `.op`'tan alınan gm/gds/C değerleriyle hesaplanıp simülasyonla karşılaştırılıyor. Ölçüm *tanımları* da (CMRR normalizasyonu, PM için loop-gain, SR tanımı vb.) kitaba göre düzeltiliyor.
5. tMAGE'in okuyabileceği `ref_<topo>.json` (`knowledge/ref_da.json` şeması) ve test başına recipe card.

**Kapsam dışı:** tMAGE'in kendisinde sizing/optimization yapmak. Golden DUT'ları burada bir kere tasarlayıp donduruyoruz. DA'ya dokunulmuyor, sadece testbench *operating point*'i düzeltiliyor.

**Status taxonomy** (handoff ile uyumlu): `netlist_runnable` → `sim_reproduced` → `book_checked` → `golden_candidate` → (`accepted_golden` sadece sen inceleyip onaylayınca).

## 1. Şimdiye kadarki bulgular (planlama aşaması)

| # | Bulgu | Etki | Aksiyon |
|---|---|---|---|
| F1 | Senin CC tb'nde VCM = 0.6 V, VBIAS = 0.5 V iken tail **m2 Linear** (Vds = 94 mV < Vdsat = 123 mV, Id = 135.6 µA) | CMRR ve ICMR bozuk; Ad ölçümü şans eseri doğru çıkıyor | Golden tb VCM'i ICMR sweep'iyle seçecek (Razavi 10.3 / Sedra 9.2.2: `VGS1 + VDSAT5 ≤ VCM ≤ VDD − |VGS3| + VTH1`). User-bias koşusu da bulgu olarak saklanacak |
| F2 | DA Ad (user bias) = 38.79 dB; Razavi `gm1/(gds2+gds4)` = 38.85 dB | Ad tanımı ve normalizasyon doğru | Book-check şablonu bu |
| F3 | Codex `run.py` HSPICE'ın `x` (=1e6) son ekini çözemiyor → `ugf_hz=135.99x` "missing" sayılır | tMAGE parser'ında aynı hata varsa UGF/BW kaybolur | `tools/run_tb.py` doğru çözüyor; tMAGE `engine/sim.py` kontrol edilmeli |
| F4 | tMAGE `catalog.json` DA'yı "diode-loaded" tanımlıyor; DA aslında **current-mirror (active) load** | LLM spec ajanını yanıltır | ref_da.json'da düzeltilecek |
| F5 | catalog DA portları `vinp vinn vout vdd vss`; senin DUT'unda **`vbias`** pini var ve sıra `vbias vdd vinn vinp vout vss` | Yanlış X-satırı = yanlış devre | ref JSON `port_roles` + `pin_order` zorunlu |
| F6 | tMAGE `tran_slew` SR'ı 20–80 % ile tanımlıyor; Sedra 2.8.3 / Razavi 8.x SR = slewing sırasında **max dVout/dt** | 20–80 % yalnızca lineer rampa varsayımıyla eşdeğer | Golden her ikisini de verecek, `deriv` max'ı birincil |
| F7 | Eski DA arşivinde CM uyarımı 0.5 V; `analyze_archive.py` bunu düzeltiyor ama ham `vdb(out)` CMRR'ı 6.02 dB şişirir | Normalizasyon hatası tipik LLM hatası | Recipe card'da pitfall |
| F8 | Üç kitapta **LNA/NF, LDO ve bandgap devre tasarımı yok** (yalnızca temel ilkeler var) | Bu üçünün book-check'i kısmi | `book_coverage: partial` olarak etiketlenecek, sınırlar dürüstçe yazılacak |

## 2. Klasör ve dosya sözleşmesi (bütün ajanlar uyar)

```
tMAGE_Golden90/
  common/saed90_tt12.inc        .lib '.../SAED90nm.lib' TT_12   (MOS + BJT_12 + DIODE + cap + ind + var)
  common/inverter_hw2.inc       senin HW2 inverter'ı (OSC kullanır)
  tools/run_tb.py               HSPICE çalıştır + .meas + .op tablosu → runs/<tb>/result.json
  tools/book_find.py            kitaplarda regex ara, PDF sayfa numarasıyla
  books/*.txt                   üç kitabın pdftotext çıktısı (sayfa ayracı \f)
  NN_TOPO/
    dut.inc                     .subckt; başında * PINS / * ROLES / * BIAS / * SOURCE yorumları
    tb_<test_id>.sp             test başına bir deck; .include '../common/saed90_tt12.inc' + 'dut.inc'
    runs/<tb>/result.json       run_tb.py çıktısı (elle düzenlenmez)
    book_check.py               result.json'lardan op parametrelerini okuyup kitap formüllerini hesaplar
    book_check.json             [{metric, formula, book, section, pdf_page, predicted, simulated, err_pct, verdict, note}]
    golden.json                 {metric: {value, unit, test_id, tb, tol, definition, book_ref}}
    ref_<topo>.json             tMAGE şeması: spec / scenario / stimulus / measure (knowledge/ref_da.json gibi)
    cards/<test_id>.md          recipe card: amaç, setup kuralları, çalışan tb, .meas kalıbı, beklenen aralık, pitfall
    NOTES.md                    Türkçe açıklama (teknik terimler English): DUT, bias, düzeltmeler, sınırlar, status
```

**Kurallar**

- Python: her zaman `/usr/bin/python3 -I` (PATH'teki `python3` Synopsys'in, `-I` ile açılmıyor). HSPICE'ı yalnızca `tools/run_tb.py` ile çalıştır (LD_LIBRARY_PATH temizler, lisans hatasında 3 kez dener).
- `.option post=2 measdgt=7`; `.temp 25`; analog DUT'larda `.op` her tb'de olur.
- `.meas` isimleri küçük harf + birim son eki: `_db _hz _deg _v _a _w _s _ohm _v_v _v_a _ppm_c _j _vrms _v_rthz`.
- Her analog tb `--expect-sat` ile koşulur; hedef doyumda olmayan transistör = tb/bias hatası (aksi bilinçli ise NOTES'ta gerekçe).
- **Uydurma sayı yok.** Her `value` bir `result.json`'dan gelir; book-check `predicted` değeri formül + op parametreleriyle hesaplanır.
- Ideal kaynaklar (Iref, Vref, ideal L) yalnızca **DUT bias/spec pinleri** olarak kabul; `metadata`'da `ideal_elements` listesine yazılır.

**Book-check verdict kuralı:** `agree` (|err| ≤ 15 %, dB'de ≤ 1.5 dB) · `explainable_deviation` (fark var, nedeni yazılı: short-channel, gmb, ikinci pol vb.) · `disagree` (tb veya tanım yanlış → düzeltilir ve yeniden koşulur).

**tMAGE karşılaştırma toleransları (golden.json `tol`):** dB ±0.5 dB · frekans ±5 % · faz ±2° · gerilim ±1 % (min 2 mV) · akım ±2 % · zaman ±5 % · ppm/°C ±10 % · noise ±10 %.

## 3. Topoloji planı

Kitap kısaltmaları: **SS** = Sedra/Smith *Microelectronic Circuits* (PDF sayfa = kitap sayfa + 30), **RZ** = Razavi *Fundamentals of Microelectronics*, **WH** = Weste/Harris *CMOS VLSI Design*. Sayfalar PDF sayfasıdır; ajan teyit eder.

### 01 DA — senin `diffamp_basic` (5T, active load) · ajan A
- DUT: değişmez. Bias pinleri: VBIAS = 0.5 V (senin değerin), CL = 1 pF (senin değerin). VCM: ICMR ortasından seçilecek (F1).
- Testler: `op` · `dc_transfer` (ICMR VCM sweep, çıkış swing, Vout(Vid)) · `ac_loop` (Ad, BW_3dB, UGF, PM β=1 open-loop) · `cmrr` · `psrr` · `tran_slew` (unity-gain follower, SR±, 1 % settling) · `offset` (follower systematic Vos) · `noise` (input-referred @1 kHz, 1–100 kHz integral) · `power_area` · ek: `user_bias_op` (F1'in kanıtı).
- Kitap: RZ 10.3/10.5/10.6 (p.489, 506, 511): `Ad = gm1(ro2||ro4)`, CMRR; SS 9.5 (p.657–669): `Acm ≈ −1/(2 gm3 RSS)`, `CMRR ≈ 2 gm RSS · gm3(ro2||ro4)`; SR = Itail/CL (SS 13.1.6 mantığı, RZ p.403); ICMR (SS 9.2.2).

### 02 CM — current mirror · ajan A
- DUT: `cm_basic` (NMOS 1:1) ve `cm_cascode` (NMOS cascode). Iref = 20 µA ideal (bias spec). L ≥ 0.5 µm önerilir.
- Testler: `op` · `cm_dc` (Vout sweep 0→1.2: ratio @Vout=VGS, ratio @0.6 V, compliance (Iout %1 band), Rout = ΔV/ΔI) · `cm_ac_rout` (AC ile Rout) · `cm_iref_sweep` (Iref 2–100 µA, ratio hatası).
- Kitap: RZ 9.1/9.2 (p.420, 436, 447): `Rout_basic = ro`, `Rout_casc ≈ gm2 ro2 ro1`; SS 8.2, 8.7 (p.533–589): compliance `Vov` vs `Vth + 2Vov`.

### 03 TSO — two-stage Miller OTA (SS Fig. 13.1 topolojisi) · ajan B
- DUT: SS 13.1 ile aynı yapı (PMOS input pair, NMOS mirror, NMOS CS 2. kat, Cc + Rz), Ibias ideal (ör. 20 µA) diode-connected bias'a. CL = 1 pF. Hedef (zorunlu değil): A0 ≥ 60 dB, PM ≥ 60° unity-gain.
- Testler: `op` · `ac_loop` (open-loop, DC servo L=1 kH/C=1 kF ile; A0, GBW, BW_3dB) · `stb` (`.lstb` unity-gain follower: PM, GM, UGF — **PM için birincil**) · `cmrr` · `psrr` (+ ve −) · `tran_slew` · `cl_gain` (gain = 2 non-inverting) · `offset` · `dc_transfer` (swing, ICMR) · `noise` · `power_area`.
- Kitap: SS 13.1 (≈p.968+): `A1 = gm1(ro2||ro4)`, `A2 = gm6(ro6||ro7)`, `GBW = gm1/(2πCc)`, `fp2 ≈ gm6/(2πC2)`, `fz = 1/(2πCc(1/gm6 − R))`, `SR = I/Cc`; RZ 12.8.4 (p.662) ve SS 11.9.1 (p.883) PM tanımı.

### 04 FCO — folded-cascode OTA (SS 13.2) · ajan C
- DUT: SS 13.2 yapısı, single-ended çıkış, wide-swing cascode mirror; 1.2 V headroom dar → Vov ≈ 0.1–0.15 V. Bias: tek Ibias'tan bias network tercih; ideal VB'ler ancak `bias pin` olarak.
- Testler: `op` · `ac_loop` · `stb` · `cmrr` · `psrr` · `tran_slew` · `dc_transfer` (çıkış swing, ICMR) · `noise` · `power_area`.
- Kitap: SS 13.2 (≈p.986+): `Gm = gm1`, `Ro = (gm ro ro)||(gm ro ro)`, `A0 = Gm Ro`, `ft = Gm/(2πCL)`, `SR = I/CL`, swing sınırları.

### 05 BGR — bandgap reference (Banba sub-1 V, VPNP) · ajan D
- DUT: SAED90 `VPNP`, N = 8, Banba current-mode (1.2 V'ta klasik 1.2 V çıkış sığmaz). Op-amp: senin `diffamp_basic`'in **aynısı** (`../01_DA/dut.inc` include) ICMR uyarsa; uymazsa yerel 5T, gerekçeli. Startup devresi zorunlu.
- Testler: `op` · `temp_sweep` (−40…125 °C, box-method ppm/°C) · `supply_sweep` (line regulation 1.08–1.32 V, min supply) · `psrr` (@1 kHz, 1 MHz) · `tran_start` (VDD ramp, Vref final, t_settle; sıfır-akım durumuna kilitlenmeme) · `power_area`.
- Kitap: **kısmi** — SS/RZ: `ΔVBE = VT ln N` (PTAT), `dVBE/dT ≈ −2 mV/K`, `VT = kT/q`; WH p.153 vertical pnp. Banba denklemi kitap dışı → `book_coverage: partial`.

### 06 LNA — inductively-degenerated cascode CS LNA, 2.4 GHz · ajan C
- DUT: n12 cascode, Lg/Ls/Ld (ideal L + seri R ile Q≈10, belgelenmiş), 50 Ω portlar, bias current mirror'dan.
- Testler: `op` · `rf_sparam` (`.lin` S11, S21, S12, S22, NF, NFmin, K/µ stability tüm band, S21 −3 dB band) · `power_area` · opsiyonel P1dB (`.tran`/`.hb` lisans varsa).
- Kitap: **kısmi** — temel MOS small-signal (Cgs, gm) RZ/SS: `Re{Zin} = gm Ls/Cgs = ωT Ls`, `f0 = 1/(2π√((Lg+Ls)Cgs))`. NF teorisi kitaplarda yok.

### 07 COMP — StrongARM latch comparator · ajan E
- DUT: klasik StrongARM (clocked tail, input pair, cross-coupled inverters, 4 precharge PMOS) + çıkış SR latch/inverter, 1.2 V, clk 500 MHz.
- Testler: `comp_tran` (±1 mV, ±10 mV, ±100 mV doğru karar; clk→out delay vs |Vid|) · `comp_offset` (Vid sweep / binary search ile systematic offset) · `comp_kickback` (1 kΩ kaynak empedansında giriş tepe bozulması) · `power_area` (energy/conversion).
- Kitap: SS 18.4.2 sense amplifier / latch rejenerasyonu: `v(t) = v0 e^{t/τ}`, `τ = C/gm` → `delay ≈ τ ln(VDD/(2·A·Vid))` eğimi; WH sense amp/latch bölümleri.

### 08 OSC — 5-stage ring oscillator (senin HW2 inverter'ın) · ajan E
- DUT: `common/inverter_hw2.inc` × 5 (gerekirse 7/11 aşamalı varyant ayrı subckt).
- Testler: `osc_tran` (f, period, duty, Vswing, startup time) · `osc_supply` (f vs VDD 1.08–1.32 → Kvdd) · `osc_temp` · `inv_tpd` (aynı yükte tek inverter tpHL/tpLH) · `power_area` (P, energy/cycle). Phase noise: HB lisansı varsa opsiyonel.
- Kitap: WH p.185 (`f = 1/(2 N tpd)`), WH 4.3–4.4 Elmore / logical effort; SS 18.4.1 ring oscillator.

### 09 LDO — PMOS pass LDO · ajan D
- DUT: PMOS pass device + error amp = senin `diffamp_basic` (include) + feedback divider; Vref ideal (bias spec, ör. 0.7 V); Vout ≈ 1.0 V @ Vin 1.2 V; IL 0–5 mA; Cout seçimi gerekçeli (cap-less ~100 pF ya da harici + ESR).
- Testler: `op` · `ldo_line` (1.1–1.32 V) · `ldo_load` (0–5 mA) · `ldo_dropout` · `stb` (min/max yükte PM, UGF) · `psrr` (1 kHz/100 kHz/1 MHz) · `ldo_tran_load` (undershoot/overshoot/settling) · `power_area` (Iq).
- Kitap: **kısmi** — SS 11 feedback: `Rout,cl = Ro/(1+Aβ)` → load regulation tahmini, line regulation; RZ 12.8.4 PM; RZ Fig. 3.43 regulator blok diyagramı.

### 10 BIO — capacitive-feedback biopotential amplifier · ajan B
- DUT: Harrison–Charles tipi AC-coupled, kapasitif geri beslemeli amplifikatör; OTA = `../03_TSO/dut.inc` (aynı hücre), C1/C2 = 100 (40 dB), MOS pseudo-resistor geri besleme (HPF < 1 Hz). Simetrik giriş (iki elektrot da C1 üzerinden).
- Testler: `bio_band` (midband gain @100 Hz/1 kHz, HPF ve LPF köşeleri) · `cmrr` (@50 Hz, 60 Hz, 1 kHz) · `psrr` · `noise` (input-referred, 1 Hz–10 kHz integral Vrms, @1 kHz spot, NEF) · `bio_offset_tol` (±300 mV elektrot DC offset ile tran: gain ve çıkış saturasyonsuz) · `bio_zin` (@10 Hz, 1 kHz) · `power_area`.
- Kitap: SS 2.x generalized inverting `Av = −Z2/Z1 = −C1/C2`, CMRR tanımı, SS 2.4.2 instrumentation amplifier (p.113) bağlamı; pseudo-resistor ve NEF kitap dışı → `partial`.

## 4. Ajan dağılımı (paralel, Sonnet 5.5)

| Ajan | Topolojiler | Bağımlılık |
|---|---|---|
| A | 01_DA, 02_CM | 01_DA/dut.inc sabit (hazır) |
| B | 03_TSO → 10_BIO | BIO, TSO'nun dondurulmuş dut.inc'ini kullanır |
| C | 04_FCO, 06_LNA | yok |
| D | 05_BGR, 09_LDO | 01_DA/dut.inc (sabit) |
| E | 07_COMP, 08_OSC | common/inverter_hw2.inc |

HSPICE lisansı ortak: run_tb.py lisans hatasında bekleyip yeniden dener. Ajanlar birbirinin klasörüne yazmaz.

## 5. Kabul kriterleri (topoloji başına "golden_candidate")

- [ ] Tüm tb'ler `status: ok`, `region_violations` boş (ya da gerekçeli)
- [ ] Her metrik `golden.json`'da, değeri bir `result.json`'dan
- [ ] Her ana metrik için `book_check.json` satırı; `disagree` kalmamış
- [ ] `ref_<topo>.json` tMAGE şemasında, pin sırası ve port rolleri doğru
- [ ] `cards/` her test için pitfall'larıyla
- [ ] NOTES.md: varsayımlar, ideal elemanlar, book coverage, status

## 6. Entegrasyon (Opus, ajanlardan sonra)

1. Tüm tb'leri tek komutla yeniden koşmak için `tools/run_all.py`; sonuçların tekrar üretilebildiğini doğrula.
2. Her ajan çıktısını incele: tanım hataları, normalizasyon, region, book-check gerekçeleri.
3. `GOLDEN_INDEX.json` + özet rapor: topoloji × metrik tablosu, book-check verdict'leri, status.
4. tMAGE'e aktarım: `knowledge/ref_<topo>.json` + `cards/`; catalog düzeltmeleri (F4, F5, F6) ve parser kontrolü (F3) için öneri listesi.
