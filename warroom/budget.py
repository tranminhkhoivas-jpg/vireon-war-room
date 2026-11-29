"""The budget half of the decision: where the EUR 6M goes, prices held. Zero AI calls.

Hold prices with the budget split (EUR 3M SEA / 3M US) or all in the US, each paired by seed with hold prices + all SEA
(seeds 1-20, three model families; the rewrite variant hold-split-fixinc is paired with hold-sea-fixinc). Per pair: what
the actors do differently, and the 12-month GM difference.

The world model gives money moved to the US no return (world.py sets us_spend_m and never reads it) and gives SEA sellers
no 2027 bookings inside the 12-month window, so the GM difference is NOT a return comparison. It is the margin cost or gain
of the actors' answers alone. The break-even says how much 12-month margin each extra SEA seller must bring for all-SEA to
match the alternative, using only the runs; no return on the EUR 6M is invented.

python budget.py  -> runs/budget-<time>.json (needs runs/ensemble-budget[-<family>]/ from robust.py --budget --fixinc --seeds 20)
"""
import statistics
import time

import predict
import robust
import sim
import tie

BFAM = {"Claude Haiku": "ensemble-budget", "Gemini": "ensemble-budget-gemini-3.8-flash", "DeepSeek": "ensemble-budget-deepseek-v4-flash"}
PAIRS = [("hold-split", "hold-sea"), ("hold-us", "hold-sea"), ("hold-split-fixinc", "hold-sea-fixinc")]


def reactions(t):
    """What the actors did: sales discounts in December, Harbor Ridge goes local by February, SEA hires, any cancellation."""
    return {"sales_discount_dec": predict.act(t, 1, "sales_org") == "push_us_volume_discounts",
            "harbor_local_by_feb": "shift_to_local_brands" in (predict.act(t, 1, "harbor_ridge"), predict.act(t, 2, "harbor_ridge")),
            "sea_hires": t["final"]["sea_hires_made"], "cancelled": t["final"]["orders_cancelled_eur"] > 0, "gm": tie.gm(t),
            # Vireon's own player may move the budget mid-run (sim.py shift_budget, EUR 250k sunk cost): planned hires at the end differ from the start
            "switch_cost": -sum(v for k, v in t["final"].get("gm_breakdown", []) if k.startswith("Budget switch")),
            "switched": int(str(t["final"].get("sea_hires", "0/0")).split("/")[1]) != {"sea": 12, "split": 6, "us": 0}[t["move"]["spearhead"]]}


def summarise(ra, rb):
    n = len(ra)
    share = lambda rs, k: sum(r[k] for r in rs)
    d = [a["gm"] - b["gm"] for a, b in zip(ra, rb)]
    dh = [b["sea_hires"] - a["sea_hires"] for a, b in zip(ra, rb)]  # extra SEA sellers all-SEA hires over the alternative
    out = {"pairs": n, "alt_better": sum(x > 0 for x in d), "median_gm_diff": round(statistics.median(d)),
           **{k: [share(ra, k), share(rb, k)] for k in ("sales_discount_dec", "harbor_local_by_feb", "cancelled", "switched")},
           "sea_hires_median": [statistics.median(r["sea_hires"] for r in ra), statistics.median(r["sea_hires"] for r in rb)]}
    extra = statistics.median(dh)
    # break-even: margin each extra SEA seller must bring in 12 months for all-SEA to match the alternative (alternative ahead only)
    # the same difference with the assumed EUR 250k sunk cost of moving the budget mid-run taken out of both sides
    out["median_gm_diff_ex_switch"] = round(statistics.median((a["gm"] + a.get("switch_cost", 0)) - (b["gm"] + b.get("switch_cost", 0)) for a, b in zip(ra, rb)))
    out["breakeven_eur_per_extra_seller"] = round(out["median_gm_diff"] / extra) if extra > 0 and out["median_gm_diff"] > 0 else None
    return out


def build():
    res = {}
    for f, bdir in BFAM.items():
        base = tie.runs(tie.FAM[f])  # (move key, seed) -> run; hold-sea / hold-sea-fixinc seeds 1-20
        p = sim.RUNS / bdir
        alt = {(robust.key(t["move"]), t["seed"]): t for t in (robust.load_all(p) if p.exists() else [])}
        res[f] = {}
        for a, b in PAIRS:
            seeds = sorted(s for (m, s) in alt if m == a and (b, s) in base and alt[(m, s)].get("events"))
            if seeds:
                res[f][f"{a} vs {b}"] = summarise([reactions(alt[(a, s)]) for s in seeds], [reactions(base[(b, s)]) for s in seeds])
    # why the leadership leaves all-SEA (robust.py --switch, Claude Haiku): same seeds, leadership also shown an SEA pipeline (-pipe) or the switch cost (-cost)
    sw, p = {}, sim.RUNS / "ensemble-switch"
    base = tie.runs(tie.FAM["Claude Haiku"])
    alt = {(robust.key(t["move"]), t["seed"]): t for t in (robust.load_all(p) if p.exists() else [])}
    for v in ("hold-sea-pipe", "hold-sea-cost"):
        seeds = sorted(s_ for (m, s_) in alt if m == v and ("hold-sea", s_) in base)
        if seeds:
            sw[v] = {"pairs": len(seeds), "switched": [sum(reactions(alt[(v, x)])["switched"] for x in seeds), sum(reactions(base[("hold-sea", x)])["switched"] for x in seeds)]}
    res_sw = sw
    return {"made": time.strftime("%Y-%m-%dT%H:%M:%S"), "families": res, "switch_test": res_sw,
            "caveat": "no return on the EUR 6M in either market: world.py gives US spend no effect and SEA sellers no bookings inside 12 months; "
                      "GM differences are the actors' answers only",
            "method": "paired by seed (seed fixes the tariff world); counts are [alternative, all-SEA]; gm diff = alternative minus all-SEA"}


def demo():
    mk = lambda gm, h, sd: {"sales_discount_dec": sd, "harbor_local_by_feb": False, "sea_hires": h, "cancelled": False, "gm": gm, "switched": False}
    s = summarise([mk(100, 6, True), mk(300, 6, False)], [mk(0, 12, True), mk(0, 12, True)])
    assert s["alt_better"] == 2 and s["median_gm_diff"] == 200 and s["sales_discount_dec"] == [1, 2] and s["breakeven_eur_per_extra_seller"] == 33
    assert summarise([mk(-5, 6, True)], [mk(0, 12, True)])["breakeven_eur_per_extra_seller"] is None


if __name__ == "__main__":
    demo()
    out = build()
    sim.save(out, f'budget-{time.strftime("%d%H%M%S")}.json')
    for f, x in out["families"].items():
        for k, v in x.items():
            print(f, k, v)
