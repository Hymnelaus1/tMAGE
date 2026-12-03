# tMAGE v2: tasarım taslağı (2026-12-03)

v1 (/home/hym/tmage, port 8765, lab'lar 8766/8767/8791/8792) olduğu gibi kalır. v2 ayrı klasörde ve ayrı portlarda çalışır.

| | v1 | v2 |
|---|---|---|
| Ana arayüz | 8765 | **8865** (`TMAGE_PORT=8865`) |
| DA lab | 8791 | **8891** (`DA_LAB_PORT=8891 TMAGE_API=http://127.0.0.1:8865`) |
| TSO / FCO lab | (8793 / 8794 planlandı) | **8893 / 8894** |

## Amaç
v7'de LLM'in alanı çok daraltıldı: planların %92'si script önerisiyle aynı. v2'de LLM ile script daha dengeli çalışır. Script bilinen topolojilerde güvenlik ağı olarak kalır. Script'in bilmediği bir şema geldiğinde LLM deck'i kendisi yazabilmeli.

## Yapı
1. **Ortak card ve `.op`.** Script önce `.op`, ICMR, swing ve DC kazancı ölçer ve bunları `handoff_0.json` dosyasına yazar.
2. **Her analiz için ayrı LLM session'ı.** Sıra: ac_loop → cmrr+psrr → tran_slew → offset → power. Her session kendi kısa prompt'unu, ilgili pitfall'ları ve bir önceki handoff dosyasını alır.
3. **Handoff dosyası yalnızca ölçülmüş gerçekleri taşır.** Her değerin hangi `.lis` dosyasından geldiği yazılır. Modelin yorumu handoff'a girmez.
4. **İki mod.**
   - *method*: model method ve parametre seçer, deck'i script kurar (v7'deki gibi).
   - *free*: model deck bölümlerini kendisi yazar. Script'in method'u olmayan şemalarda kullanılır.
   Script her iki modda da syntax, node sayısı, faz ve sanity kontrolü yapar.
5. **Recursive düzeltme.** Bozulan analiz yalnızca kendi session'ında düzeltilir: `.lis` hatası, script kontrolü ve pitfall eşleşmesi modele geri verilir, en çok N round. Bir deck bölümü bozuksa yalnızca o bölüm yeniden yazdırılır.
6. **`.sp` template'i** `engine/combined.py` bölümlerine göre: Library / Subcircuit / Common / TB1..TBn / Analyses / Measurements. Model bölüm bölüm yazar. Son çıktı tek bir `tb_all.sp` dosyasıdır.
7. **Pitfall'lar** `knowledge/pitfalls_v2.json` dosyasında, bütün eski koşuların hatalarından çıkarılır (rapor: `docs/v2_tb_error_report.md`). Her session'a yalnızca kendi testine ve topolojisine uyan pitfall'lar verilir.

## Ölçüm (ablation)
Aynı vakalar şu koşullarla koşulur: LLM'siz / method / free / free + pitfall / handoff'lu ve handoff'suz. Golden yalnızca bağımsız ölçüt olarak kullanılır. Her testte öneriden sapma kaydedilir.

## Sıra
1. Hata raporu ve pitfall'lar (sürüyor)
2. Handoff şeması + analiz başına session (DA90'da)
3. free modu + bölüm bazlı recursive düzeltme
4. DA, TSO ve FCO lab'larının v2'ye taşınması
5. Ablation
