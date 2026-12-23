"""Test conditions from a document (README, paper excerpt, datasheet text).

Flow (user rule: the script computes every number, the LLM only points at text):
  1. script   clean the text, split it into chunks, keep the chunks that carry units / keywords (prefilter)
  2. LLM      (optional) answers JSON {field: {"value", "unit", "quote"}}; quote = exact text span or null; no conversion, no math
  3. script   checks every answer: the quote must occur verbatim (whitespace-normalised) in the document; value and unit are parsed
              FROM THE QUOTE by this module and converted here; plausibility ranges (labelled "deneysel"); conflicts are listed, never resolved
  4. output   {"conditions": [...], "conflicts": [...], "rejected": [...], "reference": [...]}; nothing overrides a job until the user
              confirmed (apply_confirmed). Without an LLM the regex path runs alone (provenance "script_regex").

Mapping onto the existing card fields (no parallel structure; see CARD_TARGET):
  vdd -> context.technology.vdd, corner -> context.technology.corners[0], cl -> analyses[].params.cl (pF),
  ibias -> analyses[].params.ibias (uA) or pin_map.bias.ibias_ua, vcm -> pin_map.vcm_v, temperature -> generate_card(temp=) (degC),
  vss -> technology vss (record), rl -> no card field today (reported only).
Standard library only."""
import html
import json
import math
import re

FIELDS = ("vdd", "vss", "cl", "ibias", "temperature", "corner", "vcm", "rl")
METRICS = ("gain", "ugf", "pm", "sr", "power", "cmrr", "psrr", "offset")
DIM = dict(vdd="V", vss="V", cl="F", ibias="A", temperature="C", corner="corner", vcm="V", rl="ohm",
           gain="dB", ugf="Hz", pm="deg", sr="V/s", power="W", cmrr="dB", psrr="dB", offset="V")
SI_UNIT = {"V": "V", "F": "F", "A": "A", "C": "degC", "corner": "", "ohm": "ohm", "dB": "dB", "Hz": "Hz", "deg": "deg", "V/s": "V/s", "W": "W"}
CARD_TARGET = dict(vdd="context.technology.vdd [V]", vss="technology record vss [V] (reported)", cl="analyses[].params.cl [pF]",
                   ibias="analyses[].params.ibias [uA] / pin_map.bias.ibias_ua [uA]", temperature="generate_card(temp=) [degC]",
                   corner="context.technology.corners[0]", vcm="pin_map.vcm_v [V]", rl="(no card field yet; reported only)")

# Plausibility ranges, all "deneysel": lo, hi in SI units. Temperature -55..150 C: method Weste & Harris, CMOS VLSI Design 4e Sec. 7.2.2 Table 7.1 p.243 (military -55..125 C); upper 150 C: AEC-Q100 Grade 0 ambient -40..+150 C.
RANGE_LABEL = "deneysel"
RANGES = dict(cl=(1e-15, 1e-9), ibias=(1e-9, 1e-2), temperature=(-55.0, 150.0), rl=(10.0, 1e10), vss=(-6.0, 1.0),
              gain=(-20.0, 200.0), ugf=(1.0, 1e11), pm=(-180.0, 360.0), sr=(1e2, 1e12), power=(1e-9, 10.0), cmrr=(-200.0, 200.0),
              psrr=(-200.0, 200.0), offset=(-1.0, 1.0))
VDD_FACTOR = (0.5, 3.0)       # deneysel: vdd within [0.5, 3.0] x the PDK nominal supply in config/tech (a record has only the nominal vdd)
VDD_NO_TECH = (0.3, 6.0)      # deneysel: when no technology is given
CORNERS = {"typical": "TT", "typ": "TT", "tt": "TT", "slow": "SS", "ss": "SS", "fast": "FF", "ff": "FF", "fs": "FS", "sf": "SF"}

CHUNK_CHARS = 1400            # deneysel: chunk size
BATCH_CHARS = 6000            # deneysel: text per LLM call (num_ctx 8192)


# ---------------------------------------------------------------- text cleaning, chunks, prefilter
def clean_text(text):
    """HTML entities/tags to text, unify micro / minus / ohm signs, drop zero-width characters. Applied to the doc the LLM sees."""
    t = text.replace("\r", "")
    t = re.sub(r"(?i)<br\s*/?>|</t[dh]>|</tr>|</p>", " ", t)
    t = re.sub(r"<[^>\n]{1,200}>", " ", t)
    t = html.unescape(t)
    for a, b in (("μ", "µ"), ("Ω", "Ω"), ("−", "-"), (" ", " "), ("​", ""), (" ", " "), (" ", " "), ("℃", "°C")):
        t = t.replace(a, b)
    return t


