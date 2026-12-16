# power_area — karşılaştırma başına enerji

**Amaç:** E = VDD·∫(−i(vdd))dt tek clk periyodu (rise 3 → rise 4); P = E·500 MHz; alan = ΣW·L.
**Setup:** Girişin işareti her periyotta değişir (flip reset fazına yerleştirilmiş, 1.6 n + k·2 n) → SR latch toggle eder (en kötü aktivite). Vid = 10 mV golden; Vid sweep 0.1…500 mV.
**Meas:** `.meas tran qint_c integ i(vdd) from=t_a_s to=t_b_s` ; `.meas tran e_j param='-qint_c*vdd_v'` (HSPICE'ta kaynak akımı VDD'den akan akım için negatif).
**Beklenen:** 10 mV: 58.9 fJ (29.5 µW); 0.1…500 mV aralığı 42.7…58.9 fJ; 10–30 mV'ta maksimum (SR latch glitch'i); komşu periyotlarla tutarlı (steady-state).
**LLM tuzakları:** (1) i(vdd) işaretini unutmak (negatif enerji); (2) ilk periyodu (başlangıç koşulları) almak; (3) clk kaynağının gücünü saymak/saymamak (burada sayılmaz — DUT clk sürücüsü ideal); (4) integrasyon penceresi periyodun tam katı değil.
