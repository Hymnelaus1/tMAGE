"""Cross-family majority voting for LLM decisions (docs/72, v5.4). Standard library only.

A decision is sent to N voters (model@url) of different families. Each vote is validated alone by the existing script checks (decisions.Decider._ask_one);
a vote that fails is dropped. The valid votes are combined by weight. Agreement is only a weak signal (docs/72, lit_v54 item 14): the script check stays the final gate,
and a split or weak vote falls back to the script default with provenance `vote_tie_script_default`.

Provenance added: vote_majority, vote_unanimous, vote_tie_script_default (engine/provenance.py).
Config: TMAGE_VOTE=0/1 (default 0), TMAGE_VOTERS="model@url,model@url,...", TMAGE_VOTE_TIMEOUT seconds per LLM call of a voter (default 150), TMAGE_VOTE_WEIGHTS path of the weights json.
Weights: config/vote_weights.json {"source": ..., "weights": {"model@host": w}}; w = 0 when a preflight canary failed, else the model's measured D4 accuracy.
"""
import json
import os
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MIN_SHARE = 0.6          # winner weight share of the valid weight (= strict majority for equal weights); method: Wang et al., Self-Consistency Improves Chain of Thought Reasoning in Language Models, ICLR 2023 (arXiv 2203.11171), majority vote over sampled answers; the 0.6: deneysel. 3 equal voters accept 2:1, 2 voters need agreement
DEFAULT_TIMEOUT_S = 150  # per LLM call of one voter; deneysel (Jetson 8B models answer in 5-60 s)
DEFAULT_VOTERS = ("qwen3:8b@http://127.0.0.1:11434", "llama3.1:8b@http://127.0.0.1:11434", "glm4:9b@http://127.0.0.1:11434")
WEIGHTS_FILE = ROOT / "config" / "vote_weights.json"
VOTE_PROV = ("vote_majority", "vote_unanimous", "vote_tie_script_default")


def enabled():
    return os.environ.get("TMAGE_VOTE", "0") == "1"


def timeout_s():
    try:
        return float(os.environ.get("TMAGE_VOTE_TIMEOUT", DEFAULT_TIMEOUT_S))
    except ValueError:
        return float(DEFAULT_TIMEOUT_S)


def host_of(url):
    return re.sub(r"^https?://", "", url or "").split("/")[0]


def key_of(model, url):
    return f"{model}@{host_of(url)}"


def load_weights(path=None):
    """-> {"source": str, "weights": {key: w}}; an empty table when the file is missing (every voter then weighs 1.0)."""
    p = Path(path or os.environ.get("TMAGE_VOTE_WEIGHTS") or WEIGHTS_FILE)
    try:
        d = json.loads(p.read_text())
        return {"source": d.get("source", str(p)), "weights": {k: float(v["weight"] if isinstance(v, dict) else v) for k, v in d.get("weights", {}).items()}}
    except Exception:
        return {"source": "none (weights file missing: every voter weighs 1.0)", "weights": {}}


def parse_voters(spec, weights=None):
    """'model@url,model@url' -> [{"model","url","weight","key"}]; weight 0 voters (a canary failed) are dropped here."""
    w = weights if weights is not None else load_weights()
    out = []
    for item in [s.strip() for s in (spec or "").split(",") if s.strip()]:
        model, _, url = item.partition("@")
        if not url:
            continue
        k = key_of(model, url)
        wt = w["weights"].get(k, 1.0)
        if wt > 0:
            out.append({"model": model, "url": url, "weight": wt, "key": k})
    return out


def configured_voters():
    """The voters of the environment when TMAGE_VOTE=1, else []."""
    if not enabled():
        return []
    return parse_voters(os.environ.get("TMAGE_VOTERS") or ",".join(DEFAULT_VOTERS))


