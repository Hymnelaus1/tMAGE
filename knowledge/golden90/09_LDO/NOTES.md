# 09_LDO — PMOS-pass LDO, error amp = kullanıcının `diffamp_basic`'i

**Status:** `golden_candidate` (book_check: 5 agree, 2 explainable_deviation, 0 disagree; `book_coverage: partial` — LDO tasarım teorisi kitaplarda yok, yalnızca feedback teorisi). `accepted_golden` için senin onayın gerekir.

## DUT (`dut.inc`)
- `ldo_pmos vin vss vbias vref vout`: EA = `xea vbias vin vref fb vgo vss diffamp_basic` (vinn = Vref = 0.75 V, **vinp = fb**: PMOS pass tersler, bu yüzden fb → vinp; `.lstb` ile doğrulandı). Pass PMOS W=70u L=0.1u. Divider R1=20k / R2=60k → Vout = 0.75·(1+1/3) = 1.0 V.
- Ideal elemanlar: Vref 0.75 V, vbias 0.5 V, tüm R/C (TC=0), ILOAD akım kaynağı.
- **Cout = 1 µF harici, ESR 0.2 Ω.** Cap-less 100 pF denendi: PM ≈ 83° (0 mA), 48° (100 µA), −0.5° (1 mA), 5° (5 mA) → kararsız (EA çıkış kutbu ile çıkış kutbu birbirine yakın). 1 µF ile çıkış kutbu dominant: PM 91° (0 mA) ve 101° (5 mA).
- **İç bleeder 15 kΩ (~67 µA) + divider 12.5 µA**: bunlar olmadan 0 mA'de pass cihaz kapanamıyor ve Vout %9 yükseliyor (EA'nın m4'ü triode'a giriyor). "0 mA yük" bu yüzden ~80 µA iç yük demek.
- 1.2 V girişte yalnız 0.2 V headroom: pass cihaz 5 mA'de triode kenarında (Vds 0.20 V, vdsat 0.25-0.34 V); hafif yükte EA m4 doyumun kenarında/triode (vds −0.21 vs vdsat −0.25). Bu yüzden EXPECT_SAT sadece EA m0,m2,m5,m6. Dropout tanımı: Vout, Vout(Vin=1.2 V, 5 mA)'nın %99'una düştüğündeki Vin−Vout.

## Sonuçlar (golden.json)
Vout = 1.0026 V (1 mA), 1.0114 V (0 mA), 0.9983 V (5 mA); load reg. −2.6 mV/mA (−1.30 %); line reg. 3.07 mV/V (0.31 %/V, 1 mA); dropout = 0.125 V (Vin = 1.113 V); PM/UGF: 91.3° / 1.75 kHz (0 mA), 100.9° / 149 kHz (5 mA); PSRR 55.1 / 59.1 / 72.8 dB (1 kHz/100 kHz/1 MHz); Iq = 240 µA (EA tail ≈136 µA baskın), P = 288 µW. Yük adımı: monoton, dinamik undershoot/overshoot yok; dip 8.8 mV = DC yük adımı; ±1 mV settling 2.1 µs (↑) / 19 µs (↓). %1 settling anlamsız (dip < 10 mV).

## Book-check
Vout = Vref(1+R1/R2): agree (0.27 %). Rout,cl = Ro/(1+T) (Sedra Eq. 11.25, PDF p.837): 5 mA'de agree (1.06 vs 1.02 Ω); 0 mA'de explainable (89 vs 29 Ω; zayıf inversiyon, gds dekadlarca değişiyor, EA m4 triode kenarı). UGF ≈ T0/(2π Ro Cout): her iki yükte agree (%0.02, %1.4). Line regulation: gate-sabit formül 17 mV/V verdi, sim 3.1 mV/V → explainable: EA çıkışı VIN'i izliyor (0.22 V VIN'e 0.26 V gate hareketi); sayısal ispat kötü koşullu olduğu için nitel açıklama. PM tanımı: sadece hedef kontrolü (≥45°).

## Sınırlar
Sadece TT/25 C; cap-less seçenek başarısız; 1 µF dış kapasite varsayımı; pass cihaz 1.2 V'ta saturasyon kenarında.
