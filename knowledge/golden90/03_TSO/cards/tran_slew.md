# Card `tran_slew` (03_TSO, analysis_id `tran_slew`)

**Purpose:** unity-gain follower, 0.25 -> 0.60 V step: SR+/- as max dV/dt, 20-80 % slope, 1 % settling

**DUT:** `.include '../03_TSO/dut.inc'`; pin order `vinp vinn vout vdd vss ibias` (X line: `xota vinp vinn vout vdd vss ibias tso`). VDD 1.2 V, Ibias 20 uA from `ibias` to vss, CL 1 pF.

**Setup rules:** step inside ICMR (0.16..0.62 V); SR from an ideal buffer + 1 F cap (i = dV/dt) and the window starting 2 ns after the edge. Devices that must be saturated: `none`.

**Working .meas pattern / golden values:**
- `sr_pos_vus` = 36.4771 V/us   (`.meas tran sr_pos_vus max par('i(vdiff)*1e-6') from=22n to=100n`)
- `sr_neg_vus` = -39.9764 V/us   (`.meas tran sr_neg_vus min par('i(vdiff)*1e-6') from=222n to=300n`)
- `t20r_s` = 2.34535e-08 s   (`.meas tran t20r_s when v(vout)=0.32 rise=1`)
- `t80r_s` = 2.9932e-08 s   (`.meas tran t80r_s when v(vout)=0.53 rise=1`)
- `sr_pos_2080_vus` = 32.4149 V/us   (`.meas tran sr_pos_2080_vus param='0.6*0.35/(t80r_s-t20r_s)*1e-6'`)
- `t80f_s` = 2.28556e-07 s   (`.meas tran t80f_s when v(vout)=0.32 fall=1`)
- `t20f_s` = 2.22002e-07 s   (`.meas tran t20f_s when v(vout)=0.53 fall=1`)
- `sr_neg_2080_vus` = -32.0428 V/us   (`.meas tran sr_neg_2080_vus param='-0.6*0.35/(t80f_s-t20f_s)*1e-6'`)
- `tset_pos_s` = 3.30995e-08 s   (`.meas tran tset_pos_s when par('abs(v(vout)-0.60)')=3.5m fall=last from=20n to=220n`)
- `settle_pos_s` = 1.30995e-08 s   (`.meas tran settle_pos_s param='tset_pos_s-20n'`)

**Pitfalls (LLM-style mistakes):** A step beyond ICMR makes the tail leave saturation; the max derivative at the input edge is Cgd/Cc feedthrough (54 V/us) and not slewing; 20-80 % under-reads the sustained slew rate.

**Deck:** `tb_tran_slew.sp` (this folder). All values come from `runs/tb_tran_slew/result.json`.
