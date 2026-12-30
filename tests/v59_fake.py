"""Offline harness for cardgen.generate_card: the HSPICE steps (VCM sweeps, AC sign check) are replaced by hand-made results."""
import contextlib
import tempfile
from pathlib import Path

from common import ROOT

import cardgen as G
import tech


def sweep(devs, hi=1.2, last=None, good=(0.4, 0.9), bad=None, step=0.01):
    """res list of run_vcm_sweep: 0 .. last (default hi) V; inside `good` every device is saturated, outside `bad` (default: the first device) is not."""
    last = hi if last is None else last
    bad = list(bad or devs[:1])
    out = []
    for k in range(int(round(last / step)) + 1):
        v = round(k * step, 4)
        ok = good is not None and good[0] - 1e-9 <= v <= good[1] + 1e-9
        fails = [] if ok else list(bad)
        info = {d: dict(vds=0.3, vdsat=0.1, vgs=0.5, vth=0.3, id=1e-5, margin=-0.1 if d in fails else 0.2, off=False) for d in devs}
        out.append(dict(v=v, fails=fails, fails_m=list(fails), worst=-0.1 if fails else 0.2, wdev=devs[0], info=info, other_fails=[]))
    return out


@contextlib.contextmanager
def patched(results, verdict="confirmed", calls=None):
    """results: {sweep tag: kwargs of sweep()} or None entries (the sweep cannot be simulated)."""
    def run(S, tag, devs, mos_by_name, st, track=False, servo=False):
        if calls is not None:
            calls.append(tag)
        kw = results.get(tag, results.get("*", {}))
        if kw is None:
            raise G.SimError("no sweep data in " + tag)
        return sweep(devs, **kw)
    def no_hspice(work, name, deck, *a, **k):   # the FD output common-mode probe (cardgen) is the only other launch: "no data", never a real job from an offline test
        raise G.SimError("offline test: no HSPICE (%s)" % name)
    saved = {n: getattr(G, n) for n in ("run_vcm_sweep", "ac_sign_check", "sign_ladder", "plain_point", "natural_vout", "run_hspice")}
    chk = dict(verdict=verdict, A=(60.0, 0.0), B=(-20.0, 180.0))
    G.run_vcm_sweep, G.natural_vout = run, lambda *a, **k: None
    G.ac_sign_check = lambda S, vcm, tag, target=None: dict(chk)
    G.sign_ladder = lambda S, vcm, c, *a: (c, None)
    G.plain_point = lambda *a, **k: None
    G.run_hspice = no_hspice
    try:
        yield
    finally:
        for n, f in saved.items():
            setattr(G, n, f)


def card(path, pins_roles, results=None, text=None, vcm_user=None, verdict="confirmed", calls=None, **kw):
    d = Path(tempfile.mkdtemp())
    if text is not None:
        path = d / "c.sp"
        path.write_text(text)
    with patched(results or {}, verdict, calls):
        return G.generate_card(str(path), user_roles=pins_roles, vcm_user=vcm_user, tech_rec=tech.require("saed90"), work=str(d), out_dir=str(d), cl=1e-12, ibias=2e-5, **kw)