def norm_ws(s):
    return re.sub(r"\s+", " ", s or "").strip()


_KEY = re.compile(r"(?i)\b(vdd|vss|supply|bias|ibias|load|vcm|common[- ]mode|temp|corner|gain|bandwidth|gbw|ugf|unity|phase margin|slew|cmrr|psrr|offset|power|dissipation)\b")
_UNITS = re.compile(r"\d\s*(?:[mµunpfkM]|meg)?(?:V|A|F|Hz|W|Ω|[oO]hm)(?![A-Za-z])|\d\s*(?:°\s?C|℃|deg|dB|C\b)|\b(?:typical|tt|ss|ff|fs|sf)\b\s*(?:corner|/)|\b\d[\d.]*[pnuµkM]\b")


def chunks(text, size=CHUNK_CHARS):
    """Split on blank lines / headings, then pack lines into chunks of about `size` characters (a table or key-value list stays together)."""
    out, cur = [], ""
    for para in re.split(r"\n\s*\n", text):
        para = para.strip("\n")
        if not para.strip():
            continue
        while len(para) > size * 2:
            cut = para.rfind("\n", 0, size * 2)
            cut = cut if cut > 0 else size * 2
            out.append(para[:cut]); para = para[cut:].lstrip("\n")
        if cur and len(cur) + len(para) > size:
            out.append(cur); cur = ""
        cur = (cur + "\n\n" + para) if cur else para
    if cur:
        out.append(cur)
    return out


def prefilter(text):
    """Chunks that contain a unit with a number, a corner name or a condition keyword. Returns [(index, chunk)]."""
    return [(i, c) for i, c in enumerate(chunks(text)) if _UNITS.search(c) or (_KEY.search(c) and re.search(r"\d", c))]


# ---------------------------------------------------------------- unit parser (the script's own)
_NUM = r"(?:(?<![\w.)\]])[-+])?(?<![\w.])\d+(?:\.\d+)?(?:[eE][-+]?\d+)?"


def _alts(pairs):
    return "|".join(re.escape(u) for u, _ in sorted(pairs, key=lambda p: -len(p[0])))


def _pref(prefixes, bodies):
    return [(p + b, f) for p, f in prefixes for b in bodies]


_SI_V = [("k", 1e3), ("", 1.0), ("m", 1e-3), ("µ", 1e-6), ("u", 1e-6), ("n", 1e-9), ("p", 1e-12), ("f", 1e-15)]
UNIT_TABLE = {
    "V": _pref([p for p in _SI_V if p[0] in ("k", "", "m", "µ", "u", "n")], ["V"]),
    "F": _pref([p for p in _SI_V if p[0] in ("", "m", "µ", "u", "n", "p", "f")], ["F"]),
    "A": _pref([p for p in _SI_V if p[0] in ("", "m", "µ", "u", "n", "p")], ["A"]),
    "W": _pref([p for p in _SI_V if p[0] in ("", "m", "µ", "u", "n", "p")], ["W"]),
    "ohm": _pref([("G", 1e9), ("M", 1e6), ("meg", 1e6), ("Meg", 1e6), ("k", 1e3), ("K", 1e3), ("", 1.0), ("m", 1e-3)], ["Ω", "ohm", "ohms", "Ohm", "Ohms"]),
    "Hz": _pref([("G", 1e9), ("M", 1e6), ("meg", 1e6), ("k", 1e3), ("", 1.0)], ["Hz"]),
    "dB": [("dB", 1.0)],
    "deg": [("°", 1.0), ("degrees", 1.0), ("degree", 1.0), ("deg", 1.0)],
    "C": [("°C", 1.0), ("° C", 1.0), ("° C", 1.0), ("degC", 1.0), ("deg C", 1.0), ("degrees C", 1.0), ("C", 1.0)],
    "V/s": [("V/µs", 1e6), ("V/us", 1e6), ("V/ns", 1e9), ("V/ms", 1e3), ("V/sec", 1.0), ("V/s", 1.0)],
}
_UNIT_RX = {}
for _d, _t in UNIT_TABLE.items():
    _tail = {"C": r"(?![A-Za-z0-9])", "deg": r"(?![A-Za-z0-9]|\s?C\b)"}.get(_d, r"(?![A-Za-zµΩ0-9/])")
    _UNIT_RX[_d] = re.compile("(?P<num>" + _NUM + r")\s*(?P<unit>" + _alts(_t) + ")" + _tail)
