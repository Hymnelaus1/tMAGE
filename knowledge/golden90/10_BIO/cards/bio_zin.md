# Card `bio_zin` (10_BIO, analysis_id `bio_zin`)

**Purpose:** input impedance per electrode at 10 Hz and 1 kHz

**DUT:** `.include 'dut.inc'` (10_BIO; includes ../03_TSO/dut.inc and the HVT lib); pin order `elecp elecn vout vdd vss vref ibias`; X line `xb elecp elecn vout vdd vss vref ibias bio`. VDD 1.2 V, VREF 0.4 V, Ibias 20 uA to vss, CL 1 pF.

**Setup rules:** drive one electrode with 1 V ac, hold the other at VREF; Zin = 1/|i(vsrc)|. Required options: `.option abstol=1e-20 gmin=1e-20 reltol=1e-9 vntol=1e-9 itl1=500`. Saturation check: `xp.xota.m1,xp.xota.m2,xp.xota.m3,xp.xota.m4,xp.xota.m5,xp.xota.m6,xp.xota.m7,xp.xota.m8,xn.xota.m1,xn.xota.m2,xn.xota.m3,xn.xota.m4,xn.xota....`.

**Working .meas pattern / golden values:**
- `zin_elecp_10hz_ohm` = 8.00311e+08 ohm   (`.meas ac zin_elecp_10hz_ohm find par('1/im(vepp)') at=10`)
- `zin_elecp_1khz_ohm` = 8.00409e+06 ohm   (`.meas ac zin_elecp_1khz_ohm find par('1/im(vepp)') at=1k`)
- `zin_elecn_10hz_ohm` = 6.39087e+10 ohm   (`.meas ac zin_elecn_10hz_ohm find par('1/im(venn)') at=10`)
- `zin_elecn_1khz_ohm` = 6.75732e+08 ohm   (`.meas ac zin_elecn_1khz_ohm find par('1/im(venn)') at=1k`)

**Pitfalls (LLM-style mistakes):** The two electrodes are NOT symmetric: elecp ~1/(wC1) (virtual ground), elecn ~ C1 in series with C2||Cin (80x higher at 10 Hz).

**Deck:** `tb_bio_zin.sp` (this folder); values from `runs/tb_bio_zin/result.json`.
