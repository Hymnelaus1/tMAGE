"""Bilgi tabanı (RAG) ve script taslakları.

1) retrieve(): kitteki gerçek testbench'lerden ve .meas ifadelerinden, topoloji/analiz/metriğe göre en ilgili örnekleri seçer
   (anahtar sözcük + metaveri puanlaması; gömme modeli gerektirmez, Jetson'a ek yük bindirmez).
2) drafts(): standart testler için scriptin yazdığı taslak testbench ve .meas satırları. LLM bunları temel alıp düzeltir.
"""
import re
from pathlib import Path

KB = Path(__file__).resolve().parent.parent / "knowledge"
TOPO_BY_FILE = {"amp_llm.sp": "DA", "fcascode_llm.sp": "FCO", "tso2_llm.sp": "TSO", "bgr_llm.sp": "BGR", "bandgap_banba.sp": "BGR",
                "comparator.sp": "COMP", "cmos_osc.sp": "OSC", "lna.sp": "LNA"}
# Metrik adı -> kitte geçebilen ad(lar)
ALIAS = {"gain": ["gain", "gainvv"], "bw": ["bw", "bw_3db"], "bw_3db": ["bw", "bw_3db"], "gbw": ["bw"], "phase_margin": ["phase_margin"],
         "cmrr": ["cmrr", "gaincm"], "psrr": ["psrr", "gainpsrr"], "slewrate": ["slewrate", "tdlay2", "perc"], "zpower": ["zpower", "rpower"],
         "ppm": ["ppm"], "tot_noise": ["tot_noise", "noise"], "noise": ["noise", "tot_noise"], "tdlay": ["tdlay"], "offset": ["offset"],
         "s11": ["s11"], "s21": ["s21"], "s12": ["s12"], "nf": ["nf"], "phasenoise": ["phasenoise"]}

NOTE = ("These examples come from an older technology (130 nm, dual supply). Take the structure and the .meas syntax; change model names, "
        "supply values and node names to match this circuit's context.")


def _files():
    return sorted((KB / "examples").glob("*.sp")) if (KB / "examples").exists() else []


def _split(text):
    """Netlisti (devre dışı kalan testbench kısmı, .meas satırları) olarak ayırır."""
    tb, meas, in_sub = [], [], False
    for ln in text.splitlines():
        low = ln.strip().lower()
        if low.startswith(".subckt"):
            in_sub = True
            continue
        if in_sub:
            if low.startswith(".ends"):
                in_sub = False
            continue
        if low.startswith((".meas", ".measure")):
            meas.append(ln.strip())
        elif low and not low.startswith(("*", ".inc", ".include", ".option", ".end")):
            tb.append(ln.rstrip())
    return "\n".join(tb), meas


def _meas_name(stmt):
    m = re.match(r"\.meas(?:ure)?\s+(?:ac|tran|dc|noise)?\s*(\w+)", stmt, re.I)
    return m.group(1).lower() if m else ""


def retrieve(topology, metrics, k_tb=1, k_meas=2, max_tb_chars=1500):
    tb_ex, meas_ex = [], {}
    for f in _files():
        topo = TOPO_BY_FILE.get(f.name, "")
        tb, meas = _split(f.read_text(errors="replace"))
        if topo == topology and tb and len(tb_ex) < k_tb:
            tb_ex.append({"source": f.name, "topology": topo, "testbench": tb[:max_tb_chars]})
        for mt in metrics:
            names = ALIAS.get(mt.lower(), [mt.lower()])
            for st in meas:
                if _meas_name(st) in names:
                    lst = meas_ex.setdefault(mt, [])
                    if st not in lst and len(lst) < k_meas:
                        lst.append(st if topo == topology else st)
    return {"not": NOTE, "testbench_examples": tb_ex, "meas_examples": meas_ex}


# ---------- script taslakları (SAED90 tek besleme, doğrulanmış sözdizimi) ----------
def _role(roles, name):
    return next((p for p, r in roles.items() if r == name), None)


def _f(x, d):
    try:
        return float(x)
    except (TypeError, ValueError):
        return d


