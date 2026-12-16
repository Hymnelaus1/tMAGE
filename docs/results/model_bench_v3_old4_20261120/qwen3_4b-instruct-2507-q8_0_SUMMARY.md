# Batch run summary

Date: 2026-11-20 02:36:50 · voting models: qwen3:4b-instruct-2507-q8_0, qwen3:4b-instruct-2507-q8_0, qwen3:4b-instruct-2507-q8_0 · candidates N=3 · tolerance 5%

| Topology | Run | Status | Time | Clusters | Winner | Flags |
|---|---|---|---|---|---|---|
| DA | 1 | done | 740 s | [[0, 1, 2]] | 0 | - |
| DA | 2 | done | 642 s | [[0, 1, 2]] | 0 | - |
| DA | 3 | done | 629 s | [[0, 1, 2]] | 0 | - |
| FCO | 1 | failed | 33 s | [] | None | No candidate passed the sanity rules. |
| FCO | 2 | failed | 33 s | [] | None | No candidate passed the sanity rules. |
| FCO | 3 | failed | 33 s | [] | None | No candidate passed the sanity rules. |
| TSO | 1 | done | 690 s | [[0, 2], [1]] | 0 | - |
| TSO | 2 | done | 683 s | [[0, 2], [1]] | 0 | - |
| TSO | 3 | done | 683 s | [[0, 1, 2]] | 0 | - |

## Measurements of the winning candidates

- **DA / run 1**: bw=6.998e+07, cl_bw=6.387e+07, cl_gain=-0.05721, cl_gain_err=0.05721, cmrr=67.84, gain=42.58, gaincm=-25.25, gainpsrr=-72.36, phase_margin=63.64, psrr=72.36, slewrate=2.463e+07, t20=1.001e-06, t80=1.006e-06, tsettle=1.004e-08, tsettle_abs=1.01e-06, vfin=0.6978, vos=-0.001605, vos_drift=3.368, vos_max=-0.001406, vos_min=-0.001962, zpower=0.0001614
  - candidate 0 (qwen3:4b-instruct-2507-q8_0): testbenches completed from script drafts=[], measurements completed=[], tests that fell back to the draft=['tran_slew']
  - candidate 1 (qwen3:4b-instruct-2507-q8_0): testbenches completed from script drafts=[], measurements completed=[], tests that fell back to the draft=['tran_slew']
  - candidate 2 (qwen3:4b-instruct-2507-q8_0): testbenches completed from script drafts=[], measurements completed=['tran_slew'], tests that fell back to the draft=['cl_gain']
- **DA / run 2**: bw=6.998e+07, cl_bw=6.387e+07, cl_gain=-0.05721, cl_gain_err=0.05721, cmrr=67.84, gain=42.58, gaincm=-25.25, gainpsrr=-72.36, phase_margin=63.64, psrr=72.36, slewrate=2.463e+07, t20=1.001e-06, t80=1.006e-06, tsettle=1.004e-08, tsettle_abs=1.01e-06, vfin=0.6978, vos=-0.001605, vos_drift=3.368, vos_max=-0.001406, vos_min=-0.001962, zpower=0.0001614
  - candidate 0 (qwen3:4b-instruct-2507-q8_0): testbenches completed from script drafts=[], measurements completed=['tran_slew', 'cl_gain'], tests that fell back to the draft=[]
  - candidate 1 (qwen3:4b-instruct-2507-q8_0): testbenches completed from script drafts=[], measurements completed=[], tests that fell back to the draft=['psrr', 'tran_slew']
  - candidate 2 (qwen3:4b-instruct-2507-q8_0): testbenches completed from script drafts=[], measurements completed=[], tests that fell back to the draft=['tran_slew']
- **DA / run 3**: bw=6.998e+07, cl_bw=6.387e+07, cl_gain=-0.05721, cl_gain_err=0.05721, cmrr=67.84, gain=42.58, gaincm=-25.25, gainpsrr=-72.36, phase_margin=63.64, psrr=72.36, slewrate=2.463e+07, t20=1.001e-06, t80=1.006e-06, tsettle=1.004e-08, tsettle_abs=1.01e-06, vfin=0.6978, vos=-0.001605, vos_drift=3.368, vos_max=-0.001406, vos_min=-0.001962, zpower=0.0001614
  - candidate 0 (qwen3:4b-instruct-2507-q8_0): testbenches completed from script drafts=[], measurements completed=[], tests that fell back to the draft=['tran_slew']
  - candidate 1 (qwen3:4b-instruct-2507-q8_0): testbenches completed from script drafts=[], measurements completed=['tran_slew'], tests that fell back to the draft=['psrr', 'cl_gain', 'vos_temp']
  - candidate 2 (qwen3:4b-instruct-2507-q8_0): testbenches completed from script drafts=[], measurements completed=['tran_slew'], tests that fell back to the draft=['cl_gain']
