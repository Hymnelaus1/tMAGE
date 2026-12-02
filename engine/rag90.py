"""Modular RAG over the Golden90 pack (docs/33_Modular_RAG_Plan.md).

Modules: lazy indexes -> query (family, test, metrics) -> routing per stage -> deterministic retrieval
(leave-one-out, same family first) -> token budget (trim, dedupe) -> dict for the prompt.
Golden values (card["metrics"]) never enter a prompt. Standard library only.
"""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent / "knowledge" / "golden90"
IDX = ROOT / "index"

_cache = {}

# test id -> ids searched in the card index, in order of preference
RELATED = {
    "ac_loop": ["ac_loop", "stb"],
    "cmrr": ["cmrr", "user_bias_cmrr"],
    "psrr": ["psrr"],
    "tran_slew": ["tran_slew"],
    "offset": ["offset", "op"],
    "power_area": ["power_area", "op"],
}
# metric -> test (used only when a test id is unknown)
METRIC_BOOKS_ORDER = ["cmrr", "psrr", "slewrate", "vos", "power", "gain", "ugf", "bw", "phase_margin"]
BOOKS = [("razavi", "razavi_fundamentals.txt"), ("sedra", "sedra_smith_microelectronic.txt"), ("weste", "weste_harris_cmos_vlsi.txt")]
BOOK_BUDGET_TOKENS = 450
SNIPPET_CHARS = 350
CUES = ("is defined", "defined as", "is called", "is the ratio", "we define", "is given by", "is equal to")


def _load(name):
    if name not in _cache:
        try:
            _cache[name] = json.loads((IDX / (name + ".json")).read_text())
        except (OSError, ValueError):
            _cache[name] = [] if name not in ("book_queries", "hspice_guide") else {}
    return _cache[name]


def cards():
    return _load("cards")


def testbenches():
    return _load("testbenches")


def book_queries():
    return _load("book_queries")


def _tok(text):
    return (len(text) + 3) // 4


def rag_mode(ctx):
    return (ctx.get("rag") or {}).get("rag", "off")


def _card(ctx):
    return (ctx.get("circuit") or {}).get("card") or {}


def _loo(ctx):
    return bool((ctx.get("rag") or {}).get("loo", True))


# ---------------------------------------------------------------- retrieval of cards

def _rank(ctx, test_id):
    """Cards for a test id, best first: exact id before related ids, same family before other families."""
    me = _card(ctx)
    if me.get("id") == "DA90" and test_id == "tran_slew":
        # Reference decks report V/us and may use a different follower range or sensor.
        # DA90 uses its circuit-card stimulus and a raw V/s measurement.
        return []
    topo, fam = me.get("topology"), me.get("family")
    loo = _loo(ctx)
    ids = RELATED.get(test_id, [test_id])
    out = []
    for c in cards():
        if c.get("test_id") not in ids:
            continue
        if loo and c.get("topology") == topo:
            continue
        key = (0 if (not loo and c.get("topology") == topo) else 1,
               0 if c.get("family") == fam else 1,
               ids.index(c["test_id"]),
               c.get("topology", ""))
        out.append((key, c))
    out.sort(key=lambda kc: kc[0])
    return [c for _, c in out]


def _find_tb(topology, test_id):
    for t in testbenches():
        if t.get("topology") == topology and t.get("test_id") == test_id:
            return t
    return None


_DROP_RULE = re.compile(r"pin order|\.include|must be saturated|EXPECT_SAT", re.I)


def _clean_rules(rules):
    out = []
    for r in rules or []:
        r = re.sub(r"\s*Devices that must be saturated:.*$", "", r).strip()
        if r and not _DROP_RULE.search(r):
            out.append(r)
    return out


def _trim_tb(text, max_chars):
    """Keep sources, DUT copies, load and analysis card; drop comments, .include/.option/.temp, .meas and .end."""
    keep = []
    for ln in (text or "").splitlines():
        s = ln.strip()
        low = s.lower()
        if not s or s.startswith("*"):
            continue
        if low.startswith((".include", ".inc", ".option", ".temp", ".meas", ".end", ".lib")):
            continue
        keep.append(s)
    t = "\n".join(keep)
    if len(t) > max_chars:
        t = t[:max_chars].rsplit("\n", 1)[0]
    return t


# ---------------------------------------------------------------- books

def _pages(fname):
    key = "book:" + fname
    if key not in _cache:
        try:
            raw = (ROOT / "books" / fname).read_text(errors="ignore")
        except OSError:
            raw = ""
        _cache[key] = raw.split("\f") if raw else []
    return _cache[key]


def _snippet(page, rx):
    """Sentence-sized window around the first match, whitespace collapsed, at most SNIPPET_CHARS."""
    text = re.sub(r"\s+", " ", page)
    m = rx.search(text)
    if not m:
        return ""
    start = max(text.rfind(". ", 0, m.start()) + 2, m.start() - 150, 0)
    snip = text[start:start + SNIPPET_CHARS]
    if len(text) > start + SNIPPET_CHARS and " " in snip:
        snip = snip.rsplit(" ", 1)[0] + " ..."
    return snip.strip()