def draft_testbench(analysis_id, ctx, roles, params):
    c, t = ctx["circuit"], ctx["technology"]
    inp, inn, out = _role(roles, "input_pos"), _role(roles, "input_neg"), _role(roles, "output")
    vp, vn = _role(roles, "supply_pos"), _role(roles, "supply_neg")
    if not (inp and inn and out and vp and vn):
        return None
    vdd = _f(t.get("vdd"), 1.2)
    hint = c.get("supply_hint")  # devre içinde toprağa bağlı bias varsa simetrik besleme
    vhi, vlo, vmid = (hint["vpos"], hint["vneg"], hint["vcm"]) if hint else (vdd, 0.0, vdd / 2)
    nets = {p: p for p in c["ports"]}
    cl = params.get("cl", "0.5")
    vcm = vmid if hint else _f(params.get("vcm"), vdd / 2)
    sup = f"Vdd {vp} 0 {vhi:g}\nVss {vn} 0 {vlo:g}\n"
    fs, fe, pts = params.get("fstart", "1"), params.get("fstop", "1e9"), params.get("pts", "20")
    extra = ""
    if analysis_id == "ac_loop":
        body = sup + f"Vcm cm 0 {vmid:g}\nVin {inp} cm DC 0 AC 0.5\nVinn {inn} cm DC 0 AC -0.5\n"
        an = f".ac dec {pts} {fs} {fe}"
    elif analysis_id == "cmrr":
        body = sup + f"Vcm cm 0 {vmid:g}\nVin {inp} cm DC 0 AC 0.5\nVinn {inn} cm DC 0 AC 0.5\n"
        an = f".ac dec {pts} {fs} {fe}"
    elif analysis_id == "psrr":
        nets[inn] = out  # birim kazançlı tampon
        body = f"Vdd {vp} 0 {vhi:g} AC 1\nVss {vn} 0 {vlo:g}\nVin {inp} 0 DC {vmid:g}\n"
        an = f".ac dec {pts} {fs} {fe}"
    elif analysis_id == "power_area":
        body = sup + f"Vcm cm 0 {vmid:g}\nVin {inp} cm DC 0\nVinn {inn} cm DC 0\n"
        an = ".tran 10n 1u"
    elif analysis_id == "cl_gain":
        g = _f(params.get("gain_ideal"), 1.0)
        body = sup + f"Vin {inp} 0 DC {vcm} AC 1\n"
        if g <= 1.0001:
            nets[inn] = out
        else:  # eviren olmayan: Rf/Rg bölücüsü, kazanç = 1 + Rf/Rg
            nets[inn] = "fb"
            extra = f"Rf {out} fb {(g - 1) * 10}k\nRg fb 0 10k\n"
        an = f".ac dec {pts} {fs} {fe}"
    elif analysis_id == "offset":
        nets[inn] = out
        body = sup + f"Vin {inp} 0 DC {vcm}\n"
        an = f".dc Vin {vcm - 0.05:g} {vcm + 0.05:g} 0.05"
    elif analysis_id == "tran_slew":
        step, tstop = _f(params.get("step"), 0.2), _f(params.get("tstop"), 6)
        v0, v1 = vcm - step / 2, vcm + step / 2
        nets[inn] = out
        body = sup + f"Vin {inp} 0 PULSE({v0:g} {v1:g} 1u 1n 1n {tstop:g}u {2 * tstop:g}u)\n"
        an = f".tran 1n {tstop:g}u"
    elif analysis_id == "vos_temp":
        nets[inn] = out
        body = sup + f"Vin {inp} 0 DC {vcm}\n"
        an = f".dc temp {params.get('tmin', '-40')} {params.get('tmax', '125')} {params.get('tstep', '5')}"
    else:
        return None
    inst = "X0 " + " ".join(nets[p] for p in c["ports"]) + " " + c["subckt"]
    return f"{body}{extra}{inst}\nCl {out} 0 {cl}p\n{an}"