_RATIO = re.compile("(?P<num>" + _NUM + r")\s*(?P<unit>V/V)(?![A-Za-z0-9/])")
_BARE = {"F": (re.compile("(?P<num>" + _NUM + r")(?P<unit>[pnuµf])(?![A-Za-z0-9])"), dict(p=1e-12, n=1e-9, u=1e-6, **{"µ": 1e-6}, f=1e-15)),
         "A": (re.compile("(?P<num>" + _NUM + r")(?P<unit>[nuµm])(?![A-Za-z0-9])"), dict(n=1e-9, u=1e-6, m=1e-3, **{"µ": 1e-6})),
         "ohm": (re.compile("(?P<num>" + _NUM + r")(?P<unit>k|K|M|meg|Meg)(?![A-Za-z0-9])"), dict(k=1e3, K=1e3, M=1e6, meg=1e6, Meg=1e6))}
_KV_KEYS = r"Typical|Typ|Nominal|Default|Value"


def _factor(dim, unit):
    for u, f in UNIT_TABLE[dim]:
        if u == unit:
            return f
    return None


def candidates(quote, dim):
    """All quantities of dimension `dim` found in `quote`: [{"num": text, "unit": text, "si": value, "form": ...}]. Pure script parsing."""
    q = norm_ws(quote)
    out = []
    if dim in _UNIT_RX:
        for m in _UNIT_RX[dim].finditer(q):
            out.append(dict(num=m.group("num"), unit=m.group("unit"), si=float(m.group("num")) * _factor(dim, m.group("unit")), form="unit"))
    if dim == "dB":                                         # V/V is converted to dB by the script
        for m in _RATIO.finditer(q):
            x = float(m.group("num"))
            if x > 0:
                out.append(dict(num=m.group("num"), unit="V/V", si=20 * math.log10(x), form="ratio"))
    if not out:                                             # key-value layout: "Unit: pF Typical: 50"
        mu = re.search(r"Unit:\s*(\S+)", q)
        mv = re.search(r"(?:" + _KV_KEYS + r"):\s*(" + _NUM + r")(?![\w.])", q)
        if mu and mv and dim in _UNIT_RX:
            f = _factor(dim, mu.group(1).replace("Ω", "Ω"))
            if f is not None:
                out.append(dict(num=mv.group(1), unit=mu.group(1), si=float(mv.group(1)) * f, form="kv"))
    if not out and dim in _BARE:                            # bare SI suffix with the dimension implied by the field: 50p, 4.25u, 5k
        rx, tab = _BARE[dim]
        for m in rx.finditer(q):
            out.append(dict(num=m.group("num"), unit=m.group("unit"), si=float(m.group("num")) * tab[m.group("unit")], form="bare"))
    return out


def to_si(value, unit, dim):
    """Script conversion of the LLM's (value, unit) pair, to compare it with the quote. None when the unit is not of this dimension."""
    try:
        float(str(value).replace(",", "."))
    except ValueError:
        return None
    c = candidates("%s %s" % (str(value).replace(",", "."), unit or ""), dim)
    return c[0]["si"] if len(c) == 1 and (unit or "").strip() else None


def corner_of(quote):
    words = set(CORNERS[w.lower()] for w in re.findall(r"(?i)\b(typical|typ|tt|ss|ff|fs|sf|slow|fast)\b", quote))
    return words.pop() if len(words) == 1 else None


# ---------------------------------------------------------------- plausibility
def vdd_range(tech):
    nom = (tech or {}).get("vdd")
    return (VDD_FACTOR[0] * nom, VDD_FACTOR[1] * nom) if nom else VDD_NO_TECH


def in_range(field, si, tech=None):
    """(ok, text). Ranges are labelled deneysel."""
    if field in ("vdd", "vcm"):
        lo, hi = vdd_range(tech)
        if field == "vcm":
            lo = -hi
    else:
        lo, hi = RANGES[field]
    if lo <= si <= hi:
        return True, ""
    return False, "%g %s outside the plausible range %g..%g (%s)" % (si, SI_UNIT.get(DIM[field], ""), lo, hi, RANGE_LABEL + (", PDK nominal vdd %g V" % tech["vdd"] if field == "vdd" and tech and tech.get("vdd") else ""))


