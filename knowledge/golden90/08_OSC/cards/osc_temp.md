# osc_temp — f vs T
`.tran 1p 8n sweep temp poi 3 -40 25 125` (.temp 25 satırı kalabilir; sweep onu ezer). **Beklenen:** −40 °C: 14.25 GHz, 25 °C: 9.768 GHz, 125 °C: 5.640 GHz (mobilite düşüşü baskın). 125 °C'de periyot 177 ps → 8 ns pencere yeterli (≥40 döngü). **Tuzaklar:** `.temp` ile `sweep temp` karıştırmak; ölçüm penceresini sıcakta çok kısa bırakmak.
