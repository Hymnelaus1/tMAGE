"""M-26: transparency of bias moves. cardgen records, in card['bias_moves'], every bias value that a fine pass moved away from the coarse pick
(pin, kind, coarse, final, factor, moved_by, reason). This module turns the records into the report lines (section 3) and the warning.
Warning threshold: factor >= 2 or <= 0.5 (WARN_FACTOR); no source, empirical. A user-given bias is never moved (cardgen skips the searches for it)."""

WARN_FACTOR = 2.0   # empirical, no source: a final bias that differs from the coarse pick by x2 or more (or x0.5 or less) is worth a warning


def _val(m, v):
    return "%.4g %s" % (v * 1e6, "µA") if m.get("kind") == "current" else "%.4g V" % v


def lines(card):
    """[(name, text)] for section 3 of the report, one per moved bias pin."""
    out = []
    for m in (card or {}).get("bias_moves") or []:
        out.append(("Bias " + m["pin"], "%s (coarse search %s, moved ×%.3g by the %s; coarse point rejected: %s)" % (
            _val(m, m["final"]), _val(m, m["coarse"]), m["factor"], m["moved_by"], m["reason"])))
    return out


def warnings(card):
    """[text] for the warnings section: a bias that ended up a factor >= 2 (or <= 0.5) away from the coarse pick."""
    out = []
    for m in (card or {}).get("bias_moves") or []:
        f = m["factor"]
        if f >= WARN_FACTOR - 1e-9 or f <= 1.0 / WARN_FACTOR + 1e-9:
            out.append("WARNING: bias %s was moved ×%.3g away from the coarse pick (%s -> %s, %s). The circuit may only balance itself at this point; "
                       "compare it with your design value (threshold ×2 / ×0.5: empirical, no source)." % (
                           m["pin"], f, _val(m, m["coarse"]), _val(m, m["final"]), m["moved_by"]))
    return out


def search_notes(card, text_of):
    """[text] one per bias pin the user did not give (card bias_source 'search'): the value the script's bias search found (coarse search, then the fine pass), as a report note.
    text_of(card, pin) -> value text (pipeline.M_bias_text). Numbers come from the card only. The same note is used whether the decision field is on or off (D2 never stops the run)."""
    out = []
    moves = {m["pin"]: m for m in (card or {}).get("bias_moves") or []}
    for p, src in ((card or {}).get("bias_source") or {}).items():
        if src != "search":
            continue
        m = moves.get(p)
        how = ("coarse %s, fine pass ×%.3g" % (_val(m, m["coarse"]), m["factor"])) if m else "coarse search; the fine pass did not move it"
        out.append("Bias %s was not given; found by the script bias search: %s (%s). Check it against your design value." % (p, text_of(card, p), how))
    return out