# ---------------------------------------------------------------- checking one LLM answer
class Reject(Exception):
    pass


def check_item(name, item, doc_norm, tech=None):
    """Returns an accepted record or raises Reject(reason). Value and unit come from the quote (script parser); the LLM's pair is only compared."""
    if not isinstance(item, dict):
        raise Reject("answer is not an object {value, unit, quote}")
    quote = item.get("quote")
    if not isinstance(quote, str) or not quote.strip():
        raise Reject("no quote: a value without the exact text span is not accepted")
    qn = norm_ws(clean_text(quote))
    if qn not in doc_norm:
        raise Reject("the quote does not occur verbatim in the document (whitespace-normalised)")
    dim = DIM[name]
    if dim == "corner":
        c = corner_of(qn)
        if c is None:
            raise Reject("no single corner name (typical/tt/ss/ff/fs/sf/slow/fast) in the quote")
        llm = CORNERS.get(str(item.get("value", "")).strip().lower())
        if llm and llm != c:
            raise Reject("the value '%s' differs from the corner in the quote ('%s')" % (item.get("value"), c))
        if tech and tech.get("lib_lines") and not any(k.upper() == c for k in tech["lib_lines"]):
            raise Reject("corner %s has no library line in technology %s" % (c, tech.get("id")))
        return dict(value=c, si=None, unit="", quote=qn)
    cands = candidates(qn, dim)
    if not cands:
        raise Reject("no number with a %s unit in the quote (unit missing or of another dimension)" % dim)
    if len(set(round(c["si"], 15) for c in cands)) > 1:
        raise Reject("the quote holds several %s values (%s); quote only the one that applies" % (dim, ", ".join(c["num"] + " " + c["unit"] for c in cands)))
    c = cands[0]
    try:
        float(str(item.get("value")).replace(",", "."))
    except ValueError:
        if item.get("value") is not None:
            raise Reject("the value '%s' is not a plain number (write the number as in the quote, without signs like >= or ~)" % item.get("value"))
    claimed = to_si(item.get("value"), item.get("unit"), dim)
    if claimed is None:
        if item.get("value") is not None and item.get("unit") not in (None, ""):
            raise Reject("unit mismatch: '%s' is not a %s unit" % (item.get("unit"), dim))
    elif abs(claimed - c["si"]) > 1e-6 * max(abs(c["si"]), 1e-30):
        try:
            same_number = abs(float(str(item.get("value")).replace(",", ".")) - float(c["num"])) < 1e-12
        except ValueError:
            same_number = False
        raise Reject(("unit mismatch: the LLM wrote %s %s, the quote says %s %s" if same_number else
                      "value mismatch: the LLM wrote %s %s, the quote says %s %s") % (item.get("value"), item.get("unit"), c["num"], c["unit"]))
    return dict(value=c["si"], si=c["si"], unit=SI_UNIT[dim], quote=qn, parsed="%s %s" % (c["num"], c["unit"]))


def _plaus(name, rec, tech):
    if name in METRICS or rec["si"] is None:
        if name in METRICS:
            lo, hi = RANGES[name]
            if not lo <= rec["si"] <= hi:
                raise Reject("%g outside the plausible range %g..%g (%s)" % (rec["si"], lo, hi, RANGE_LABEL))
        return
    ok, why = in_range(name, rec["si"], tech)
    if not ok:
        raise Reject(why)


# ---------------------------------------------------------------- regex path
def _q(dim):
    return "(?:" + _UNIT_RX[dim].pattern + ")"


_LAB = dict(
    vdd=r"\b(?:V_?DD|AVDD|VDDA|supply(?:\s+voltage)?|supplied\s+(?:with|by))\b", vss=r"\b(?:V_?SS|AVSS)\b",
    cl=r"\b(?:C_?L(?:oad)?|load\s+capacitance|capacitive\s+load)\b", ibias=r"\b(?:I_?bias|I_?B|IB|bias\s+current)\b",
    temperature=r"\b(?:temp(?:erature)?|T_?A)\b", vcm=r"\b(?:V_?CM|common[- ]mode(?:\s+(?:input\s+)?voltage)?)\b",
    rl=r"\b(?:R_?L(?:oad)?|load\s+resistance)\b",
    gain=r"(?:\b(?:DC|open[- ]loop|differential|voltage)\s+gain|\bgain\b|\bAv0?\b)", ugf=r"\b(?:GBW|UGF|GB|gain[- ]bandwidth(?:\s+product)?|unity[- ]gain\s+(?:frequency|bandwidth))\b",
    pm=r"\b(?:phase\s+margin|PM)\b", sr=r"\b(?:slew[- ]rate|SR)\b", power=r"\b(?:power(?:\s+(?:dissipation|consumption))?|P_?diss)\b",
    cmrr=r"\bCMRR\b", psrr=r"\bPSRR\b", offset=r"\b(?:(?:input\s+)?offset(?:\s+voltage)?|V_?os)\b")
