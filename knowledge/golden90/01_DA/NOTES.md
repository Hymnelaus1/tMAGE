# 01_DA — diffamp_basic (5T, active-load) golden notları

**Status:** `golden_candidate` (tüm tb `status: ok`, book-check'te `disagree` yok; `accepted_golden` için kullanıcı onayı gerekir).
**Book coverage:** partial — Ad/Acm/CMRR/BW/UGF/PM/SR/ICMR/offset için kitap formülü var; **noise için üç kitapta formül yok** (F8 benzeri), PSRR için 5T'ye özel formül yok (türetme).

## DUT ve bias
- `dut.inc` değiştirilmedi. Pin sırası `vbias vdd vinn vinp vout vss`; vinp = non-inverting (m0, mirror diode m5 tarafı), çıkış m6/m4 drain'i. Devre **PMOS current-mirror (active) load'lu NMOS-input** çifttir (catalog F4/F5 yanlış).
- Bias: VDD 1.2 V, VBIAS 0.5 V, CL 1 pF (senin değerlerin). Ideal elemanlar: VBIAS kaynağı, CL, giriş/VCM kaynakları.
- **F1 kanıtı:** VCM = 0.6 V'ta tail m2 Linear (Vds 94.4 mV < Vdsat 123.4 mV). Ad = 38.79 dB "doğru" çıkıyor ama CMRR 47.2 dB'e düşüyor (golden 74.5 dB; Rss = 1/gds = 1.6 kΩ vs 57.5 kΩ).
- **Golden VCM = 0.90 V:** `sweep_icmr.py` (her VCM'de .op, 10 mV adım) tüm 5 transistörün Saturation olduğu aralık 0.65–1.15 V (kenarlar ~0.643 / ~1.159 V'a interpolasyon), orta nokta 0.90 V. Kitap sınırları: alt = VGS1+VDSAT2 = 0.696 V (op'tan, VCM=0.9'daki değerlerle, sim 0.65), üst = VDD−|VGS3|+VTH1 = 1.140 V (sim 1.15). Kazanç maksimumu 0.4 V civarında (40.1 dB) ama orada tail triode: ICMR kriteri kazanç değil, region.

## Golden metrikler (VCM 0.9 V)
Ad 36.50 dB (66.8 V/V) · BW_3dB 2.24 MHz · UGF 148.8 MHz · PM 87.8° (.lstb follower, birincil), 86.6° (open-loop β=1) · Acm −38.05 dB · CMRR 74.54 dB (10 Hz–1 MHz) · A_vdd ≈ 0 dB, PSRR+ 36.50 dB · SR+ 149.0 / SR− 141.6 V/µs (max dV/dt; 20–80 %: 100.4 / 111.2) · 1 % settling 4.9 ns · Vos(follower) −3.98 mV · swing 0.232–1.198 V · noise 409 nV/√Hz @1 kHz, 41.4 nV/√Hz @100 kHz, 44 µVrms (1 Hz–100 kHz) · P 195.5 µW (Itail 162.9 µA) · gate alanı 9.6 µm² (netlist'ten).

## Tanım düzeltmeleri (naive/LLM kurulumlarına karşı)
1. VCM ICMR ortasından seçildi (0.6 V değil).
2. Ad için ±0.5 V AC dengeli sürüş (Vid = 1 V); tek taraflı 0.5 V yanlış normalizasyon verir (F7).
3. CMRR = Ad − Acm, aynı deck'te özdeş ikinci DUT ile (iki ayrı koşu gerekmez); AC 1 V her iki girişte aynı fazda.
4. PM için birincil `.lstb` follower (87.77°). Follower loop gain (29.8 dB) açık-çevrim dengeli Ad'den (36.5 dB) düşük: follower'da Vout = 0.9 V, m4 Vds=0.30 V ≈ triode sınırı (Vdsat 0.25 V) → ro4 küçülür. Book formülü follower op'ıyla doğrulandı.
5. SR: birincil = max |dVout/dt| (1 fF türev sensörü); 20–80 % ayrıca (F6). Adım 0.7→1.0 V seçildi: 1.1 V ICMR dışına taşıyor (follower 37 mV hatalı).
6. Noise: `.noise v(vout) vinp 1` + `.ac`; `.meas ac ... find inoise` (HSPICE'ta `.meas noise` geçersiz).

## Book-check (18 satır: 13 agree, 5 explainable, 0 disagree)
- Ad formülü (Sedra 9.111 / Razavi 10.6): −0.05 dB.
- Acm/CMRR (Sedra 9.137/9.139): +1.9/−1.8 dB sapma → **body effect** (bulk VSS'te, gm/(gm+gmb) = 0.827 = −1.65 dB); düzeltilmiş tahmin Acm −37.82 dB vs −38.05 dB.
- User-bias Acm: formül −4.3 dB, sim −8.4 dB: gm3·Rss = 0.82 ≪ 1 varsayımı bozuk (triode tail).
- Offset: küçük-sinyal loop gain ile −7.1 mV, trajectory-averaged gain ile −4.05 mV, sim −3.98 mV (explainable: kazanç Vout 0.675→0.9 V boyunca düşüyor).
- Noise: 8kTγ/gm1·(1+gm3/gm1), γ=2/3 → 6.0 nV/√Hz vs sim 7.75 (+29 %); γ=1 ile 7.35 nV (BSIM4 short-channel). Kitap-dışı formül.
- SR−: tahmin 162 (Itail/C) vs sim 141.6 (−12.8 %, agree sınırı içinde). SR+ ≠ SR− nedeni için ölçüm: tail akımı yükselen kenarda 157→193 µA, düşen kenarda 164 µA; m4/mirror düğümü gecikmesi ve m4'ün triode sınırında olması **hipotez**, izole edilmedi.
- ICMR alt sınırı kitap formülü +6 % (0.696 vs 0.65) çünkü VGS1/VDSAT VCM=0.9'daki akımla hesaplanıyor.

## Bilinen sınırlar / riskler
- Noise integrali 20 pt/dec ile kaba; flicker köşesi ~100 kHz civarı.
- `tb_user_bias_op` bilinçli olarak m2'yi `EXPECT_SAT`'ten çıkarır.
- Alan sadece netlist'ten (W·L toplamı), simülasyon değil. Mismatch/MC yok.
- PSRR yalnızca pozitif besleme; VSS PSRR yapılmadı.
- `sweep_icmr.py` ve `sweep_icmr.json` `run_tb.py` dışı (kendi HSPICE çağrısı); `run_all_01.sh` yalnızca tb'leri koşar.
- `.lstb` auto-çıktısı (`phase_margin(deg)`) ile `lstb(ph)` meas'i uyumlu (87.770 vs 87.768°).
