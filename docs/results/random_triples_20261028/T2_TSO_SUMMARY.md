# Batch run summary

Date: 2026-11-20 15:00:04 · voting models: deepseek-coder:6.7b, qwen3:4b-instruct-2507-q8_0, qwen3:8b · candidates N=3 · tolerance 5%

| Topology | Run | Status | Time | Clusters | Winner | Flags |
|---|---|---|---|---|---|---|
| TSO | 1 | done | 1320 s | [[1], [2]] | 1 | No majority: largest cluster 1/3. |
| TSO | 2 | done | 1071 s | [[0], [1], [2]] | 0 | No majority: largest cluster 1/3. |
| TSO | 3 | done | 1378 s | [[1], [2]] | 1 | No majority: largest cluster 1/3. |

## Measurements of the winning candidates

- **TSO / run 1**: bw=9.203e+06, cl_bw=1.066e+07, cl_gain=0.0942, cl_gain_err=0.0942, cmrr=43.08, gain=43.22, gaincm=0.1428, gainpsrr=-41.87, phase_margin=87.11, psrr=41.87, slewrate=5.498e+06, t20=1.005e-06, t80=1.027e-06, tsettle=8.533e-08, tsettle_abs=1.085e-06, vfin=0.7019, vos=0.000899, vos_drift=11.6, vos_max=0.001904, vos_min=-1.025e-05, zpower=0.0001721
  - candidate 1 (qwen3:4b-instruct-2507-q8_0): testbenches completed from script drafts=[], measurements completed=[], tests that fell back to the draft=['tran_slew']
  - candidate 2 (qwen3:8b): testbenches completed from script drafts=[], measurements completed=[], tests that fell back to the draft=['ac_loop', 'tran_slew']
- **TSO / run 2**: bw=1.162e+04, cl_bw=1.066e+07, cl_gain=0.0942, cl_gain_err=0.0942, cmrr=0, gain=0.1428, gaincm=0.1428, gainpsrr=-41.87, phase_margin=169.6, psrr=41.87, slewrate=5.498e+06, t20=1.005e-06, t80=1.027e-06, tsettle=8.533e-08, tsettle_abs=1.085e-06, vfin=0.7019, vos=0.000899, vos_drift=11.6, vos_max=0.001904, vos_min=-1.025e-05, zpower=0.0001721
  - candidate 0 (deepseek-coder:6.7b): testbenches completed from script drafts=[], measurements completed=['cmrr', 'psrr', 'tran_slew', 'cl_gain', 'offset', 'vos_temp'], tests that fell back to the draft=[]
  - candidate 1 (qwen3:4b-instruct-2507-q8_0): testbenches completed from script drafts=[], measurements completed=[], tests that fell back to the draft=['tran_slew', 'cl_gain']
  - candidate 2 (qwen3:8b): testbenches completed from script drafts=[], measurements completed=[], tests that fell back to the draft=['ac_loop', 'tran_slew']
- **TSO / run 3**: bw=9.203e+06, cl_bw=1.066e+07, cl_gain=0.0942, cl_gain_err=0.0942, cmrr=43.08, gain=43.22, gaincm=0.1428, gainpsrr=-41.87, phase_margin=87.11, psrr=41.87, slewrate=5.498e+06, t20=1.005e-06, t80=1.027e-06, tsettle=8.533e-08, tsettle_abs=1.085e-06, vfin=0.7019, vos=0.000899, vos_drift=11.6, vos_max=0.001904, vos_min=-1.025e-05, zpower=0.0001721
  - candidate 1 (qwen3:4b-instruct-2507-q8_0): testbenches completed from script drafts=[], measurements completed=['tran_slew'], tests that fell back to the draft=[]
  - candidate 2 (qwen3:8b): testbenches completed from script drafts=[], measurements completed=[], tests that fell back to the draft=['ac_loop', 'tran_slew']

## Specification checks

- TSO/1: ✓ Input offset: |vos| = 0.899 mV (limit 10 mV)
- TSO/1: ✓ Closed-loop gain error: 0.0942 dB (limit 1 dB)
- TSO/2: ✓ Input offset: |vos| = 0.899 mV (limit 10 mV)
- TSO/2: ✓ Closed-loop gain error: 0.0942 dB (limit 1 dB)
- TSO/3: ✓ Input offset: |vos| = 0.899 mV (limit 10 mV)
- TSO/3: ✓ Closed-loop gain error: 0.0942 dB (limit 1 dB)

## Skipped topologies

- **COMP**: comparator.sp is a flat netlist (no .subckt). Pipeline v0 instantiates the circuit as a subcircuit; a .subckt wrapper is needed first.
- **OSC**: cmos_osc.sp is a flat netlist (no .subckt) and uses harmonic-balance (HB) analysis, which v0 does not support.