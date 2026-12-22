"""Script checks for LLM-written sentences in the report and the tech brief (Task 2, user decision 2026-12-22; language rule removed 2026-12-22: the LLM writes ENGLISH, small local models write poor Turkish). Both heuristics are DENEYSEL: no book source.
Rule (c) cause or consequence: the sentence must contain a stem of CAUSE_STEMS (English; a sentence that only restates a value, with no reason or consequence, is dropped).
Rule (a) item: the sentence must cite an item id that exists in the report data (warning W#, observation O#, diagnosis G#, second run V1, failed/unmeasurable test id, non-ok tech check c#).
Drop reasons are counted by the callers under the keys of REASONS."""
import re

CAUSE_STEMS = ("because", "due to", "caused", "cause", "therefore", "so that", "as a result", "result in", "results in", "consequence", "leads to", "lead to", "since ", "affect", "degrad", "reduc", "increas", "lower", "limit",
               "risk", "unreliable", "not reliable", "invalid", "wrong", "deviat", "shift", "may ", "might", "could", "prevent", "violat", "distort", "error", "bias", "drift", "explain", "mean that", "means that", "why")
REASONS = {"no_item": "not tied to a specific item (id)", "item_not_for_test": "the item does not belong to this test (comment on a plain ok metric)",
           "restates_value": "only restates the value (no cause/consequence)", "number": "number or name not in the data", "limit": "sentence limit exceeded"}


def has_cause(s):
    t = s.lower() + " "
    return any(k in t for k in CAUSE_STEMS)


def cited_ids(s, allowed):
    toks = set(re.findall(r"[A-Za-z_][A-Za-z0-9_]*", s))
    return toks & set(allowed)
