* 07_COMP DUT (FROZEN): textbook StrongARM latch comparator + NAND SR latch, SAED90 n12/p12, L=0.1u everywhere
* PINS  : inp inn clk outp outn vdd vss     (.subckt comp inp inn clk outp outn vdd vss [dwin=0])
* ROLES : inp/inn = differential inputs (NMOS pair gates); clk = clock (low = reset/precharge, high = evaluate);
*         outp/outn = SR-latch (held) outputs, outp=1 & outn=0 when v(inp) > v(inn) after the rising clk edge;
*         dp/dn (internal) = dynamic regeneration outputs (precharged to VDD when clk low); P/Q internal source nodes of cross pair
* BIAS  : none (no bias pins; input common mode is set by the testbench)
* SOURCE: textbook StrongARM (Razavi/Weste-Harris style). dwin = optional extra width [m] on input device mi2 (default 0;
*         only used by tb_comp_offset_cal to prove the offset bench detects a known mismatch)
.subckt comp inp inn clk outp outn vdd vss dwin=0
* clocked tail
mtail  tl  clk vss vss n12 w=2u   l=0.1u nf=1
* input pair  (inp -> drain P -> acts on dn/outn side)
mi1    pp  inp tl  vss n12 w=2u   l=0.1u nf=1
mi2    qq  inn tl  vss n12 w=2u+dwin l=0.1u nf=1
* NMOS cross-coupled pair
mn1    dn  dp  pp  vss n12 w=1u   l=0.1u nf=1
mn2    dp  dn  qq  vss n12 w=1u   l=0.1u nf=1
* PMOS cross-coupled pair
mp1    dn  dp  vdd vdd p12 w=2u   l=0.1u nf=1
mp2    dp  dn  vdd vdd p12 w=2u   l=0.1u nf=1
* four precharge PMOS (outputs dn/dp and internal pp/qq)
mpc1   dn  clk vdd vdd p12 w=0.5u l=0.1u nf=1
mpc2   dp  clk vdd vdd p12 w=0.5u l=0.1u nf=1
mpc3   pp  clk vdd vdd p12 w=0.5u l=0.1u nf=1
mpc4   qq  clk vdd vdd p12 w=0.5u l=0.1u nf=1
* NAND SR latch: set/reset inputs are the active-low dynamic nodes. dn low (inp>inn) -> outp=1
mnd1a  outp dn  s1  vss n12 w=0.5u l=0.1u nf=1
mnd1b  s1   outn vss vss n12 w=0.5u l=0.1u nf=1
mpd1a  outp dn  vdd vdd p12 w=1u   l=0.1u nf=1
mpd1b  outp outn vdd vdd p12 w=1u   l=0.1u nf=1
mnd2a  outn dp  s2  vss n12 w=0.5u l=0.1u nf=1
mnd2b  s2   outp vss vss n12 w=0.5u l=0.1u nf=1
mpd2a  outn dp  vdd vdd p12 w=1u   l=0.1u nf=1
mpd2b  outn outp vdd vdd p12 w=1u   l=0.1u nf=1
.ends comp