_AFTER = dict(vdd=r"(?:\s*V)?\s*(?:supply|VDD)\b", cl=r"\s*(?:load|CL)\b", rl=r"\s*(?:load|RL)\b")   # "3.3 V supply", "5 pF load"
_GAP = r"[^\d\n]{0,30}?"
_DIM_OF = dict(DIM)
# a "20 dB" style unit can follow the label directly; allow an optional "(unit)" label gap such as "Gain (dB), typical | 78.6" only for tables: not supported (conservative)


def _scan(field, text):
    dim = DIM[field]
    hits = []
    if field in _LAB and dim in _UNIT_RX:
        for m in re.finditer(_LAB[field] + _GAP + _q(dim), text, flags=re.I):
            hits.append(m.group(0))
    if field in _AFTER:
        for m in re.finditer(_q(dim) + _AFTER[field], text):
            hits.append(m.group(0))
    if field == "temperature":
        for m in re.finditer(r"(?<![\w.])-?\d+(?:\.\d+)?\s*(?:°\s?C|degC)(?![A-Za-z0-9])", text):
            hits.append(m.group(0))
    if field == "corner":
        for m in re.finditer(r"(?i)\b(?:corner|process)\b[^.\n]{0,25}?\b(?:typical|tt|ss|ff|fs|sf|slow|fast)\b|\b(?:typical|tt|ss|ff|fs|sf)\s+corner\b", text):
            hits.append(m.group(0))
    return hits


def kv_blocks(text):
    """Key-value lists ('- name' followed by '+ Key: value' lines, CACE docs): [(name, {key: value}, raw)]."""
    out = []
    for m in re.finditer(r"(?m)^\s*-\s+(\S+)\s*\n((?:\s*\+\s*[^\n]+\n?)+)", text):
        kv = dict((k.strip().lower(), v.strip()) for k, v in re.findall(r"\+\s*([^:\n]+):\s*([^\n]*)", m.group(2)))
        out.append((m.group(1), kv, m.group(0)))
    return out


_KVNAME = dict(vdd=r"^(?:v?vdd|avdd)$", vss=r"^(?:v?vss|avss)$", cl=r"^(?:cl|cload|cout|c_l)$", rl=r"^(?:rl|rload|rout)$", ibias=r"^(?:ib|ibias|i_bias)$",
               vcm=r"^v?cm$", temperature=r"^temp(?:erature)?$", corner=r"^corner(?:_mos)?$")


def regex_extract(docs, tech=None):
    """Regex path. A field is filled only when the prefilter found exactly one distinct value over all documents (otherwise the field stays empty)."""
    found = {}   # field -> list of (doc, quote, rec)
    for dname, raw in docs.items():
        text = clean_text(raw)
        dn = norm_ws(text)
        pre = "\n\n".join(c for _, c in prefilter(text))
        for f in FIELDS + METRICS:
            for q in _scan(f, pre):
                try:
                    rec = check_item(f, dict(quote=q, value=None, unit=None), dn, tech)
                    _plaus(f, rec, tech)
                except Reject:
                    continue
                found.setdefault(f, []).append((dname, rec["quote"], rec))
        for name, kv, rawblk in kv_blocks(pre):
            for f, rx in _KVNAME.items():
                if re.match(rx, name, re.I) and "typical" in kv:
                    q = norm_ws("+ Unit: %s + Typical: %s" % (kv["unit"], kv["typical"])) if kv.get("unit") else norm_ws("+ Typical: %s" % kv["typical"])
                    if q not in dn:
                        q = norm_ws(rawblk)
                    try:
                        rec = check_item(f, dict(quote=q, value=None, unit=None), dn, tech) if f != "corner" else \
                            dict(value=CORNERS.get(kv["typical"].lower(), ""), si=None, unit="", quote=q)
                        if f == "corner" and not rec["value"]:
                            continue
                        _plaus(f, rec, tech)
                    except Reject:
                        continue
                    found.setdefault(f, []).append((dname, rec["quote"], rec))
    return found


