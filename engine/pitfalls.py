"""Pitfall rules (knowledge/pitfalls_v2.json) matched to a test and a topology; only the rule text goes to the model."""
import json
from pathlib import Path

PATH = Path(__file__).resolve().parent.parent / "knowledge" / "pitfalls_v2.json"
# deck/JSON-syntax rules that do not apply while the script builds the deck (method mode); kept for the free mode
METHOD_MODE_IRRELEVANT = {"P01_meas_undefined_name", "P03_json_syntax", "P05_dut_pin_count", "P06_missing_dut_instance", "P08_deriv_function_in_meas",
                          "P09_twin_dut_duplicate_names", "P11_meas_syntax_hspice", "P12_analysis_without_output", "P13_node_name_not_in_deck",
                          "P14_meas_point_outside_sweep", "P21_print_plot_probe_lines", "P22_multiple_analysis_cards", "P23_meas_name_redefined",
                          "P24_unknown_dot_commands", "P25_vsource_loop_shorted_source", "P26_hspice_node_mismatch"}
_CACHE = []


def load():
    if not _CACHE:
        try:
            _CACHE.append(json.loads(PATH.read_text()))
        except (OSError, ValueError):
            _CACHE.append([])
    return _CACHE[0]


def topo_tags(card):
    """Topology tags of a card: explicit `topo_tags`, else derived (heuristic; unknown cards give an empty set)."""
    if card.get("topo_tags"):
        return set(card["topo_tags"])
    tags, cid = set(), str(card.get("id", "")).upper()
    if (card.get("textbook") or {}).get("type") == "ota5t" or cid == "DA90":
        tags.add("5T")
    if cid.startswith("TSO"):
        tags.add("two-stage")
    if cid.startswith("FCO"):
        tags.add("folded-cascode")
    if str(card.get("input_type", card.get("input_pos_type", ""))).lower() == "pmos":
        tags.add("pmos-input")
    return tags


def pitfalls_for(tests, card, method_mode=True, cap=6):
    want, topo = set(tests) | {"all"}, topo_tags(card) | {"any"}
    out = []
    for e in load():
        if method_mode and e["id"] in METHOD_MODE_IRRELEVANT:
            continue
        if set(e["test"]) & want and set(e["topology"]) & topo:
            out.append(e)
    # entries that name one of the asked tests (not only "all") first, then the more frequent ones
    out.sort(key=lambda e: (not (set(e["test"]) & set(tests)), -(e.get("count") or 0)))
    return out[:cap]