def book_snippet(metric):
    """Best single definition snippet for a metric: '[razavi p.403] ...' or ''. Pages scored by match count and definition cues."""
    q = book_queries().get(metric) or []
    best = (0.0, "")
    for item in q:
        try:
            rx = re.compile(item["regex"], re.I)
        except (re.error, KeyError):
            continue
        for tag, fname in BOOKS:
            if not (item.get("hits") or {}).get(fname):
                continue
            for i, page in enumerate(_pages(fname)):
                n = len(rx.findall(page))
                if not n:
                    continue
                digits = sum(ch.isdigit() for ch in page) / float(max(len(page), 1))
                if digits > 0.12 or len(page) < 600:
                    continue                       # index / table pages
                snip = _snippet(page, rx)
                score = min(n, 3) + sum(2 for c in CUES if c in snip.lower()) - (1 if tag != "razavi" else 0) * 0.5
                if snip.count(". ") == 0 and len(snip) < 120:
                    score -= 2
                if score > best[0]:
                    best = (score, "[%s p.%d] %s" % (tag, i + 1, snip))
    return best[1]


# ---------------------------------------------------------------- main API

def _metrics_of(ctx, test_ids):
    ids = set(test_ids)
    out = []
    for a in ctx.get("analyses", []):
        if a.get("id") in ids:
            out += [m for m in a.get("metrics", []) if m not in out]
    return out


def _budget(items, budget_chars):
    """items: list of dicts with 'rules' (list), 'pattern', 'pitfalls', 'testbench'. Trim until under budget."""
    def size(it):
        return sum(len(x) for x in it.get("rules", [])) + len(it.get("pattern", "")) + sum(len(x) for x in it.get("pitfalls", [])) + len(it.get("testbench", ""))
    total = sum(size(i) for i in items)
    for it in items:                                   # 1) testbench text first
        if total <= budget_chars:
            break
        total -= len(it.get("testbench", ""))
        it["testbench"] = ""
    for it in reversed(items):                         # 2) pitfalls, then rules of the last items
        for k in ("pitfalls", "rules"):
            while total > budget_chars and it.get(k):
                total -= len(it[k].pop())
    for it in reversed(items):                         # 3) last lines of the .meas patterns (keep at least 3 lines)
        lines = it.get("pattern", "").split("\n")
        while total > budget_chars and len(lines) > 3:
            total -= len(lines.pop()) + 1
        it["pattern"] = "\n".join(lines)
    return items


def retrieve(ctx, stage, test_ids, budget_tokens=900):
    """Knowledge for one prompt. Returns {} when RAG is off or the stage has no routing."""
    mode = rag_mode(ctx)
    if mode == "off" or stage not in ("stimulus", "measure"):
        return {}
    seen_rules = set()
    items, sources = [], []
    n = max(len(test_ids), 1)
    tb_chars = max(250, int(budget_tokens * 4 * 0.45 / n))
    for tid in test_ids:
        ranked = _rank(ctx, tid)
        if not ranked:
            continue
        c = ranked[0]
        it = {"test": tid, "from": c["topology"] + "/" + c["test_id"], "rules": [], "pattern": "", "pitfalls": [], "testbench": ""}
        if stage == "stimulus":
            for r in _clean_rules(c.get("setup_rules")):
                if r not in seen_rules:
                    seen_rules.add(r)
                    it["rules"].append(r)
            tb = _find_tb(c["topology"], c["test_id"])
            if tb:
                it["testbench"] = _trim_tb(tb.get("text", ""), tb_chars)
        else:
            it["pattern"] = c.get("analysis_pattern", "")
            for p in c.get("pitfalls") or []:
                if p not in seen_rules:
                    seen_rules.add(p)
                    it["pitfalls"].append(p)
        items.append(it)
        sources.append(it["from"])
    _budget(items, budget_tokens * 4 - 700)   # JSON keys, escapes and the note take the rest
    out_items = []
    for it in items:
        o = {"test": it["test"], "from": it["from"]}
        if it["rules"]:
            o["setup_rules"] = it["rules"]
        if it["pattern"]:
            o["analysis_pattern"] = it["pattern"]
        if it["pitfalls"]:
            o["pitfalls"] = it["pitfalls"]
        if it["testbench"]:
            o["working_testbench"] = it["testbench"]
        out_items.append(o)
    res = {"note": ("Examples come from OTHER circuits (other pin order, bias, node names): reuse the method, "
                    "not their names or values; use the pins, bias and metric names given for this circuit."),
           "items": out_items, "sources": sources}
    used = 0
    if mode == "cards_books":
        manual = _load("hspice_guide")
        for tid in dict.fromkeys(test_ids):
            excerpt = manual.get(tid, {}).get(stage)
            if excerpt:
                note = {"test": tid, **excerpt}
                cost = _tok(json.dumps(note))
                if used + cost <= BOOK_BUDGET_TOKENS:
                    res.setdefault("hspice_guide", []).append(note)
                    sources.append(excerpt["source"])
                    used += cost
    if stage == "measure" and mode == "cards_books":
        snips = []
        for m in METRIC_BOOKS_ORDER:
            if m not in _metrics_of(ctx, test_ids):
                continue
            s = book_snippet(m)
            if s and used + _tok(s) <= BOOK_BUDGET_TOKENS:
                snips.append({"metric": m, "text": s})
                used += _tok(s)
        if snips:
            res["book_definitions"] = snips
            res["sources"] = sources + ["book/" + s["text"].split("]")[0].lstrip("[") for s in snips]
    return res


def pitfalls_for(ctx, test_ids):
    """Pitfalls of the retrieved cards (conditional pattern: added to the prompt after a failed attempt)."""
    if rag_mode(ctx) == "off":
        return []
    out = []
    for tid in test_ids:
        ranked = _rank(ctx, tid)
        if ranked:
            for p in ranked[0].get("pitfalls") or []:
                if p not in out:
                    out.append(p)
    return out
