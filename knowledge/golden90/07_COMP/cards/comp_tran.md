# comp_tran — StrongARM karar ve gecikme

**Amaç:** Vid = ±0.01…100 mV için doğru karar + clk->çıkış gecikmesinin log|Vid| ile değişimi (tau = C/Gm).
**Setup kuralları**
- clk 500 MHz, 0/1.2 V, 20 ps kenar; clk düşükken reset (dp, dn, P, Q = VDD). İlk clk yükselişinden ÖNCE inputlar oturmuş olmalı (DC kaynaklar).
- VCM = 0.7 V (çalışma aralığı ~0.5–1.0 V; 0.4 V'ta 1 mV'ta yanlış karar). inp = VCM+Vid/2, inn = VCM−Vid/2 (simetrik; sadece bir girişi oynatmak CM'yi de kaydırır).
- Gecikme **dinamik düğümlerden** ölçülür (|v(dp)−v(dn)| = 0.6 V), SR latch çıkışından değil (NAND gecikmesi ve glitch'i karışır).
**Çalışan .meas kalıbı**
`edd dd 0 vol='abs(v(xdut.dp)-v(xdut.dn))'` ve
`.meas tran td_s trig v(clk) val=0.6 rise=1 targ v(dd) val=0.6 rise=1`
`.meas tran dec_v find par('v(outp)-v(outn)') at=0.95n`
**Beklenen** (golden): td = 107 ps (0.1 mV), 83.5 ps (1 mV), 59.1 ps (10 mV), 34.8 ps (100 mV); decade başına ≈24 ps; tau ≈ 10.2 ps; dec_v = ±1.2 V.
**LLM tuzakları:** (1) çıkışı clk'ın ilk 50 %'sinde ölçmek (SR latch'te iki çıkış da 1 → erken “karar”); (2) `rise=1` yerine `fall` / yanlış sinyal, hold fazında ölçmek; (3) Vid'i sadece inp'ye uygulayıp VCM'yi bozmak; (4) tek Vid ile “gecikme” raporlamak — gecikme Vid'e logaritmik bağlı, Vid belirtilmeli; (5) ±1 mV'ta .tran reltol gevşekse yanlış karar (accurate=1 kullan).
