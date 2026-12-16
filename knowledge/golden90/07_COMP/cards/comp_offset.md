# comp_offset — sistematik giriş offseti

**Amaç:** Kararın işaret değiştirdiği Vid'i bul (input-referred offset).
**Setup:** Vid'i −1…+1 mV, adım 10 µV tara (`.tran … sweep vid -1m 1m 10u`), her noktada `dec_v = v(outp)-v(outn)` at=0.95n; flip aralığının ortası = Vos, çözünürlük = adım. `.option accurate=1 reltol=1e-5 vntol=1n`.
**Beklenen:** simetrik DUT → flip 0…+10 µV aralığında (Vos ≈ 5 µV ≈ 0, çözünürlük 10 µV). Rastgele offset (mismatch): SAED90 lib'inde agauss/gauss/mismatch/MC yok → simüle edilemez.
**Doğrulama (kalibrasyon):** `tb_comp_offset_cal.sp` mi2'yi %1 genişletir (dwin=20n): flip 1.0…1.1 mV (≈ (Id/gm)·ΔW/W = 1.0 mV, Sedra 9.4.1).
**LLM tuzakları:** (1) Vid'i tek tek elle deneyip çözünürlüğü belirtmemek; (2) “offset = çıkış DC farkı” — çıkış dijital, offset karar eşiğidir; (3) gevşek reltol ile sayısal gürültü offseti; (4) reset sonrası SR latch başlangıç durumu: karar `find at` ile clk yüksekken (0.95 ns) okunmalı.
