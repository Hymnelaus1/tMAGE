# Lab-style schematics for the demo

Regenerate everything (stdlib only, no HSPICE, no LLM):

    /usr/bin/python3 -I ~/tmagev3/scripts/schematic/make_all.py [example ...]

Examples: DA90_golden TSO90 FCO90 JKU5T_IHP BAICO_FC_PTM130 KBURP_FC_SKY130 LPCAS_FC_GF180.
Output: `runs/demo_assets/<example>/circuit.svg` and, when the example has a run folder, `testbench_<test>.svg`
(ac_loop, tran_slew, cmrr, psrr, offset, power_area), drawn from `<run>/work/cand0/<test>_agent.sp`.

Files: `svg.py` (canvas, symbols, overlap checker), `netlist.py` (parser, parallel merge, dummy detection, calls
`engine/topo.classify` read-only), `templates.py` (5T / two-stage Miller / folded cascode layouts),
`testbench.py` (deck reader and testbench drawings), `make_all.py` (example table, CLI).
Devices that do not fit a role are listed in the "Other devices" box; parallel devices are merged into one
symbol with "xN" and listed in that box. The script prints text/text and text/wire overlap warnings.
Third-party netlists are read in place and never copied.
