# osc_tran — 5-stage ring (HW2 inverter), frekans / period / duty / swing / startup

**Setup kuralları**
- DC çözüm simetrik metastable noktayı verir (tüm düğümler ≈0.6 V); osilasyon sayısal gürültüye BIRAKILMAZ: `.ic v(xdut.n1)=0.55 v(xdut.n2)=0.6 … v(out)=0.6` (küçük, belirli dengesizlik). Internal düğüm adları dut.inc'te n1..n4, out.
- `.tran 1p 8n`; ölçüm startup'tan sonraki döngülerde: 50 % yükselen kesişim #21 → #41, period = t20/20.
- VDD = 1.2 V sabit, .temp 25.
**.meas kalıbı**
`.meas tran t20_s trig v(out) val=0.6 rise=21 targ v(out) val=0.6 rise=41` ; `period_s param='t20_s/20'` ; `freq_hz param='1/period_s'` ; `vmax_v max v(out) from=3n to=8n` ; duty: `trig v(out) val=0.6 rise=30 targ v(out) val=0.6 fall=30`.
**Beklenen:** f = 9.77 GHz (T = 102.4 ps), duty 49.7 %, vswing 1.30 V (vmax 1.268, vmin −0.032: rail üstü/altı aşım Cgd kuplajı), tstart ≈ 57 ps (.ic'e bağlı).
**LLM tuzakları:** (1) .ic olmadan osilasyon başlamaz (veya sadece solver gürültüsüyle başlar); (2) 1. döngüyü ölçmek (startup, 2–3× yavaş/hızlı); (3) 0.6 V yerine 0.5·VDD kullanılmazsa VDD sweep'te eşik yanlış; (4) tek periyot ölçüp ortalamamak; (5) swing'i VDD sanmak — aşım var; (6) çok kısa/uzun .tran.