def combine(votes, default_id, min_share=MIN_SHARE):
    """votes: [{"model","weight","valid": bool,"final": id,...}] -> {"mode", "final", "share", "n_valid", "n_dropped", "tally", "unanimous"}.
    mode: "none" (0 valid), "single" (1 valid: the caller keeps that voter's own provenance), "unanimous", "majority", "tie"."""
    valid = [v for v in votes if v.get("valid")]
    out = {"n_valid": len(valid), "n_dropped": len(votes) - len(valid), "tally": {}, "share": None, "unanimous": None, "mode": "none", "final": None}
    if not valid:
        return out
    tally = {}
    for v in valid:
        tally[v["final"]] = tally.get(v["final"], 0.0) + float(v.get("weight", 1.0))
    out["tally"] = {k: round(x, 4) for k, x in tally.items()}
    total = sum(tally.values())
    ranked = sorted(tally.items(), key=lambda kv: -kv[1])
    top_id, top_w = ranked[0]
    out["share"] = round(top_w / total, 4) if total > 0 else 0.0
    out["unanimous"] = len(tally) == 1
    if len(valid) == 1:
        out.update(mode="single", final=top_id)
    elif len(ranked) > 1 and abs(ranked[1][1] - top_w) < 1e-9:
        out.update(mode="tie", final=default_id)
    elif out["unanimous"]:
        out.update(mode="unanimous", final=top_id)
    elif out["share"] >= min_share:
        out.update(mode="majority", final=top_id)
    else:
        out.update(mode="tie", final=default_id)
    return out


def run_votes(voters, ask):
    """ask(voter) -> vote dict. Voters on one host run one after the other (one request at a time per host), hosts run in parallel.
    -> votes in the order of `voters`. An exception of ask() becomes a dropped vote (kind script_default)."""
    by_host = {}
    for i, v in enumerate(voters):
        by_host.setdefault(host_of(v["url"]), []).append((i, v))
    results = [None] * len(voters)

    def one_host(items):
        for i, v in items:
            t0 = time.time()
            try:
                r = ask(v)
            except Exception as e:
                r = {"valid": False, "kind": "script_default", "reason": f"voter failed: {type(e).__name__}: {e}"[:200], "final": None, "pick": None}
            r.update(model=v["model"], url=v["url"], weight=v["weight"], seconds=round(time.time() - t0, 1))
            results[i] = r

    with ThreadPoolExecutor(max_workers=max(1, len(by_host))) as ex:
        list(ex.map(one_host, by_host.values()))
    return results


def summary(votes, comb):
    """The record block written into decisions.json: per-voter list and the agreement level."""
    return {"voters": [{"model": v["model"], "host": host_of(v["url"]), "weight": v["weight"], "valid": bool(v.get("valid")), "kind": v.get("kind"), "pick": v.get("pick"),
                        "reason": v.get("reason") if not v.get("valid") else "", "seconds": v.get("seconds"), "llm_rounds": v.get("rounds", 0)} for v in votes],
            "n_valid": comb["n_valid"], "n_dropped": comb["n_dropped"], "tally": comb["tally"], "agreement": comb["share"], "unanimous": comb["unanimous"], "mode": comb["mode"],
            "min_share": MIN_SHARE}


def choose(votes, default_id):
    """-> (provenance, final_id, reason, comb, winner_vote). Decides what the Decider records.
    0 valid: llm_rejected when a voter's answer was rejected, else script_default (every voter unreachable). 1 valid: that voter's own provenance (identical to the single-model path)."""
    comb = combine(votes, default_id)
    valid = [v for v in votes if v.get("valid")]
    if comb["mode"] == "none":
        rej = [v for v in votes if v.get("kind") == "llm_rejected"]
        why = "; ".join(f"{v['model']}: {v.get('reason')}" for v in votes)[:300]
        return ("llm_rejected" if rej else "script_default"), default_id, "no valid vote: " + why, comb, None
    if comb["mode"] == "single":
        v = valid[0]
        return v["kind"], v["final"], v.get("reason") or "", comb, v
    names = ", ".join(f"{v['model']}={v['final']}" for v in valid)
    if comb["mode"] == "tie":
        return "vote_tie_script_default", default_id, f"no clear majority (winner share {comb['share']} < {MIN_SHARE} or equal weights): {names}; the script default is used", comb, None
    prov = "vote_unanimous" if comb["mode"] == "unanimous" else "vote_majority"
    return prov, comb["final"], f"{len(valid)} valid votes, winner share {comb['share']}: {names}", comb, next(v for v in valid if v["final"] == comb["final"])
