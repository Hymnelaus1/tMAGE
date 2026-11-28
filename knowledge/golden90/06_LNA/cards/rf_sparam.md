# rf_sparam

**Purpose:** S-parameters, NF, stability.

**Setup rules**
- Port elements: `p1 rfin 0 port=1 z0=50 dc=0`, `p2 rfout 0 port=2 z0=50 dc=0`; NO separate 50 ohm source resistor.
- `.ac dec 400 100meg 10g` followed by `.lin noisecalc=1 sparcalc=1`; use a fine grid (400 pts/dec) for minima/peaks.
- Measures are `.meas ac ... find s11(db) at=2.4g`, `find nf at=2.4g`, `nfmin`, `k_stability_factor`. Built-in `mu_stability_factor` does not match the standard mu: compute mu from s11(r),s11(i),... in a `par()` expression (see tb).

**Working testbench:** `tb_rf_sparam.sp` (run with `tools/run_tb.py`)

**Analysis + .meas pattern**
```
.ac dec 400 100meg 10g
.lin noisecalc=1 sparcalc=1
.meas ac s11_db find s11(db) at=2.4g
.meas ac nf_db find nf at=2.4g
.meas ac k_min min k_stability_factor from=100meg to=10g
```

**Expected (golden)**
- S11 -18.6 dB, S21 19.8 dB, S12 -43.7 dB, S22 -14.4 dB, NF 1.58 dB (NFmin 0.52), S21 -3 dB band 1.53-2.91 GHz, mu_min 1.017, K_min 6.49

**Pitfalls an LLM would hit**
- Do NOT add Rs/RL in addition to the ports (double termination).
- mu_stability_factor of HSPICE returned 0.009 (< 1) for a design with K = 6.5 and |Delta| < 1: using it would wrongly call the LNA unstable.
- S21 peak (2.23 GHz) is not at 2.4 GHz: the loaded output tank has Q < 1; the match (S11 min) is at 2.43 GHz.
