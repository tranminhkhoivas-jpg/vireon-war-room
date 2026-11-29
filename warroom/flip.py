"""Decision-flip finder: what would have to be true for the ranking of moves to change? Zero AI calls.

Most of the gap between moves is labelled assumption costs (sales discounts, temps, budget switch, US setup...). Those
lines are additive in each run's `gm_breakdown` and actors never see them, so scaling one line by k is exact without
re-running. For each pair of moves and each tariff world we find the scale k at which the median 12-month GM effect of
the two moves is equal, and the probability of a tariff deal at which the expected-value ranking flips.

python flip.py   -> runs/flip-<time>.json (read by the UI section 5 and the brief)
"""
import collections
import json
import statistics
import time

import robust
import sim

DEAL, NODEAL = "tariff deal (duty back to 5%)", "no deal (duty stays 15%)"
# assumption name -> substring of the gm_breakdown label
ASSUME = {"US sales discounts (EUR 150k/round)": "Sales discounts", "Brno temp fitters (EUR 60k/batch)": "Temporary fitters",
          "Budget switch sunk cost (EUR 250k)": "Budget switch", "US assembly setup (EUR 600k)": "US final-assembly setup",
          "Customs review cost (EUR 40k)": "Customs valuation", "Waiver filing (EUR 15k)": "Waiver"}
KMAX = 4.0


def line(t, sub):
    return sum(v for l, v in t["final"]["gm_breakdown"] if sub in l)


def med(ts, sub=None, k=1.0):
    return statistics.median(t["final"]["gm_effect_12m_eur"] + (k - 1) * (line(t, sub) if sub else 0) for t in ts)


def flip_k(a, b, sub):
    """Smallest k in [0, KMAX] where the sign of median(a) - median(b) differs from k=1, or None."""
    d = lambda k: med(a, sub, k) - med(b, sub, k)
    base = d(1.0)
    grid = [i / 20 for i in range(int(KMAX * 20) + 1)]
    hits = [k for k in grid if (d(k) > 0) != (base > 0) and d(k) != 0]
    return min(hits, key=lambda k: abs(k - 1)) if hits else None


def build(traces):
    by = collections.defaultdict(lambda: collections.defaultdict(list))
    for t in traces:
        if t["move"].get("incentives") == "fixed":
            continue
        by[robust.key(t["move"])][DEAL if t["final"]["duty_pct"] <= 5 else NODEAL].append(t)
    moves = sorted(by)
    pairs = []
    for i, a in enumerate(moves):
        for b in moves[i + 1:]:
            row = {"a": a, "b": b, "worlds": {}}
            for w in (DEAL, NODEAL):
                A, B = by[a][w], by[b][w]
                if not A or not B:
                    continue
                gap = med(A) - med(B)
                flips = []
                for name, sub in ASSUME.items():
                    k = flip_k(A, B, sub)
                    if k is not None:
                        flips.append({"assumption": name, "scale": k})
                row["worlds"][w] = {"runs": [len(A), len(B)], "leader": a if gap > 0 else b, "gap_eur": round(abs(gap)),
                                    "flips": sorted(flips, key=lambda f: abs(f["scale"] - 1))}
            # expected value over worlds: p*deal + (1-p)*no deal; find p where the leader changes
            if len(row["worlds"]) == 2:
                ev = lambda p, m: p * med(by[m][DEAL]) + (1 - p) * med(by[m][NODEAL])
                diff = [(p / 100, ev(p / 100, a) - ev(p / 100, b)) for p in range(101)]
                cross = [p for (p, x), (_, y) in zip(diff, diff[1:]) if (x > 0) != (y > 0)]
                row["deal_prob_flip"] = cross[0] if cross else None
                row["leader_if_no_deal_certain"] = a if diff[0][1] > 0 else b
            pairs.append(row)
    return {"made": time.strftime("%Y-%m-%dT%H:%M:%S"), "moves": moves, "pairs": pairs, "kmax": KMAX,
            "method": "scale one labelled assumption cost line in every run of both moves; median per tariff world"}


