# op

**Purpose:** Bias point at golden VCM = 0.90 V; all five devices must be Saturation.

**Setup rules**
- Instance line must follow pin order: `xi0 vbias vdd vinn vinp vout vss diffamp_basic` (vinp = non-inverting, m0 side).
- VDD 1.2, VBIAS 0.5 V (tail gate), CL 1 pF, VCM 0.9 V (NOT 0.6 V)
- check region of m2 (tail) first

**Working testbench:** `tb_op.sp` (run with `tools/run_tb.py`)

**Analysis + .meas pattern**
```
.dc vcm 0.9 0.9 0.1
.meas dc vout_v find v(vout) at=0.9
.meas dc net34_v find v(xi0.net34) at=0.9
.meas dc net37_v find v(xi0.net37) at=0.9
.meas dc itail_a find par('abs(i(vdd))') at=0.9
.meas dc p_w find par('abs(v(vdd)*i(vdd))') at=0.9
```

**Expected (golden)**
- Vout 0.6747 V (= |VGS5| below VDD, balanced), Itail 162.9 uA, P 195.5 uW

**Pitfalls an LLM would hit**
- Using VCM = 0.6 V puts tail m2 in triode (Vds 94 mV < Vdsat 123 mV, see user_bias_op) - Ad still looks fine but CMRR/ICMR are wrong.
- Reading Vout = VCM: balanced open-loop Vout is set by the PMOS mirror, not by VCM.
