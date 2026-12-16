# Card `stb` (03_TSO, analysis_id `stb`)

**Purpose:** .lstb loop gain of the unity-gain follower: PM, GM, UGF (primary stability metric)

**DUT:** `.include '../03_TSO/dut.inc'`; pin order `vinp vinn vout vdd vss ibias` (X line: `xota vinp vinn vout vdd vss ibias tso`). VDD 1.2 V, Ibias 20 uA from `ibias` to vss, CL 1 pF.

**Setup rules:** zero-volt vbrk between vout and vinn, .ac then .lstb mode=single vsource=vbrk. Devices that must be saturated: `xota.m1,xota.m2,xota.m3,xota.m4,xota.m5,xota.m6,xota.m7,xota.m8`.

**Working .meas pattern / golden values:**
- `pm_deg` = 82.1366 deg   (`.meas lstb pm_deg phase_margin`)
- `ugf_hz` = 4.129e+07 Hz   (`.meas lstb ugf_hz unity_gain_freq`)
- `gm_db` = 26.5548 dB   (`.meas lstb gm_db gain_margin`)
- `lg0_db` = 84.9828 dB   (`.meas lstb lg0_db loop_gain_minifreq`)

**Pitfalls (LLM-style mistakes):** Measuring PM from the closed-loop |Vout/Vin| peaking instead of the loop gain; forgetting the .ac card needed by .lstb; reading GM as positive when no -180 crossing exists below 10 GHz.

**Deck:** `tb_stb.sp` (this folder). All values come from `runs/tb_stb/result.json`.