- **FCO / run 1**: no winner. candidate failed: Stage 'stimulus' did not produce valid output in 3 attempts.; candidate failed: Stage 'stimulus' did not produce valid output in 3 attempts.; candidate failed: Stage 'stimulus' did n
- **FCO / run 2**: no winner. candidate failed: Stage 'stimulus' did not produce valid output in 3 attempts.; candidate failed: Stage 'stimulus' did not produce valid output in 3 attempts.; candidate failed: Stage 'stimulus' did n
- **FCO / run 3**: no winner. candidate failed: Stage 'stimulus' did not produce valid output in 3 attempts.; candidate failed: Stage 'stimulus' did not produce valid output in 3 attempts.; candidate failed: Stage 'stimulus' did n
- **TSO / run 1**: bw=9.203e+06, cl_bw=1.066e+07, cl_gain=0.0942, cl_gain_err=0.0942, cmrr=43.08, gain=43.22, gaincm=0.1428, gainpsrr=-41.87, phase_margin=87.11, psrr=41.87, slewrate=5.498e+06, t20=1.005e-06, t80=1.027e-06, tsettle=8.533e-08, tsettle_abs=1.085e-06, vfin=0.7019, vos=0.000899, vos_drift=11.6, vos_max=0.001904, vos_min=-1.025e-05, zpower=0.0001721
  - candidate 0 (qwen3:4b-instruct-2507-q8_0): testbenches completed from script drafts=[], measurements completed=[], tests that fell back to the draft=['tran_slew']
  - candidate 1 (qwen3:4b-instruct-2507-q8_0): testbenches completed from script drafts=[], measurements completed=[], tests that fell back to the draft=['tran_slew']
  - candidate 2 (qwen3:4b-instruct-2507-q8_0): testbenches completed from script drafts=[], measurements completed=[], tests that fell back to the draft=['tran_slew']
- **TSO / run 2**: bw=9.203e+06, cl_bw=1.066e+07, cl_gain=0.0942, cl_gain_err=0.0942, cmrr=43.08, gain=43.22, gaincm=0.1428, gainpsrr=-41.87, phase_margin=87.11, psrr=41.87, slewrate=5.498e+06, t20=1.005e-06, t80=1.027e-06, tsettle=8.533e-08, tsettle_abs=1.085e-06, vfin=0.7019, vos=0.000899, vos_drift=11.6, vos_max=0.001904, vos_min=-1.025e-05, zpower=0.0001721
  - candidate 0 (qwen3:4b-instruct-2507-q8_0): testbenches completed from script drafts=[], measurements completed=[], tests that fell back to the draft=['tran_slew']
  - candidate 1 (qwen3:4b-instruct-2507-q8_0): testbenches completed from script drafts=[], measurements completed=[], tests that fell back to the draft=['tran_slew']
  - candidate 2 (qwen3:4b-instruct-2507-q8_0): testbenches completed from script drafts=[], measurements completed=['cl_gain'], tests that fell back to the draft=['psrr', 'tran_slew']
- **TSO / run 3**: bw=9.203e+06, cl_bw=1.066e+07, cl_gain=0.0942, cl_gain_err=0.0942, cmrr=43.08, gain=43.22, gaincm=0.1428, gainpsrr=-41.87, phase_margin=87.11, psrr=41.87, slewrate=5.498e+06, t20=1.005e-06, t80=1.027e-06, tsettle=8.533e-08, tsettle_abs=1.085e-06, vfin=0.7019, vos=0.000899, vos_drift=11.6, vos_max=0.001904, vos_min=-1.025e-05, zpower=0.0001721
  - candidate 0 (qwen3:4b-instruct-2507-q8_0): testbenches completed from script drafts=[], measurements completed=['tran_slew'], tests that fell back to the draft=['cl_gain']
  - candidate 2 (qwen3:4b-instruct-2507-q8_0): testbenches completed from script drafts=[], measurements completed=[], tests that fell back to the draft=['tran_slew', 'cl_gain']

## Specification checks

- DA/1: ✓ Input offset: |vos| = 1.6 mV (limit 10 mV)
- DA/1: ✓ Closed-loop gain error: 0.0572 dB (limit 1 dB)
- DA/2: ✓ Input offset: |vos| = 1.6 mV (limit 10 mV)
- DA/2: ✓ Closed-loop gain error: 0.0572 dB (limit 1 dB)
- DA/3: ✓ Input offset: |vos| = 1.6 mV (limit 10 mV)
- DA/3: ✓ Closed-loop gain error: 0.0572 dB (limit 1 dB)
- TSO/1: ✓ Input offset: |vos| = 0.899 mV (limit 10 mV)
- TSO/1: ✓ Closed-loop gain error: 0.0942 dB (limit 1 dB)
- TSO/2: ✓ Input offset: |vos| = 0.899 mV (limit 10 mV)
- TSO/2: ✓ Closed-loop gain error: 0.0942 dB (limit 1 dB)
- TSO/3: ✓ Input offset: |vos| = 0.899 mV (limit 10 mV)
- TSO/3: ✓ Closed-loop gain error: 0.0942 dB (limit 1 dB)

## Skipped topologies

- **COMP**: comparator.sp is a flat netlist (no .subckt). Pipeline v0 instantiates the circuit as a subcircuit; a .subckt wrapper is needed first.
- **OSC**: cmos_osc.sp is a flat netlist (no .subckt) and uses harmonic-balance (HB) analysis, which v0 does not support.