def counterfactual(traces):
    """Paired split of the incentive counterfactual: same move, same seed, plan rewritten vs not. Per gm_breakdown line,
    the median change, so the gain from labelled assumptions is shown apart from the modelled lines."""
    base = {(robust.key(t["move"]), t["seed"]): t for t in traces if t["move"].get("incentives") != "fixed"}
    by = collections.defaultdict(list)
    for t in traces:
        if t["move"].get("incentives") == "fixed":
            b = base.get((robust.key(t["move"]).replace("-fixinc", ""), t["seed"]))
            if b:
                by[robust.key(b["move"])].append((b, t))
    out = []
    for m, prs in sorted(by.items()):
        labels = sorted({l for b, t in prs for l, _ in b["final"]["gm_breakdown"] + t["final"]["gm_breakdown"]})
        lines = [{"line": l, "assumption": "assumption" in l, "median_change": statistics.median(line(t, l) - line(b, l) for b, t in prs)}
                 for l in labels]
        total = [t["final"]["gm_effect_12m_eur"] - b["final"]["gm_effect_12m_eur"] for b, t in prs]
        out.append({"move": m, "pairs": len(prs), "better_in": sum(x > 0 for x in total), "median_total_change": statistics.median(total),
                    "median_hires": [statistics.median(b["final"]["sea_hires_made"] for b, t in prs),
                                     statistics.median(t["final"]["sea_hires_made"] for b, t in prs)],
                    "lines": sorted([x for x in lines if x["median_change"]], key=lambda x: -abs(x["median_change"]))})
    return out


def regret(xmodels):
    """Minimax regret across actor models and tariff worlds, from the saved cross-model files (same as UI section 5).
    Regret of a move in one (model, world) = best median GM there minus its own. Returns moves sorted by worst regret."""
    cells = collections.defaultdict(dict)  # (model, world) -> move -> gm
    for j, x in enumerate(xmodels):
        for c in x["cross_model"]:
            for w, (base, other) in c["gm_median_by_world"].items():
                if j == 0 and base is not None:
                    cells[("anthropic/claude-haiku-5.5", w)][c["move"]] = base
                if other is not None:
                    cells[(x["actor_model"], w)][c["move"]] = other
    worst = {}
    for k, gm in cells.items():
        top = max(gm.values())
        for m, v in gm.items():
            if top - v >= worst.get(m, (-1,))[0]:
                worst[m] = (top - v, k)
    return [{"move": m, "worst_regret_eur": round(r), "worst_in": list(k)} for m, (r, k) in sorted(worst.items(), key=lambda x: x[1][0])]


def demo():
    # self-check on synthetic traces: a leads by 100 in median; a carries a 200 line, so k=1.5 ties, flip found just past it
    mk = lambda m, gm, ln: {"move": {"tariff": m, "spearhead": "sea"}, "final": {"duty_pct": 5, "gm_effect_12m_eur": gm,
                                                                                    "gm_breakdown": [["Sales discounts x", ln]]}}
    out = build([mk("a", -100, -200), mk("b", -200, 0)])
    f = out["pairs"][0]["worlds"][DEAL]
    assert f["leader"] == "a-sea" and f["flips"][0]["scale"] == 1.55, f
    r = regret([{"actor_model": "x", "cross_model": [{"move": "a", "gm_median_by_world": {"w": [0, -300]}},
                                                     {"move": "b", "gm_median_by_world": {"w": [-100, 0]}}]}])
    assert [x["move"] for x in r] == ["b", "a"] and r[0]["worst_regret_eur"] == 100, r


if __name__ == "__main__":
    demo()
    allt = robust.load_all()
    res = build(allt)
    res["counterfactual"] = counterfactual(allt)
    name = f'flip-{time.strftime("%d%H%M%S")}.json'
    sim.save(res, name)
    for p in res["pairs"]:
        for w, x in p["worlds"].items():
            print(p["a"], "vs", p["b"], "|", w[:8], "leader", x["leader"], "by", x["gap_eur"], "| flips:",
                  "; ".join(f'{f["assumption"]} x{f["scale"]}' for f in x["flips"][:3]) or "none in x0-x4")
        print("   deal-prob flip:", p.get("deal_prob_flip"))
    for c in res["counterfactual"]:
        print("fixinc", c["move"], c["pairs"], "pairs, better in", c["better_in"], "median", round(c["median_total_change"]), "hires", c["median_hires"],
              "|", "; ".join(f'{x["line"][:30]} {round(x["median_change"])}' for x in c["lines"][:4]))
    print("saved", name)