# ---------------------------------------------------------------- LLM part
SYSTEM = ("You extract the test conditions of an analog circuit from a text. Reply with one JSON object only. "
          "For every field give {\"value\": number or word as written, \"unit\": unit as written, \"quote\": the exact text span copied "
          "from the text, character for character} or null when the text does not state it. If the text states several different values "
          "for one field, give a list of such objects. Do NOT convert units and do NOT calculate: copy the number and unit as written. "
          "A quote holds ONE value of the field. Never invent a value.")
SCHEMA_TEXT = ("Fields: vdd (supply voltage), vss (negative supply), cl (load capacitance), ibias (bias current; add \"pin\": pin name when "
               "the text names it), temperature (degrees C), corner (process corner word: typical/tt/ss/ff/fs/sf/slow/fast), vcm (input "
               "common-mode voltage), rl (load resistance). Also \"metrics\": {gain, ugf (unity-gain frequency or GBW), pm (phase margin), "
               "sr (slew rate), power, cmrr, psrr, offset}: each {value, unit, quote, condition} where condition is the exact text span that "
               "gives the conditions of that number (or null). Use null for everything not in the text.\n\nJSON shape: "
               "{\"vdd\": {...}|null, \"vss\": ..., \"cl\": ..., \"ibias\": ..., \"temperature\": ..., \"corner\": ..., \"vcm\": ..., "
               "\"rl\": ..., \"metrics\": {\"gain\": ..., ...}}")


def make_llm(url, model, timeout=300):
    """llm_fn(messages) -> text, over engine/llm.py chat (Ollama or cli: backends)."""
    import llm

    def fn(messages):
        return llm.chat(url, model, messages, temperature=0.0, timeout=timeout, json_mode=True, num_ctx=8192)["text"]
    return fn


def _items(v):
    if v is None:
        return []
    return v if isinstance(v, list) else [v]


def _parse_reply(text):
    import llm
    d = llm.parse_json(text)
    if not isinstance(d, dict):
        raise ValueError("reply is not a JSON object")
    return d


def _batches(text):
    pre = prefilter(text)
    out, cur = [], ""
    for _, c in pre:
        if cur and len(cur) + len(c) > BATCH_CHARS:
            out.append(cur); cur = ""
        cur += ("\n\n" if cur else "") + c
    if cur:
        out.append(cur)
    return out


def _user_msg(doc_name, body):
    return SCHEMA_TEXT + "\n\nDocument: %s\n\n<<<\n%s\n>>>" % (doc_name, body)


def llm_extract(docs, llm_fn, tech=None):
    """Runs the LLM over every doc batch, checks each answer, re-asks once per batch with the rejection reasons.
    Returns (accepted, rejected, calls): accepted = {field: [(doc, rec, pin)]}; metrics under 'm:<name>' with rec['condition']."""
    accepted, rejected, calls = {}, [], 0
    for dname, raw in docs.items():
        text = clean_text(raw)
        dn = norm_ws(text)
        for body in _batches(text):
            msgs = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": _user_msg(dname, body)}]
            bad = []
            for attempt in (1, 2):
                try:
                    reply = llm_fn(msgs); calls += 1
                    d = _parse_reply(reply)
                except Exception as e:  # noqa: BLE001  (a backend or JSON failure is reported, never raised into the card flow)
                    rejected.append(dict(field="*", doc=dname, attempt=attempt, reason="LLM call or JSON failed: %s" % str(e)[:160], quote=None))
                    break
                bad = []
                todo = [(f, d.get(f)) for f in FIELDS] + [("m:" + m, (d.get("metrics") or {}).get(m)) for m in METRICS]
                for key, val in todo:
                    if attempt == 2 and key not in redo:
                        continue
                    name = key[2:] if key.startswith("m:") else key
                    for it in _items(val):
                        if it is None or (isinstance(it, dict) and it.get("value") is None and not it.get("quote")):
                            continue
                        try:
                            rec = check_item(name, it, dn, tech)
                            _plaus(name, rec, tech)
                            rec["pin"] = (it.get("pin") or None) if name == "ibias" else None
                            if key.startswith("m:"):
                                cond = it.get("condition")
                                rec["condition"] = norm_ws(clean_text(cond)) if isinstance(cond, str) and norm_ws(clean_text(cond)) in dn else None
                            accepted.setdefault(key, []).append((dname, rec))
                        except Reject as r:
                            bad.append((key, str(r), it.get("quote") if isinstance(it, dict) else None))
                            rejected.append(dict(field=key.replace("m:", ""), doc=dname, attempt=attempt, reason=str(r), quote=(it.get("quote") if isinstance(it, dict) else None)))
                if attempt == 1 and bad:
                    redo = set(k for k, _, _ in bad)
                    msgs = msgs + [{"role": "assistant", "content": reply},
                                   {"role": "user", "content": "These answers were rejected by the checker. Give ONLY the corrected objects for these fields "
                                    "(same JSON shape, other fields null), copying the quote exactly, or null if the text does not state them:\n" +
                                    "\n".join("- %s: %s" % (k.replace("m:", "metrics."), why) for k, why, _ in bad)}]
                else:
                    break
    return accepted, rejected, calls


