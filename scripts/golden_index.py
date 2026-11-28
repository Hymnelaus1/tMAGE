#!/usr/bin/env python3
"""Index the Golden90 knowledge pack for the modular RAG engine.

Writes knowledge/golden90/index/{cards,testbenches,book_queries}.json.
Standard library only (Python 3.9+). The "Expected (golden)" part of every
card is dropped: scoring data must never reach a prompt.
"""
import glob
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
G90 = os.path.join(ROOT, "knowledge", "golden90")
OUT = os.path.join(G90, "index")
REL = "knowledge/golden90"

FAMILY = {"DA": "OTA", "TSO": "OTA", "FCO": "OTA", "LDO": "OTA", "BIO": "OTA",
          "CM": "CM", "BGR": "REF", "LNA": "RF", "COMP": "COMP", "OSC": "OSC"}

# heading label (lower case, parentheses removed) -> section kind
LABELS = [
    (r"^purpose|^amac|^amaç", "purpose"),
    (r"^setup|^kural|^dut$", "setup"),
    (r"^analysis|^working \.meas|^\.meas", "analysis"),
    (r"^expected|^beklenen", "expected"),
    (r"^pitfall|^llm|^tuzak", "pitfalls"),
    (r"^working testbench|^calisan tb|^çalışan tb|^deck", "tb"),
]

HEAD_RE = re.compile(r"^(?:\*\*(?P<b>[^*]+?)\*\*\s*(?P<rest>.*)|##\s+(?P<h>.+?)\s*)$")


def kind_of(label):
    lab = re.sub(r"\(.*?\)", "", label).strip().rstrip(":").strip().lower()
    for pat, kind in LABELS:
        if re.search(pat, lab):
            return kind
    return None


def split_sections(text):
    """Return list of (kind, [lines]) in file order; kind None = unknown."""
    secs = []
    cur = None
    in_code = False
    for line in text.splitlines():
        if line.startswith("```"):
            in_code = not in_code
            if cur is not None:
                cur[1].append(line)
            continue
        if not in_code:
            m = HEAD_RE.match(line)
            if m and not line.startswith("# "):
                label = (m.group("b") or m.group("h") or "").strip()
                rest = m.group("rest") or ""
                kind = kind_of(label)
                if m.group("b") and rest.startswith(":"):
                    rest = rest[1:]
                if kind is not None or m.group("h"):
                    cur = [kind, [], label]
                    secs.append(cur)
                    if rest.strip():
                        cur[1].append(rest.strip())
                    continue
        if cur is not None:
            cur[1].append(line)
    return secs


def bullets_or_text(lines):
    items = []
    para = []
    for ln in lines:
        s = ln.strip()
        if s.startswith("- "):
            if para:
                items.append(" ".join(para))
                para = []
            items.append(s[2:].strip())
        elif s:
            para.append(s)
        elif para:
            items.append(" ".join(para))
            para = []
    if para:
        items.append(" ".join(para))
    return items


def code_block(lines):
    out = []
    inside = False
    for ln in lines:
        if ln.startswith("```"):
            inside = not inside
            continue
        if inside:
            out.append(ln)
    return "\n".join(out).strip()


def analysis_lines_from_tb(tb_text):
    keep = []
    for ln in tb_text.splitlines():
        if re.match(r"^\s*\.(ac|dc|tran|op|lstb|noise|temp|stb|pz|tf)\b", ln, re.I):
            keep.append(ln.strip())
    return keep


def parse_card(path, topo, tbs):
    text = open(path, encoding="utf-8").read()
    stem = os.path.splitext(os.path.basename(path))[0]
    secs = split_sections(text)
    purpose = []
    setup = []
    analysis = ""
    pitfalls = []
    tb_name = None
    found = set()
    meas_inline = []
    for kind, lines, label in secs:
        if kind is None:
            continue
        found.add(kind)
        if kind == "purpose":
            purpose += bullets_or_text(lines)
        elif kind == "setup":
            setup += bullets_or_text(lines)
        elif kind == "pitfalls":
            pitfalls += bullets_or_text(lines)
        elif kind == "analysis":
            cb = code_block(lines)
            if cb:
                analysis = cb
            else:
                # golden-values format: keep only the .meas commands, never the values
                for ln in lines:
                    for mm in re.finditer(r"`(\.meas[^`]*)`", ln):
                        meas_inline.append(mm.group(1))
        elif kind == "tb":
            mm = re.search(r"(tb_[A-Za-z0-9_]+\.sp)", " ".join(lines) + " " + label)
            if mm:
                tb_name = mm.group(1)
        # "expected": deliberately ignored
    if not purpose:
        h1 = re.match(r"^#\s+\S+\s+[\u2014-]\s+(.+)$", text.splitlines()[0]) if text else None
        if h1:
            purpose.append(h1.group(1).strip())
            found.add("purpose")
    if not analysis and not meas_inline:
        for ln in setup:
            meas_inline += re.findall(r"`(\.meas[^`]*)`", ln)
    if not analysis and meas_inline:
        head = []
        tbf = tb_name or ("tb_%s.sp" % stem)
        if tbf in tbs:
            head = analysis_lines_from_tb(tbs[tbf])
        analysis = "\n".join(head + meas_inline)
    if tb_name is None and ("tb_%s.sp" % stem) in tbs:
        tb_name = "tb_%s.sp" % stem
    if tb_name is not None and tb_name not in tbs:
        tb_name = None
    code = topo.split("_", 1)[1]
    return {
        "topology": topo,
        "family": FAMILY[code],
        "test_id": stem,
        "purpose": " ".join(purpose),
        "setup_rules": setup,
        "analysis_pattern": analysis,
        "pitfalls": pitfalls,
        "tb_file": ("%s/%s/%s" % (REL, topo, tb_name)) if tb_name else None,
    }, found


