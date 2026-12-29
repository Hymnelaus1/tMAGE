"""Optional export of the six method tests using one DUT definition and PDK corner.

AC uses three copies, slew and offset each use their own follower, and power
uses the differential copy at fixed VCM during the offset DC sweep. The method
measures positive-rail power, including current bias drawn from that rail.
Independent bias supplies share their ideal sources and have no power term.
Separate decks still provide execution and retry isolation.
"""
import math
import re
from collections.abc import Mapping

import methods as M
from cardgen import parse_number
from deckformat import diagnose_deck, render_deck, subcircuit_pin_order


_TESTS = ("ac_loop", "cmrr", "psrr", "tran_slew", "offset", "power_area")
_AC = ("ac_loop", "cmrr", "psrr")
_SHARED = {"cl": _TESTS, "vcm": (*_AC, "offset", "power_area"), "flo": _AC, "servo": (*_AC, "power_area")}
_NUMERIC = ("vcm", "cl", "flo", "vl", "vh")


def _prepare(card, subckt, params, per_analysis):
    ok, reason = M.applicable(card)
    if not ok:
        raise ValueError(f"Combined export requires an applicable method card: {reason}")
    if not subckt or len({pin.lower() for pin in card["pins"]}) != len(card["pins"]):
        raise ValueError("Combined export requires a subcircuit name and unique card pins.")
    per_analysis = per_analysis or {}
    unknown = per_analysis.keys() - set(_TESTS)
    if unknown:
        raise ValueError("Unsupported combined analyses: " + ", ".join(sorted(unknown)))
    built = {}
    vdd = M.suggestions(card)["vdd"]
    for test in _TESTS:
        specific = per_analysis.get(test, {})
        if not isinstance(specific, Mapping):
            raise ValueError(f"Combined {test} parameters must be a mapping.")
        requested = {**(params or {}), **specific}
        for name in (*_NUMERIC, "vdd"):
            if name in requested:
                try:
                    value = float(requested[name])
                except (ValueError, TypeError):
                    value = math.nan
                if not math.isfinite(value):
                    raise ValueError(f"Combined {test} requires a finite numeric {name}.")
                if name == "vdd" and value != vdd:
                    raise ValueError(f"Combined {test} vdd={value:g} differs from card VDD={vdd:g} V.")
        if isinstance(requested.get("servo"), str) and requested["servo"].lower() not in {"0", "1", "false", "true", "no", "yes", "off", "on"}:
            raise ValueError(f"Combined {test} servo must be true or false.")
        built[test] = M.build(test, card, subckt, requested)

    for name, tests in _SHARED.items():
        values = {test: built[test][1][name] for test in tests}
        if len(set(values.values())) != 1:
            detail = ", ".join(f"{test}={value}" for test, value in values.items())
            raise ValueError(f"Combined export requires a shared {name}: {detail}.")
    p, slew = built["cmrr"][1], built["tran_slew"][1]
    if not all(math.isfinite(p[name]) for name in ("vdd", "vcm", "cl", "flo")) or min(p["vdd"], p["cl"], p["flo"]) <= 0:
        raise ValueError("Combined export requires finite VCM and positive VDD, load capacitance and AC measurement frequency.")
    if not all(math.isfinite(slew[name]) for name in ("vl", "vh")) or slew["vh"] <= slew["vl"]:
        raise ValueError("Combined export requires increasing, finite slew pulse levels.")
    return built


def _elements(body):
    return [line for line in body.splitlines() if line.strip() and not line.lstrip().startswith(("*", "."))]


def _element_name(line):
    return line.split()[0].lower()


def _analysis(body, name):
    lines = [line for line in body.splitlines() if line.strip() and _element_name(line) == name]
    if len(lines) != 1:
        raise ValueError(f"Combined export expected one {name} card, found {len(lines)}.")
    return lines[0]


def _meas(measurements):
    return [line for line in measurements.splitlines() if line.strip() and _element_name(line) in {".meas", ".measure"}]


def _offset_elements(lines, card):
    rename = {"vin": "vin_os", "out": "out_os", "vdd": "vdd_os", "xdut": "xos", "cl_dut": "cl_os"}
    for pin in M.pins_by_role(card).get("bias_current", []):
        rename[f"ib_{pin}_dut".lower()] = f"ib_{pin}_os"
    for line in lines:
        fields = line.split()
        names = fields[:-1] if fields[0].lower() == "xdut" else fields
        yield " ".join([rename.get(field.lower(), field) for field in names] + fields[len(names):])


def _check_power_copy(rejection, power):
    # AC annotations on independent sources have no effect in a DC analysis.
    def dc_elements(body):
        return {re.split(r"\s+ac\s+", line, maxsplit=1, flags=re.I)[0] for line in _elements(body)}

    if not dc_elements(power) <= dc_elements(rejection):
        raise ValueError("Combined differential copy does not match the separate DC power circuit.")


