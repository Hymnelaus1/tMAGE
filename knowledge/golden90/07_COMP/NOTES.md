# 07_COMP — StrongARM latch comparator (SAED90 TT_12, HSPICE X-2025.06-SP2)

**Status: `golden_candidate`** (book_check'te `disagree` yok; `accepted_golden` için kullanıcı onayı gerekir). `book_coverage: full` (Sedra 18.4.2 + 9.4.1).

## DUT (`dut.inc`, donduruldu)
`.subckt comp inp inn clk outp outn vdd vss dwin=0` — klasik StrongARM: clocked NMOS tail (W=2u), NMOS input pair (2u), NMOS cross-coupled (1u), PMOS cross-coupled (2u), 4 precharge PMOS (0.5u: dn, dp, P, Q), ardından NAND SR latch (n 0.5u / p 1u). Hepsi L=0.1u. Toplam çizilmiş gate alanı 2.0 µm² (19 MOS). `dwin` yalnızca offset kalibrasyon tb'si için (varsayılan 0, DUT'u değiştirmez). Ideal eleman: clk/inp/inn kaynakları. Bias pini yok.

## Testbench'ler
| tb | analysis_id | not |
|---|---|---|
| tb_comp_tran | comp_tran | 18 Vid noktası, `.tran sweep`; sonuçlar `.mt0`'dan (run_tb.py result.json yalnızca son sweep noktasını verir) |
| tb_comp_offset | comp_offset | Vid ±1 mV, adım 10 µV (çözünürlük 10 µV ≤ 0.1 mV) |
| tb_comp_offset_cal | comp_offset | kalibrasyon: mi2 %1 geniş → offset görünmeli |
| tb_comp_kickback | comp_kickback | 1 kΩ kaynak direnci |
| tb_power_area | power_area | veri her periyotta işaret değiştirir |
| tb_comp_meta_op | op (yardımcı) | clk=1.2 V, Vid=0 → metastable op, book_check için gm/C |
| tb_comp_trip_op | op (yardımcı) | `.op 0.115n` — girişin doyumda olduğu ilk an (offset formülü için) |
| tb_comp_vcm | (yardımcı) | VCM taraması: 0.5–1.0 V doğru karar (0.4 V'ta 1 mV'ta yanlış, 0.3 V'ta çok yavaş). VCM = 0.7 V seçildi |

Sweep'li tb'lerde `tools/run_tb.py` yalnızca son noktayı `result.json`'a yazar; `sweep_tools.py` `.mt0`'ı okur, `book_check.py` / `build_outputs.py` ikisini de buradan üretir (elle sayı yok).

## Önemli sonuçlar
- Tüm Vid (±0.01…±100 mV) doğru karar; |v(outp)−v(outn)| = 1.1999 V; reset fazında tutuluyor.
- td: 107 ps (0.1 mV) → 83.5 ps (1 mV) → 59.1 ps (10 mV) → 34.8 ps (100 mV). Decade başına 22.8–24.6 ps ≈ sabit → logaritmik yasa doğrulandı. Eğimden tau = 10.2 ps.
- Systematic offset: flip 0…+10 µV → Vos ≈ 5 µV ≈ 0 (simetrik devre; çözünürlük 10 µV). **Rastgele offset simüle edilemez**: SAED90 lib'inde agauss/gauss/mismatch/Monte-Carlo ifadesi yok (grep ile doğrulandı). Kalibrasyon: %1 genişlik farkı → 1.05 mV.
- Kickback (1 kΩ, Vid=10 mV): inp tepe 99.8 mV, diferansiyel tepe 16.2 mV (çoğu ortak mod).
- Enerji: 58.9 fJ/karar @ Vid=10 mV (29.5 µW @500 MHz); Vid'e göre 42.7–58.9 fJ (10–30 mV'ta tepe, SR latch glitch'i).

## Book-check özeti (bkz. book_check.json)
- tau = C/Gm, Sedra Eq. 18.35 (PDF p.1263): saf Sedra (Gm = gmn+gmp, C op'tan) tau = 6.1 ps verir, simülasyon 10.2 ps (+67 %) → **explainable_deviation**: Sedra n-pair source'larının sabit olduğunu varsayar; burada source'lar P/Q düğümlerinde, input pair (triode, gds=3.3 mS) onları gm'in ~%24'ünü bastıracak şekilde yükler, ve diferansiyel modda Cgd iki kez görülür (Miller). Aynı döngünün half-circuit genişletmesi (benim türetmem, kitapta yok): 9.8 ps → **agree** (+3.9 %).
- Faktör-2 konvansiyonu: Eq. 18.35'te v_B ve v_B̄ aynı e^{t/τ} ile büyür; diferansiyel çıkış da aynı τ ile büyüdüğü için delay–ln|Vid| eğimi −τ (çarpan yok).
- Offset Vos = (Vov/2)(Δk/k) (Sedra 9.4.1 Eq. 9.98, PDF p.652; denklem glifleri çıkarımda bozuk, form metne göre): doğrudan `Id/gm` ile → 1.00 mV, sim 1.05 mV **agree**; literal `Vov/2` (Vov=Vgs−Vth) → 0.53 mV **explainable** (kısa-kanal: Id/gm ≈ Vov, Vov/2 değil). Dikkat: op anı (0.115 ns) Id/gm(t) taranarak seçildi (0.10 V doyumda … 0.37 V triode) — Sedra statik formülü yalnızca giriş çifti doyumdayken geçerli; seçim a posteriori bir gerekçedir.
- Decade başına gecikme artışı: tahmin 22.6 ps, sim 24.4 ps **agree**.
Toplam: 3 agree, 2 explainable, 0 disagree.

## Düzeltmeler / tuzaklar
Gecikme dinamik düğümlerden, SR latch çıkışından değil; Vid simetrik uygulanır; `accurate=1` (±1 mV'ta yanlış karar riskini azaltır); sweep'te `poi` sözdizimi (`list` HSPICE'ta geçersiz).

## Sınırlar / riskler
Çıkış yükü yok; VCM yalnızca 0.3–1.0 V taranmış; sıcaklık/supply değişimi yok; offset çözünürlüğü simülatör toleransına (reltol=1e-5) bağlı; ölçülen offsetin ≈0 olması simetri sonucudur — gerçek (random) offset golden'a dahil değil. Input pair metastable op'ta triode'dadır (StrongARM'da doğal), `--expect-sat` kullanılmadı.