def main():
    os.makedirs(OUT, exist_ok=True)
    topos = sorted(d for d in os.listdir(G90)
                   if re.match(r"^\d\d_[A-Z]+$", d) and os.path.isdir(os.path.join(G90, d)))
    cards = []
    tbs_out = []
    kinds = ["purpose", "setup", "analysis", "pitfalls", "tb", "expected"]
    stats = {}
    for topo in topos:
        tbs = {}
        for p in sorted(glob.glob(os.path.join(G90, topo, "tb_*.sp"))):
            with open(p, encoding="utf-8", errors="replace") as f:
                tbs[os.path.basename(p)] = f.read()
        for name, txt in tbs.items():
            tbs_out.append({"topology": topo, "test_id": name[3:-3],
                            "file": "%s/%s/%s" % (REL, topo, name), "text": txt})
        for p in sorted(glob.glob(os.path.join(G90, topo, "cards", "*.md"))):
            card, found = parse_card(p, topo, tbs)
            cards.append(card)
            st = stats.setdefault(topo, {"cards": 0, "empty_analysis": 0})
            st["cards"] += 1
            for k in kinds:
                st[k] = st.get(k, 0) + (1 if k in found else 0)
            if not card["analysis_pattern"]:
                st["empty_analysis"] += 1
    with open(os.path.join(OUT, "cards.json"), "w", encoding="utf-8") as f:
        json.dump(cards, f, indent=1, ensure_ascii=False)
    with open(os.path.join(OUT, "testbenches.json"), "w", encoding="utf-8") as f:
        json.dump(tbs_out, f, indent=1, ensure_ascii=False)

    # textbook query map
    queries = {
        "gain": ["open-loop gain", "differential gain", "voltage gain"],
        "bw": ["3-dB frequency", "bandwidth"],
        "ugf": ["unity-gain frequency", "unity-gain bandwidth"],
        "phase_margin": ["phase margin"],
        "cmrr": ["common-mode rejection"],
        "psrr": ["power.supply rejection"],
        "slewrate": ["slew rate", "slew-rate"],
        "vos": ["input offset voltage", "offset voltage"],
        "power": ["power dissipation", "power consumption"],
        "noise": ["input-referred noise", "thermal noise"],
        "icmr": ["input common-mode range", "common-mode input range"],
        "current_mirror": ["output resistance of the current mirror", "current mirror"],
        "bandgap": ["bandgap", "temperature coefficient"],
        "ldo": ["dropout voltage", "low-dropout", "line regulation", "load regulation"],
    }
    pages = {}
    for p in sorted(glob.glob(os.path.join(G90, "books", "*.txt"))):
        with open(p, encoding="utf-8", errors="replace") as f:
            pages[os.path.basename(p)] = f.read().split("\f")
    result = {}
    for metric, pats in queries.items():
        kept = []
        for pat in pats:
            rx = re.compile(pat, re.I)
            hits = {}
            for book, pgs in pages.items():
                n = sum(1 for pg in pgs if rx.search(pg))
                if n:
                    hits[book] = n
            if hits:
                kept.append({"regex": pat, "hits": hits, "total": sum(hits.values())})
        if kept:
            result[metric] = kept
    with open(os.path.join(OUT, "book_queries.json"), "w", encoding="utf-8") as f:
        json.dump(result, f, indent=1, ensure_ascii=False)

    print("topology: cards purpose setup analysis pitfalls tb expected empty_analysis")
    tot = {}
    for topo, st in stats.items():
        print("%-8s %3d %3d %3d %3d %3d %3d %3d %3d" % (
            topo, st["cards"], st["purpose"], st["setup"], st["analysis"],
            st["pitfalls"], st["tb"], st["expected"], st["empty_analysis"]))
        for k, v in st.items():
            tot[k] = tot.get(k, 0) + v
    print("TOTAL    %s" % json.dumps(tot, sort_keys=True))
    print("cards=%d testbenches=%d book pages=%s" % (
        len(cards), len(tbs_out), {b: len(p) for b, p in pages.items()}))
    for m, kept in result.items():
        print("  %-14s %s" % (m, ", ".join("%s=%d" % (k["regex"], k["total"]) for k in kept)))
    missing = [q for q in queries if q not in result]
    if missing:
        print("metrics without any hit:", missing)
    return 0


if __name__ == "__main__":
    sys.exit(main())
