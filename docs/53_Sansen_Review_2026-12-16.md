# Sansen review: our past errors and the areas we filled too quickly (2026-12-16)

Reviewer: Opus 5.5. Source: W. Sansen, *Analog Design Essentials*, Springer 2006 (local PDF, not committed — copyrighted).
Nothing here is applied. Each finding that would change tMAGE becomes an E-item with a criterion written before it is measured (user rule).

## 1. What Sansen confirms (our current model is right)
| Our rule | Sansen | Where |
|---|---|---|
| tso slew limit = min(I_tail/Cc, I_out/(C_L+Cc)) | "Normally it is the internal Slew Rate which establishes the limit. However, it can also be the external" | Ch.6 slide 0644, p.204 |
| Slew = constant slope, input pair fully switched, "one is on and the other is off" | slide 0639 | Ch.6 p.201-202 |
| Slew step needs Vov_eff = max(Vov, 2nkT/q) (E16) | weak→strong transition at VGS-VT = 2nkT/q ≈ 70-80 mV, length-independent; pair fully switched at √2(VGS-VT) | Ch.1 p.19; Ch.3 p.102-103 |

## 2. New findings mapped to our errors / weak areas
### F1. fcpm_90 slew anomaly (E14/E15/E16 outlier) -> E17
Sansen Ch.7 slide 0724 (p.222), folded cascode: "Normally, all currents in the input and cascode devices are the same ... This is not a
necessity but is certainly the best way to avoid all kinds of artifacts, such as asymmetrical swing, Slew-Rate, etc."
If the folding current source carries about the tail current (fcpm: I_fold 38.6-40.2 uA vs I_tail 39.2 uA, W6), one cascode branch is
driven toward zero current during slewing: the cascode turns off and the edges become asymmetric. Our ratio uses min of both edges, so the
weak edge decides; and the edge that is weak can change with the step size -> fits the non-monotonic 0.906 / 0.872 / 0.9145.
**Check (E17):** per edge, measured SR vs the limit of that edge (one edge is set by I_tail, the other by the folding current; which is which follows from
the fcpm structure, read by the script from the netlist), and the minimum cascode-branch current during slewing. Fix candidates: per-edge limit in topo.py for fco (script), not a new step.

### F2. CMRR numbers are systematic-only (all circuits) -> E18 (important: "filled-but-empty" area)
Sansen Ch.15 slides 1518-1527 (p.429-434): without mismatch only the systematic CMRR exists; the measured CMRR is the smaller of random and
systematic. Random CMRR and random offset are linked: CMRR × Vos ≈ V_E·L of the tail current source (≈ 10 V): 10 mV offset -> ~60 dB.
Consequences for tMAGE:
- Our CMRR values (86-143 dB) are systematic-only; this is why fcpml CMRR moves 128 -> 143 dB with 70 mV of vcm, and why a 1 dB criterion on
  CMRR is not physically meaningful. Reports must say "systematic CMRR (no mismatch)".
- A realistic CMRR needs mismatch: Monte Carlo (if SAED90 has mismatch models) or a Pelgrom estimate (needs A_VT) -> script, labelled.
- Systematic offset and systematic CMRR are linked too (slides 1522-1524): our Vos (0.01-0.12 mV) and CMRR can be cross-checked.
- Sansen's measurement method (slide 1526): apply a differential vos, find the common-mode input that restores the output -> independent CMRR method.
### F3. E10 amp_90 CMRR 55.7 dB (DA, frozen: analysis only)
Sansen slide 1518-1519: systematic CMRR ≈ g_m R_B / (ΔR_L/R_L)-type terms: low when the tail source output resistance R_B is low (short L, no
cascode) or the mirror has a ΔVDS asymmetry (slide 1523). Diagnosis without touching DA: tail device L and r_o, mirror VDS difference at vcm.

### F4. SR-GBW consistency check (new cross-check between AC and transient) -> E19
Sansen Ch.6 slide 0642 (p.203): SR/GBW is proportional to the input pair's VGS-VT: SR = 2π·GBW·(I_tail/g_m1) (strong inversion I_tail/g_m1 = Vov;
weak inversion it falls toward 2nkT/q, "a MOST in weak inversion" reduces SR for the same GBW).
-> Script check: predicted SR from measured UGF and g_m1 (op point) vs measured SR. Catches an error in either measurement, independently of
the textbook limit. Valid where UGF = g_m1/(2πCc) (tso) or g_m1/(2πC_L) (fco).

### F5. Textbook gain / GBW / PM predictions for tso/fco (pending task "textbook predictions") -> E20
Sansen Ch.6 (two-stage design plans, slides ~0610-0640) and Ch.7 slides 0725-0727 (p.222-224, folded cascode): GBW = g_m1/(2πCc) (tso),
g_m1/(2πC_L) (fco); folded cascode has a single non-dominant pole at the folding nodes, about f_T/3 of the cascode; tso non-dominant pole
g_m6/(2πC_L); PM from GBW/f_nd. All script-computed from the op point; used like the slew textbook check (range, not equality).

### F6. Offset is systematic-only (all circuits)
Sansen Ch.15 slides 1528-1529 (p.434-435): Miller OTA and folded-cascode offset expressions (ΔVDS of nodes 1-2, VT and K' mismatches).
Our Vos is the systematic part only -> report label, same as F2.

### F7. vcm choice (E11/E14) — NOT solved by Sansen
I found no rule for placing the input common mode inside the saturated range for best gain; Sansen treats the CM range as a limit, not an
optimum. E14 conclusion stands: no fixed script rule; candidate for LLM/voting (docs/51) or user input.

## 3. Proposed order (each: criterion first, measured outside the engine, user decides)
| # | Item | Type | Value |
|---|---|---|---|
| E17 | fcpm per-edge slew + cascode current | analysis -> topo.py limit fix (fco only) | closes the last slew outlier |
| E18 | CMRR/offset labelled systematic; Monte Carlo or Pelgrom random estimate; Sansen offset-return method as 2nd CMRR method | report + check | removes a physically meaningless 1 dB CMRR criterion |
| E19 | SR = 2π·GBW·I_tail/g_m1 cross-check | new validator (script) | independent check of two measurements |
| E20 | textbook GBW/PM/gain predictions tso/fco | textbook check (script) | the pending "textbook predictions" task |
| F3 | amp_90 CMRR diagnosis | analysis only (DA frozen) | explains E10 without touching DA |
