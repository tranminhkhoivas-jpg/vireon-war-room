"""Predict first, then reveal. Zero AI calls.

Before a run, the room answers a few questions built from the actors' own action menus. After it, the UI compares the
answers with what the actor did in this run and how often it did so across every saved run and model family.
python predict.py hold-sea   -> prints the questions with frequencies (the UI gets the same via /api/predict)
"""
import collections
import json
import sys

import sim

ROUND = {1: "December", 2: "January-February", 3: "March-April"}
# (round, actor id, question); customer actors answer per order, so a run counts its most severe order reaction
QUESTIONS = [(1, "sales_org", "What does our own sales organisation do in December?"),
             (2, "harbor_ridge", "What does Harbor Ridge, our US distributor, do in January-February?"),
             (1, "sea_market", "How does the Southeast Asia hiring market answer in December?"),
             (1, "protect_customers", "What do the 4 customers who asked for price protection do with their open orders in December?"),
             (2, "us_regulators", "What do US regulators and public funders do in January-February?")]
SEVERITY = ["cancel", "delay", "ask_protection", "tie_service", "accept"]
MENU = {a["id"]: a["actions"] for a in sim.ACTORS}


def act(trace, rnd, actor):
    """The actor's action in that round of one run (most severe across orders for per-order actors), or None."""
    acts = [e["action"] for e in trace["events"] if e.get("type") == "actor" and e.get("round") == rnd
            and e.get("id", "").split(":")[0] == actor]
    if not acts:
        return None
    return min(acts, key=lambda a: SEVERITY.index(a) if a in SEVERITY else len(SEVERITY))


def families():
    """Saved runs per actor model: Haiku base ensemble plus every cross-model ensemble folder."""
    out = {"Claude Haiku": sim.RUNS / "ensemble"}
    for d in sorted(sim.RUNS.glob("ensemble-*")):
        if d.is_dir() and not any(x in d.name for x in ("fixinc", "employees", "shock", "force", "holdout", "strengthened")):  # test batches, not families
            out[d.name.replace("ensemble-", "")] = d
    return out


def questions(move):
    runs = {fam: [json.loads(p.read_text(encoding="utf-8")) for p in sorted(d.glob(f"{move}-s*.json"))]
            for fam, d in families().items()}
    out = []
    for rnd, actor, q in QUESTIONS:
        freq = {fam: dict(collections.Counter(a for a in (act(t, rnd, actor) for t in ts) if a)) for fam, ts in runs.items()}
        out.append({"key": f"{rnd}:{actor}", "round": rnd, "actor": actor, "question": q,
                    "options": [{"id": k, "label": v} for k, v in MENU[actor].items()],
                    "freq": {f: v for f, v in freq.items() if v}})
    return out


def demo():
    t = {"events": [{"type": "actor", "round": 1, "id": "protect_customers:US-1", "action": "accept"},
                    {"type": "actor", "round": 1, "id": "protect_customers:US-2", "action": "cancel"},
                    {"type": "actor", "round": 2, "id": "sales_org", "action": "comply_with_plan"}]}
    assert act(t, 1, "protect_customers") == "cancel" and act(t, 2, "sales_org") == "comply_with_plan" and act(t, 3, "sales_org") is None


if __name__ == "__main__":
    demo()
    for x in questions(sys.argv[1] if len(sys.argv) > 1 else "hold-sea"):
        print(x["question"])
        for fam, f in x["freq"].items():
            print("   ", fam, f)