def build(card, subckt, params=None, *, per_analysis=None):
    """Build sections using shared values, checking optional per-test overrides.

    Each override is a method parameter mapping keyed by analysis ID. The six
    loads, AC settings, DC bias point and servo configurations have to match
    wherever a copy or sweep axis is shared. Omitted parameters use the card.
    """
    built = _prepare(card, subckt, params, per_analysis)
    (gain, gain_meas), _ = built["ac_loop"]
    (rejection, rejection_meas), p = built["cmrr"]
    (slew, slew_meas), _ = built["tran_slew"]
    (offset, offset_meas), _ = built["offset"]
    (power, power_meas), _ = built["power_area"]
    if (rejection, rejection_meas) != built["psrr"][0]:
        raise ValueError("Combined CMRR and PSRR require the same rejection copies and measurement definitions.")
    # power_area feeds tMAGE's supply-side bias sources from vddb_d: copy D of the shared circuit is wired the same way (an ideal current source, so AC is unchanged)
    ext = {_element_name(line): line for line in _elements(power) if "vddb_d" in line.split()[1:3]}
    if ext:
        rejection = "\n".join([ext.get(_element_name(line), line) if line.strip() else line for line in rejection.splitlines()] + [ext["vddb_d"]])
    _check_power_copy(rejection, power)

    sweep = _analysis(gain, ".ac")
    gain_ac, rejection_ac = sweep.split(), _analysis(rejection, ".ac").split()
    if gain_ac[:4] != rejection_ac[:4] or parse_number(gain_ac[4]) < parse_number(rejection_ac[4]):
        raise ValueError("Combined AC requires compatible response and rejection sweep grids.")

    common = [line for line in _elements(rejection) if _element_name(line) == "vss" or _element_name(line).startswith("vb_")]
    shared_names = {_element_name(line) for line in common}
    for test, body in (("ac_loop", gain), ("tran_slew", slew), ("offset", offset), ("power_area", power)):
        if [line for line in _elements(body) if _element_name(line) in shared_names] != common:
            raise ValueError(f"Combined {test} has incompatible shared supply or bias sources.")
    tb1 = [line for line in _elements(rejection) if _element_name(line) not in shared_names]
    tb2 = [line for line in _elements(slew) if _element_name(line) not in shared_names]
    tb3 = list(_offset_elements([line for line in _elements(offset) if _element_name(line) not in shared_names], card))

    dc = _analysis(offset, ".dc").replace(".dc vin ", ".dc vin_os ", 1)
    tran = _analysis(slew, ".tran")
    offset_lines = [re.sub(r"\b(v|i)\((out|vin|vdd)\)", r"\1(\2_os)", line) for line in _meas(offset_meas)]
    power_lines = [re.sub(r"^(\.meas(?:ure)?\s+dc\s+)vout_dc\b", r"\1vout_power_dc", line) for line in _meas(power_meas)]
    return {"params": p, "slew_params": built["tran_slew"][1], "common": common, "tb1": tb1, "tb2": tb2, "tb3": tb3,
            "analyses": [".op", sweep, dc, tran],
            "meas": [("AC response (differential copy D)", _meas(gain_meas)),
                     ("CMRR and PSRR (copies D, C, S, T)", _meas(rejection_meas)),
                     ("Positive-rail power (copy D, VDD × |I(VDD_D)|)", power_lines),
                     ("Slew rate (pulse-driven follower)", _meas(slew_meas)),
                     ("Offset voltage (DC-swept follower)", offset_lines)]}


def render(card, subckt, lib, dut, params=None, title="all", *, per_analysis=None):
    declared = subcircuit_pin_order(dut, subckt)
    if declared is None:
        raise ValueError(f"Combined export requires the inline definition of subcircuit '{subckt}' to verify pin order.")
    if [pin.lower() for pin in declared] != [pin.lower() for pin in card["pins"]]:
        raise ValueError(f"Combined card pin order {card['pins']} disagrees with '{subckt}' declaration {declared}.")
    sections = build(card, subckt, params, per_analysis=per_analysis)
    p, slew = sections["params"], sections["slew_params"]
    body = [*sections["common"], "", "* AC copies: D differential, C common mode, S supply", *sections["tb1"],
            "", "* Slew follower", *sections["tb2"], "", "* Offset follower", *sections["tb3"], "", *sections["analyses"]]
    measurements = [line for head, lines in sections["meas"] for line in (f"* {head}", *lines, "")]
    from provenance import TEMP_C
    lib = (lib.rstrip("\n") + "\n" if lib else "") + f".temp {TEMP_C}\n"   # R4: explicit temperature in every deck
    deck = render_deck("combined", None, lib, dut, "\n".join(body), "\n".join(measurements),
                       title=f"combined testbench: {title}", pin_order=card["pins"], pin_roles=card["roles"],
                       provenance={"stimulus": "method builders", "measurements": "method builders",
                                   "shared parameters": f"vcm={p['vcm']:g} V, cl={p['cl']:g} F, flo={p['flo']:g} Hz, servo={p['servo']}",
                                   "slew pulse": f"{slew['vl']:g} V to {slew['vh']:g} V",
                                   "dependency": "Use the specified PDK/library corner and resolve any DUT include paths."})
    problems = [d for d in diagnose_deck(deck) if d["severity"] == "error" or d["code"] == "SPICE_UNDEFINED_MEASURE_DEPENDENCY"]
    if problems:
        raise ValueError("Invalid combined deck: " + " | ".join(f"line {d['line']}: {d['message']}" for d in problems))
    return deck.text