def draft_measures(analysis_id, out, params=None, vdd=1.2, inp="vinp", sym=False):
    params = params or {}
    v = f"par('db(v({out}))')"
    vcm = 0.0 if sym else _f(params.get("vcm"), vdd / 2)
    step, tstop = _f(params.get("step"), 0.2), _f(params.get("tstop"), 6)
    tol = _f(params.get("tol_pct"), 1) / 100.0
    v0 = vcm - step / 2
    g = _f(params.get("gain_ideal"), 1.0)
    import math
    ideal_db = 20 * math.log10(g) if g > 0 else 0.0
    tmin, tmax = _f(params.get("tmin"), -40), _f(params.get("tmax"), 125)
    return {"ac_loop": [("gain", f".meas ac gain find {v} at=1000"), ("bw", f".meas ac bw when {v}=0"),
                        ("phase_margin", f".meas ac phase_margin find par('180+vp({out})') at=bw")],
            "cmrr": [("gaincm", f".meas ac gaincm find {v} at=1000")],
            "psrr": [("gainpsrr", f".meas ac gainpsrr find {v} at=1000"), ("psrr", ".meas ac psrr param='-1*(gainpsrr)'")],
            "power_area": [("zpower", ".meas tran zpower avg power")],
            "cl_gain": [("cl_gain", f".meas ac cl_gain find {v} at=1000"),
                        ("cl_gain_err", f".meas ac cl_gain_err param='abs(cl_gain-({ideal_db:.4f}))'"),
                        ("cl_bw", f".meas ac cl_bw when {v}='cl_gain-3'")],
            "offset": [("vos", f".meas dc vos find par('v({out})-v({inp})') at={vcm:g}")],
            "tran_slew": [("vfin", f".meas tran vfin find v({out}) at={tstop:g}u"),
                          ("t20", f".meas tran t20 when v({out})={v0 + 0.2 * step:g} rise=1"),
                          ("t80", f".meas tran t80 when v({out})={v0 + 0.8 * step:g} rise=1"),
                          ("slewrate", f".meas tran slewrate param='{0.6 * step:g}/(t80-t20)'"),
                          ("tsettle_abs", f".meas tran tsettle_abs when v({out})='vfin-{tol * step:g}' rise=last"),
                          ("tsettle", ".meas tran tsettle param='tsettle_abs-1u'")],
            "vos_temp": [("vos_max", f".meas dc vos_max max par('v({out})-v({inp})')"),
                         ("vos_min", f".meas dc vos_min min par('v({out})-v({inp})')"),
                         ("vos_drift", f".meas dc vos_drift param='(vos_max-vos_min)/({tmax:g}-({tmin:g}))*1e6'")]}.get(analysis_id)


# ---------- card-based drafts (golden circuits): generated from the circuit card values ----------
def _by_role(card):
    out = {}
    for pin, role in card["roles"].items():
        out.setdefault(role, pin)
    return out


def _key_freq(card, metric, default):
    """Evaluation frequency encoded in the card's golden key (cmrr_10hz_db -> 10, cmrr_1k_db -> 1e3)."""
    key = str((card.get("metrics", {}).get(metric) or {}).get("key", ""))
    m = re.search(r"_(\d+(?:\.\d+)?)(khz|mhz|hz|k|meg)?_db", key)
    if not m:
        return default
    mul = {"khz": 1e3, "k": 1e3, "mhz": 1e6, "meg": 1e6}.get(m.group(2) or "hz", 1.0)
    return float(m.group(1)) * mul


def _fmt(x):
    return f"{x:g}"


class _Deck:
    def __init__(self, card):
        self.card = card
        self.pins = card["pins"]
        self.r = _by_role(card)
        self.b = card["bias"]
        self.vdd = _f(self.b.get("vdd"), 1.2)
        self.vcm = _f(self.b.get("vcm"), self.vdd / 2)
        self.cl = _f(self.b.get("cl"), 1e-12)
        self.lines = []
        self.gnd = bool(card.get("vss_ground"))   # M-13: negative supply is node 0, no vss source
        self.vss = "0" if self.gnd else self.r.get("supply_neg", "vss")
        self.vbias_done = False

    def add(self, *ls):
        self.lines.extend(ls)

    def rails(self, vdd_node=None):
        """Main supply sources (and the shared voltage bias, once)."""
        self.add(f"Vdd {self.r['supply_pos']} 0 {_fmt(self.vdd)}")
        if not self.gnd:
            self.add(f"Vss {self.vss} 0 {_fmt(_f(self.b.get('vss'), 0.0))}")
        if "bias_voltage" in self.r:
            pin = self.r["bias_voltage"]
            self.add(f"V{pin} {pin} 0 {_fmt(_f(self.b.get('vbias'), 0.5))}")

    def dut(self, name, sfx, vdd, inp, inn, out):
        """DUT instance with exact card pin order; a bias current source per copy for current-biased circuits."""
        nodes = {}
        for pin, role in self.card["roles"].items():
            if role == "supply_pos":
                nodes[pin] = vdd
            elif role == "supply_neg":
                nodes[pin] = self.vss
            elif role == "input_pos":
                nodes[pin] = inp
            elif role == "input_neg":
                nodes[pin] = inn
            elif role == "output":
                nodes[pin] = out
            elif role == "bias_current":
                nodes[pin] = pin + sfx
                self.add(f"Ib{sfx} {pin}{sfx} {self.vss} dc {_fmt(_f(self.b.get('ibias'), 20e-6))}")
            else:
                nodes[pin] = pin
        self.add(f"{name} " + " ".join(nodes[p] for p in self.pins) + f" {self.card['subckt']}", f"Cl{sfx} {out} 0 {_fmt(self.cl)}")

    def text(self):
        return "\n".join(self.lines)


