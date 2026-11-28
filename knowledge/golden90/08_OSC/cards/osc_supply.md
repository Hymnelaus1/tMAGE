# osc_supply — f vs VDD, Kvdd
`.param vddv=1.2`, `vdd vdd 0 'vddv'`, `.tran 1p 8n sweep vddv poi 5 1.08 1.14 1.2 1.26 1.32`. .ic ve eşik **VDD'ye göre ölçeklenmeli**: `val='0.5*vddv'`, `.ic … 'vddv*0.5'`. (HSPICE'ta `sweep … list` geçersiz, `poi N v1 v2…` kullan.) Sonuç .mt0'da (result.json yalnızca son noktayı verir).
**Beklenen:** 8.927 / 9.362 / 9.768 / 10.143 / 10.466 GHz; Kvdd (LS) = 6.43 GHz/V (uç nokta eğimi 6.41).
**Tuzaklar:** sabit 0.6 V eşik (VDD=1.32'de duty/ölçüm kayar); .ic'in VDD'den bağımsız olması; sweep sonucunu tek sayı sanmak.