# ---------------------------------------------------------------- assembling the result
def _same(a, b):
    if a["si"] is None:
        return a["value"] == b["value"]
    return abs(a["si"] - b["si"]) <= 1e-6 * max(abs(a["si"]), 1e-30)


def _group(entries):
    """entries [(doc, rec, prov)] -> list of distinct-value groups."""
    groups = []
    for doc, rec, prov in entries:
        for g in groups:
            if _same(g[0][1], rec):
                g.append((doc, rec, prov)); break
        else:
            groups.append([(doc, rec, prov)])
    return groups


def _row(field, doc, rec, prov, pin=None):
    r = dict(field=field, value=rec["value"], unit=rec["unit"], quote=rec["quote"], provenance=prov, doc=doc)
    if pin:
        r["pin"] = pin
    if field in CARD_TARGET:
        r["card_target"] = CARD_TARGET[field]
    return r


def extract(docs, llm_fn=None, tech=None, regex_fallback=True):
    """docs: {name: text} (or a single str). Returns the result dict; nothing is applied anywhere.
    llm_fn None -> regex path only. regex_fallback: fields with no accepted LLM value are filled by the regex path when it is unambiguous."""
    if isinstance(docs, str):
        docs = {"doc": docs}
    acc, rejected, calls = {}, [], 0
    if llm_fn is not None:
        la, rejected, calls = llm_extract(docs, llm_fn, tech)
        for k, v in la.items():
            acc[k] = [(d, r, "llm_extracted") for d, r in v]
    rx = regex_extract(docs, tech) if (llm_fn is None or regex_fallback) else {}
    for f, lst in rx.items():
        key = f if f in FIELDS else "m:" + f
        if key in acc:
            continue
        if len(_group([(d, r, "script_regex") for d, _, r in lst])) == 1:      # one unambiguous value only
            d, q, r = lst[0]
            acc[key] = [(d, r, "script_regex")]
    conditions, conflicts, reference, ref_conflicts = [], [], [], []
    for key in [f for f in FIELDS] + ["m:" + m for m in METRICS]:
        ent = acc.get(key)
        if not ent:
            continue
        name = key.replace("m:", "")
        pins = sorted(set(r.get("pin") or "" for _, r, _ in ent))
        for pin in pins:
            sub = [(d, r, p) for d, r, p in ent if (r.get("pin") or "") == pin]
            groups = _group(sub)
            if len(groups) == 1:
                d, r, p = groups[0][0]
                if key.startswith("m:"):
                    reference.append(dict(metric=name, value=r["value"], unit=r["unit"], quote=r["quote"], condition=r.get("condition"), provenance=p, doc=d))
                else:
                    conditions.append(_row(name, d, r, p, pin or None))
            else:
                cand = [dict(value=g[0][1]["value"], unit=g[0][1]["unit"], quote=g[0][1]["quote"], provenance=g[0][2], doc=g[0][0]) for g in groups]
                c = dict(field=name, pin=pin or None, candidates=cand,
                         ask="Problem: the document gives %d different %s values (%s). Cause: the text states more than one value (nominal vs sweep, "
                             "several designs). Options: (1) pick one value, (2) leave the field at the default, (3) enter your own value."
                             % (len(cand), name, "; ".join("%s %s" % (_fmt(x["value"]), x["unit"]) for x in cand)))
                (ref_conflicts if key.startswith("m:") else conflicts).append(c)
    return dict(mode="llm" if llm_fn else "regex", llm_calls=calls, docs=list(docs), conditions=conditions, conflicts=conflicts,
                rejected=rejected, reference=reference, reference_conflicts=ref_conflicts, range_label=RANGE_LABEL)


def _fmt(v):
    return v if isinstance(v, str) else "%.6g" % v


