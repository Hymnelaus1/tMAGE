#!/usr/bin/env python3
"""v5.7 (deneysel): make a technology record from a model card the user's netlist brings (.model ... NMOS|PMOS, e.g. a BSIM3 130 nm card).
Usage: python3 -I scripts/make_card_tech.py ID FILE [--vdd V] [--temp C]     FILE = the card file, or a netlist with inline .model cards.
Writes config/tech/ID.json (TT only = the card as given) and, for inline cards, config/tech/ID.cards.inc. Device names, level, Vth0 and tox are
read from the card; nothing is estimated. Without --vdd the record has no supply and the job must give VDD."""
import argparse, json, re, sys
from pathlib import Path

TECH = Path(__file__).resolve().parent.parent / "config" / "tech"


def cards(text):
    """[(name, 'nmos'|'pmos', params, card text)] of the .model MOS cards."""
    out, cur = [], None
    for ln in text.splitlines():
        s = ln.strip()
        if not s or s[0] in "*$":
            continue
        if s[0] == "+" and cur is not None:
            cur.append(ln)
            continue
        cur = [ln] if s.lower().startswith(".model") else None
        if cur is not None:
            out.append(cur)
    res = []
    for c in out:
        body = " ".join([c[0].split("$")[0]] + [x.strip()[1:].split("$")[0] for x in c[1:]])
        m = re.match(r"(?i)\s*\.model\s+(\S+)\s+(nmos|pmos)\b", body)
        if m:
            kv = {k.lower(): v.strip("'\"()") for k, v in re.findall(r"(\w+)\s*=\s*('[^']*'|\([^)]*\)|[^\s()]+)", body)}
            res.append((m.group(1), m.group(2).lower(), kv, "\n".join(c)))
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("id")
    ap.add_argument("file")
    ap.add_argument("--vdd", type=float)
    ap.add_argument("--temp", type=float, default=25.0)   # HSPICE default temperature
    a = ap.parse_args()
    if not re.match(r"^card_[A-Za-z0-9_-]+$", a.id):
        sys.exit("ID must start with card_ (so a generated record never overwrites a shipped one)")
    src = Path(a.file).resolve()
    text = src.read_text(errors="ignore")
    sys.path.insert(0, str(TECH.parent.parent / "engine"))
    import tech as techmod
    secs = techmod._sections(text)   # v5.8: a corner library (.lib NAME ... .endl) gives one library line per corner; the cards are read from TT
    corners = {c: s for c, names_ in (("TT", ("tt", "typical")), ("FF", ("ff",)), ("SS", ("ss",)), ("SF", ("sf",)), ("FS", ("fs",))) for s in names_ if s in secs}
    if secs and "TT" not in corners:
        sys.exit("Problem: the model library %s has no TT section. | Cause: its sections are %s. | What to do: (a) name the typical section tt or typical, "
                 "(b) give a file with plain .model cards." % (src.name, ", ".join(sorted(secs))))
    cs = cards(secs[corners["TT"]] if secs else text)
    pol = {p for _, p, _, _ in cs}
    if pol != {"nmos", "pmos"}:
        sys.exit("Problem: NMOS and PMOS .model cards are both needed. | Cause: found %s in %s. | What to do: (a) give the file with both cards, "
                 "(b) use a PDK technology record." % (", ".join(n for n, _, _, _ in cs) or "none", src))
    inc = src
    if not secs and re.search(r"(?im)^\s*\.subckt\b|^[mxvirc]\S*\s+\S+\s+\S+", text):   # a netlist: copy only the cards
        inc = TECH / (a.id + ".cards.inc")
        inc.write_text("* .model cards copied from %s\n" % src + "\n".join(c for _, _, _, c in cs) + "\n")
    names = {p: "^(%s)$" % "|".join(re.escape(n) for n, q, _, _ in cs if q == p) for p in ("nmos", "pmos")}
    rec = {"id": a.id, "label": "User model card %s (deneysel)" % src.name, "simulator": "hspice", "vdd": a.vdd, "vss": 0, "temp_nom": a.temp,
           "pdk": str(inc.parent), "lib_lines": {c: [".lib '{pdk}/%s' %s" % (inc.name, s)] for c, s in corners.items()} if secs else {"TT": [".include '{pdk}/%s'" % inc.name]}, "extra_libs": {}, "devices": names,
           "device_style": "m", "inner_element": None, "mismatch": None, "passive_models": [], "passive_hint_rx": None,
           "scale_note": "deneysel: model card supplied by the user, not a foundry PDK; origin and accuracy of the card are not verified. TT = the card as given (for a corner library: its TT / typical section).",
           "card_params": {n: {"type": p, "level": kv.get("level"), "vth0": kv.get("vth0"), "tox": kv.get("tox"), "source": str(src)} for n, p, kv, _ in cs}}
    (TECH / (a.id + ".json")).write_text(json.dumps(rec, indent=1) + "\n")
    for n, v in rec["card_params"].items():
        print(n, v["type"], "level", v["level"], "vth0", v["vth0"], "tox", v["tox"])


if __name__ == "__main__":
    main()