def _servo(d, sfx, inn, ac_node=None):
    """DC servo: huge L from output to the inverting input, huge C from there to AC ground (or to an AC source)."""
    out = "vout" + sfx
    d.add(f"Lfb{sfx} {out} {inn} 1g", f"Cfb{sfx} {inn} {ac_node or '0'} 1g")


def _slew_levels(card):
    lo_i, hi_i = card["icmr"]
    lo = lo_i + 0.05
    return lo, lo + 0.7 * (hi_i - lo_i)


def card_draft(aid, card, params=None):
    """Returns (testbench text, [(meas name, statement)]) for one analysis, built from the circuit card; None if unsupported."""
    params = params or {}
    d = _Deck(card)
    r = d.r
    if not all(k in r for k in ("input_pos", "input_neg", "output", "supply_pos")):
        return None
    ip, im, op_, vp = r["input_pos"], r["input_neg"], r["output"], r["supply_pos"]
    dasty = "bias_voltage" in r or bool(card.get("tail_mirror_ua"))  # DA uses balanced open-loop drive
    vcm = d.vcm
    fs, fe, pts = params.get("fstart", "1"), params.get("fstop", "1e10"), params.get("pts", "20")
    ac = f".ac dec {pts} {fs} {fe}"
    if aid == "ac_loop":
        d.rails()
        if dasty:
            d.add(f"Vcm cm 0 {_fmt(vcm)}", f"Vinp {ip} cm dc 0 ac 0.5", f"Vinn {im} cm dc 0 ac -0.5")
            d.dut("X0", "", vp, ip, im, op_)
        else:
            d.add(f"Vin {ip} 0 dc {_fmt(vcm)} ac 1")
            d.dut("X0", "", vp, ip, im, op_)
            d.add(f"Lfb {op_} {im} 1g", f"Cfb {im} 0 1g")
        d.add(".option unwrap", ".op", ac)   # R74: continuous phase (HSPICE .OPTION UNWRAP), so 180 + phase is negative past -180 deg
        v = f"vdb({op_})"
        ms = [("gain", f".meas ac gain find {v} at=10"), ("bw", f".meas ac bw when {v}='gain-3.0103' fall=1"),
              ("ugf", f".meas ac ugf when {v}=0 fall=1"), ("ph_ugf", f".meas ac ph_ugf find vp({op_}) when {v}=0 fall=1"),
              ("phase_margin", ".meas ac phase_margin param='180+ph_ugf'")]
        return d.text(), ms
    if aid in ("cmrr", "psrr"):
        f = _key_freq(card, aid, 10.0)
        d.rails()
        if aid == "cmrr":
            # copy d: differential drive (Ad); copy c: common-mode drive (Acm); same 1 V amplitude
            if dasty:
                d.add(f"Vcmd cmd 0 {_fmt(vcm)}", f"Vinpd vinpd cmd dc 0 ac 0.5", f"Vinnd vinnd cmd dc 0 ac -0.5")
                d.dut("Xd", "d", vp, "vinpd", "vinnd", "vod")
                d.add(f"Vcmc cmc 0 dc {_fmt(vcm)} ac 1", "Vinpc vinpc cmc dc 0", "Vinnc vinnc cmc dc 0")
                d.dut("Xc", "c", vp, "vinpc", "vinnc", "voc")
            else:
                d.add(f"Vind vipd 0 dc {_fmt(vcm)} ac 1")
                d.dut("Xd", "d", vp, "vipd", "vnd", "vod")
                d.add("Lfbd vod vnd 1g", "Cfbd vnd 0 1g")
                d.add(f"Vinc vipc 0 dc {_fmt(vcm)} ac 1")
                d.dut("Xc", "c", vp, "vipc", "vnc", "voc")
                d.add("Lfbc voc vnc 1g", "Cfbc vnc vacc 1g", "Vacc vacc 0 0 ac 1")
            a2 = "voc"
            ms = [("ad_db", f".meas ac ad_db find vdb(vod) at={_fmt(f)}"), ("acm_db", f".meas ac acm_db find vdb({a2}) at={_fmt(f)}"),
                  ("cmrr", ".meas ac cmrr param='ad_db-acm_db'")]
        else:
            d.add(f"Vddp vddp 0 dc {_fmt(d.vdd)} ac 1")   # copy p: AC ripple on its own positive rail
            if dasty:
                d.add(f"Vcmd cmd 0 {_fmt(vcm)}", "Vinpd vinpd cmd dc 0 ac 0.5", "Vinnd vinnd cmd dc 0 ac -0.5")
                d.dut("Xd", "d", vp, "vinpd", "vinnd", "vod")
                d.add(f"Vcmp cmp 0 {_fmt(vcm)}", "Vinpp vinpp cmp dc 0", "Vinnp vinnp cmp dc 0")
                d.dut("Xp", "p", "vddp", "vinpp", "vinnp", "vop")
            else:
                d.add(f"Vind vipd 0 dc {_fmt(vcm)} ac 1")
                d.dut("Xd", "d", vp, "vipd", "vnd", "vod")
                d.add("Lfbd vod vnd 1g", "Cfbd vnd 0 1g")
                d.add(f"Vinp vipp 0 dc {_fmt(vcm)}")
                d.dut("Xp", "p", "vddp", "vipp", "vnp", "vop")
                d.add("Lfbp vop vnp 1g", "Cfbp vnp 0 1g")
            ms = [("ad_db", f".meas ac ad_db find vdb(vod) at={_fmt(f)}"), ("aps_db", f".meas ac aps_db find vdb(vop) at={_fmt(f)}"),
                  ("psrr", ".meas ac psrr param='ad_db-aps_db'")]
        d.add(".op", ".ac dec 20 1 1g")
        return d.text(), ms
    if aid in ("tran_slew", "offset", "power_area"):
        d.rails()
        if aid == "tran_slew":
            pulse = card.get("slew_pulse")
            if not pulse:
                lo, hi = _slew_levels(card)
                pulse = f"{_fmt(lo)} {_fmt(hi)} 20n 1n 1n 150n 400n"
            d.add(f"Vin vin 0 pulse({pulse})")
            d.dut("X0", "", vp, "vin", op_, op_)
            d.add("Cder vout dsn 1f", "Vder dsn 0 0", ".op", ".tran 5p 350n" if card.get("slew_pulse") else ".tran 20p 350n")
            return d.text(), [("slewrate", ".meas tran slewrate max par('i(vder)/1e-15') from=20n to=100n")]
        d.add(f"Vin vin 0 {_fmt(vcm)}")
        d.dut("X0", "", vp, "vin", op_, op_)
        if aid == "offset":
            d.add(".op", f".dc Vin {_fmt(vcm - 0.05)} {_fmt(vcm + 0.05)} 0.05")
            return d.text(), [("vos", f".meas dc vos find par('v({op_})-v(vin)') at={_fmt(vcm)}")]
        d.add(".op", f".dc Vin {_fmt(vcm)} {_fmt(vcm)} 0.1")
        return d.text(), [("power", f".meas dc power find par('-i(vdd)*{_fmt(d.vdd - (0.0 if d.gnd else _f(d.b.get('vss'), 0.0)))}') at={_fmt(vcm)}")]
    return None


