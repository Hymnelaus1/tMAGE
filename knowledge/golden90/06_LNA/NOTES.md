# 06_LNA — inductively-degenerated cascode CS LNA, 2.4 GHz golden notları

**Status:** `golden_candidate` (tüm 5 tb `status: ok`, region ihlali yok, book-check'te `disagree` yok; `accepted_golden` kullanıcı onayı ister).
**Book coverage: partial** — üç kitapta LNA/NF/stability-factor teorisi **yok** (F8). Kontrol edilenler: MOS HF modeli ve fT (Razavi 11.2.2, Eq. 11.49), Miller (11.1.5), mirror (Sedra 8.2.2). `Re{Zin} = ωT·Ls` ve `f0 = 1/(2π√((Lg+Ls)Cgs))` Lee'den (kitap dışı); NF kitap dışı.

## DUT
- `lna_cs_casc` pin sırası `vdd vss rfin rfout`. M1 n12 W=240 µm (nf=120) L=0.1 µm, M2 aynı boyut cascode (gate VDD'ye), M3 diode (W=12 µm, 1/20) + ideal Iref 330 µA, Rb 10 kΩ → gate. Id1 = 8.11 mA (ideal oran 6.6 mA, Vds farkı/CLM +%23), gm1 = 119 mS, Cgs = 210 fF, Cgd = 89 fF, fT = 63 GHz, Vgs = 0.39 V (Vov ≈ 0.03 V, Vdsat 0.07 V: orta-zayıf inversiyon).
- Giriş: Cin 10 pF (DC-block), Lg 11.5 nH, Ls 0.2 nH (ideal L + seri R, R = ωL/Q, Q = 10: 17.3 Ω / 0.3 Ω). Yük: Ld 3 nH (R = 4.5 Ω) VDD'ye, Cd 0.9 pF paralel, **AC-coupled 100 Ω damping direnci** (Cdmp 10 pF + Rd; S22 < −10 dB için; DC akım çekmez), çıkış DC-block 10 pF.
- İdeal elemanlar: Iref, Lg/Ls/Ld ve seri R'ler, tüm kapasitörler, Rb, Rd, 50 Ω portlar.
- Tasarım adımları: ωT·Ls = 50 Ω hedefiyle başlandı; Cgs + Miller(Cgd) ≈ 400 fF olduğundan Lg ≈ 11.5 nH. W = 40 µm'de Lg = 73 nH ve Lg'nin 25 Ω'u NF'yi bozacaktı → W = 240 µm.

## Golden metrikler (2.4 GHz)
S11 −18.6 dB · S21 19.8 dB · S12 −43.7 dB · S22 −14.4 dB · **NF 1.58 dB** (NFmin 0.52 dB) · S21 tepe 20.0 dB @ 2.23 GHz, −3 dB bandı 1.53–2.91 GHz (1.38 GHz) · S11 min −19.0 dB @ 2.43 GHz · Re{Zin} 62.6 Ω, Im −3.8 Ω · **µ_min 1.017, µ'_min 1.009, K_min 6.49, |Δ|_max 0.974** (0.1–10 GHz) → koşulsuz kararlı · **P1dB(in) −13.4 dBm**, P1dB(out) +5.3 dBm (tran, 12 nokta) · Idd 8.44 mA, P 10.1 mW, MOS gate alanı 49.2 µm².
Hedef karşılaştırması: S11 < −10 ✓, S21 > 10 ✓, NF < 3 ✓, µ > 1 ✓. **IIP3 yapılmadı.**

## Tanım/tb düzeltmeleri
1. **HSPICE `mu_stability_factor` güvenilmez:** K = 6.5 ve |Δ| < 1 iken 0.009 (< 1) döndürüyor; standart µ ile uyuşmuyor. µ, µ' ve |Δ| S(r)/S(i)'den `par()` ifadesiyle ölçüldü (elle hesapla 0.1/1.78/3.16 GHz'te doğrulandı: K birebir, µ 1.016). 
2. `.lin` portları: ayrı 50 Ω kaynak/yük direnci eklenmez (çift terminasyon). Fine grid (400 pt/dec) gerekli, kaba gridde S11 min frekansı 2.40↔2.45 GHz oynadı.
3. P1dB tran: varsayılan toleranslarda küçük-sinyal kazanç 19.19 dB (S21 19.81 ile 0.6 dB fark); `.option accurate=1 reltol=1e-5` + `.tran 1p` ile 19.80 dB. Temel bileşen `.meas integ` (sin/cos) ile; `.hb` (sin kaynak) bu kurulumda sıfır çıkış verdi, kullanılmadı.
4. Damping direnci DC'ye bağlanınca 11 mA (tüm tank DC'si) çekiyordu → AC-coupled yapıldı.
5. S21 tepesi 2.23 GHz'te (2.4'te −0.2 dB): yüklü tank Q < 1; girişin rezonansı (S11 min) 2.43 GHz.

## Book-check (15 satır: 8 agree, 5 explainable, 0 disagree, 2 not_covered)
- fT = gm/(2π(Cgs+Cgd)) = 63.6 GHz vs 63.3 (−0.4 %); yalnız Cgs ile 90.5 GHz (+43 %).
- **Re{Zin}: kitap formu gm·Ls/Cgs = 114 Ω, sim (seri R'ler çıkarılmış) 42 Ω.** Cgd'nin cascode üzerinden Miller etkisi (Av1 = gm1/(gm2+gmb2) = 0.86) ve yalnızca Cgs akımının gm'i sürmesi; üç basitleştirme 114 / 80 / 31 Ω ile simülasyonu (42 Ω) kuşatıyor → explainable (formül Cgd→0 varsayar).
- Giriş rezonansı: yalnız Cgs → 3.21 GHz (−%24 sapma); Ceff = Cgs + Cgd(1+Av1) + Cgb = 401 fF ve seri Cin ile 2.37 GHz vs sim 2.43 (+2.4 %).
- Çıkış tank f = 1/(2π√(Ld·Ctot)) 2.71 GHz vs 2.49 (−%7.9, seri Cout); elle çözülen lumped ağ 2.64 GHz (−%5.7).
- S21 elle tahmin (Gm,eff·Rload) 20.6 dB vs 19.8 dB (−0.8 dB). Mirror: 7.77 mA vs 8.11 (+%4.3). Tran–.lin S21 tutarlılığı −0.02 dB.
- NF ve kararlılık faktörleri `not_covered`.

## Sınırlar / riskler
- NF 1.58 dB ideal Q=10 inductor, gate direnci/substrat gürültüsü modeli (SAED BSIM4) ve ideal kapasitörlerle; gerçek spiral'de çok daha kötü olur.
- S22 −14.4 dB damping direncinden (≈ 3 dB kazanç kaybı); ayrıca çıkış tankı seçici değil (Q < 1).
- Re{Zin} 62.6 Ω (50 Ω değil); S11 yine −19 dB (Im ≈ 0). Ls 0.2 nH ayarı sim ile yapıldı, kapalı form formül kullanılmadı.
- IIP3, HB, process/temp köşeleri yok. P1dB gain noktalarının doğrusal interpolasyonu (1.5 dB'lik gain dönüş adımı yok).
- `p1db_table.json` book_check.py'nin yan çıktısı; `golden.json` P1dB değerleri `result.json` ölçümlerinden interpolasyonla türetilmiştir.