# ---------------------------------------------------------------- confirmation and application (hook points)
def format_confirmation(res):
    """Text shown to the user BEFORE anything overrides a job value."""
    lines = ["Conditions found in %s (%s):" % (", ".join(res["docs"]), "LLM + script check" if res["mode"] == "llm" else "script regex only")]
    for c in res["conditions"]:
        lines.append("  %-12s = %s %s   [%s]  \"%s\"  -> %s" % (c["field"] + ("(%s)" % c["pin"] if c.get("pin") else ""), _fmt(c["value"]), c["unit"],
                                                                 c["provenance"], c["quote"][:90], c.get("card_target", "")))
    for c in res["conflicts"]:
        lines.append("  CONFLICT %s: " % c["field"] + " | ".join("%s %s \"%s\"" % (_fmt(x["value"]), x["unit"], x["quote"][:60]) for x in c["candidates"]))
        lines.append("    " + c["ask"])
    for r in res["rejected"]:
        lines.append("  rejected %s: %s" % (r["field"], r["reason"]))
    return "\n".join(lines)


def to_overrides(res, choose=None):
    """The values in the units of the existing card/job fields. choose: {field: index into that conflict's candidates} (the user's pick);
    a conflicting field without a pick is left out. Returns {"technology": {...}, "params": {...}, "pin_map": {...}, "temp": degC, "report_only": {...}}."""
    choose = choose or {}
    vals = dict((c["field"] + ("@" + c["pin"] if c.get("pin") else ""), c) for c in res["conditions"])
    for c in res["conflicts"]:
        k = c["field"] + ("@" + c["pin"] if c.get("pin") else "")
        if k in choose or c["field"] in choose:
            x = c["candidates"][choose.get(k, choose.get(c["field"]))]
            vals[k] = dict(field=c["field"], value=x["value"], pin=c.get("pin"))
    ov = dict(technology={}, params={}, pin_map={}, report_only={})
    for k, c in vals.items():
        f, v = c["field"], c["value"]
        if f == "vdd":
            ov["technology"]["vdd"] = v
        elif f == "corner":
            ov["technology"]["corners"] = [v]
        elif f == "cl":
            ov["params"]["cl"] = v * 1e12              # pF, as analyses[].params.cl
        elif f == "ibias":
            ov["params"].setdefault("ibias", v * 1e6)  # uA, as analyses[].params.ibias
            ov["pin_map"].setdefault("bias", {})["ibias_ua"] = v * 1e6
        elif f == "vcm":
            ov["pin_map"]["vcm_v"] = v
            ov["pin_map"]["vcm_from"] = "testbench"   # v5.7: card["vcm_source"] then says testbench, not user_given
        elif f == "temperature":
            ov["temp"] = v
        else:
            ov["report_only"][f] = v
    return ov


def apply_confirmed(job, res, confirmed, choose=None):
    """Writes the CONFIRMED fields (list of field names) into a copy of `job` (same keys the UI/pipeline read today). Returns the copy."""
    sub = dict(res, conditions=[c for c in res["conditions"] if c["field"] in confirmed],
               conflicts=[c for c in res["conflicts"] if c["field"] in confirmed])
    ov = to_overrides(sub, choose)
    out = json.loads(json.dumps(job))
    out.setdefault("technology", {}).update(ov["technology"])
    for a in out.get("analyses", []):
        p = a.setdefault("params", {})
        for k, v in ov["params"].items():
            if k in p or k == "cl":
                p[k] = "%g" % v
    if ov["pin_map"]:
        pm = out.setdefault("pin_map", {})
        for k, v in ov["pin_map"].items():
            pm.setdefault(k, {}).update(v) if isinstance(v, dict) else pm.__setitem__(k, v)
    if "temp" in ov:
        out["temp"] = ov["temp"]
        out["temp_c"] = ov["temp"]   # M-12: the field the pipeline reads (autocard.build -> generate_card(temp=))
    return out


def compare_reference(reference, measured):
    """Measured vs published (SI values, script arithmetic): rows {metric, published, measured, delta_pct}. measured: {metric: SI value}."""
    rows = []
    for r in reference:
        m = measured.get(r["metric"])
        if m is None:
            continue
        pub = r["value"]
        rows.append(dict(metric=r["metric"], published=pub, measured=m, unit=r["unit"], condition=r.get("condition"),
                         delta_pct=(None if pub == 0 else 100.0 * (m - pub) / abs(pub))))
    return rows
