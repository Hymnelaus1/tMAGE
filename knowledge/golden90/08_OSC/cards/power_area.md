# power_area — ring gücü ve döngü enerjisi
Aynı tb_osc_tran düzeni; entegrasyon tam 20 periyot üzerinde: `t_a_s when v(out)=0.6 rise=21`, `t_b_s … rise=41`, `e20_j integ i(vdd) from=t_a_s to=t_b_s`; `pavg_w = -1.2*e20_j/(t_b_s-t_a_s)`, `eavg_j = -1.2*e20_j/20`. **Beklenen:** 363 µW, 37.2 fJ/döngü (N·C·VDD² tahmini 33.3 fJ → +%11.6, kısa-devre akımı). Alan: 5×(1.0u+0.5u)×0.1u = 0.75 µm².
**Tuzaklar:** i(vdd) işareti (negatif); pencerenin tam döngü katı olmaması; startup'ı dahil etmek.