def drafts(ctx, spec, scenario):
    """Senaryodaki her test için taslak testbench + taslak .meas."""
    card = (ctx.get("circuit") or {}).get("card")
    if card:
        an = {a["id"]: a for a in ctx.get("analyses", [])}
        tbs, ms = [], []
        for t in (scenario or {}).get("tests", []):
            res = card_draft(t.get("analysis_id"), card, (an.get(t.get("analysis_id")) or {}).get("params", {}))
            if res:
                tbs.append({"test_id": t.get("id"), "file": f"{t.get('id')}.sp", "netlist_text": res[0]})
                ms += [{"test_id": t.get("id"), "name": n, "statement": st} for n, st in res[1]]
        return {"draft_testbenches": tbs, "draft_measurements": ms}
    roles = (spec or {}).get("port_roles", {})
    an = {a["id"]: a for a in ctx.get("analyses", [])}
    out_p = _role(roles, "output") or "vout"
    tbs, ms = [], []
    for t in (scenario or {}).get("tests", []):
        aid = t.get("analysis_id")
        text = draft_testbench(aid, ctx, roles, (an.get(aid) or {}).get("params", {}))
        if text:
            tbs.append({"test_id": t.get("id"), "file": f"{t.get('id')}.sp", "netlist_text": text})
        inp_p = _role(roles, "input_pos") or "vinp"
        for name, st in draft_measures(aid, out_p, (an.get(aid) or {}).get("params", {}), _f(ctx["technology"].get("vdd"), 1.2), inp_p, bool(ctx["circuit"].get("supply_hint"))) or []:
            ms.append({"test_id": t.get("id"), "name": name, "statement": st})
    return {"draft_testbenches": tbs, "draft_measurements": ms}
