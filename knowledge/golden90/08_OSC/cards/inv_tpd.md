# inv_tpd — tek inverter tpHL/tpLH, FO1 ve FO4
**Kural:** DUT inverter, **kendisiyle aynı bir inverter tarafından sürülür** ve FO1 için 1, FO4 için 4 aynı inverter yükler. Her zincirin sürücüsü yalnızca TEK DUT'u yüklemeli (paylaşılan sürücü FO2 görür → kenar yavaşlar, tpd %15 şişer; ilk denemede 11.5 ps, düzeltilince 10.0 ps).
`vin pulse(0 1.2 0.5n 20p 20p 0.98n 2n)`; ölçüm 2. kenar: `.meas tran tphl_fo1_s trig v(a1) val=0.6 rise=2 targ v(b1) val=0.6 fall=2` ve tplh için fall/rise; tpd = ortalama.
**Beklenen:** tpHL 10.00 ps, tpLH 10.01 ps, tpd_FO1 = 10.0 ps; tpd_FO4 = 21.9 ps; ideal 1 ps adım girişle FO1 = 7.7 ps.
**Tuzaklar:** girişi doğrudan ideal kaynakla sürmek (≈%23 küçük tpd — ring'in gerçek kenarlarını temsil etmez); 1. kenarı ölçmek; %10–90 ile 50 % karıştırmak; yükü olmayan inverter.
