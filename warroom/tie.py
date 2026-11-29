"""Settle the price tie with more seeds. Zero AI calls.

Holding prices vs surcharge with protection, each with and without the December incentive rewrite, seeds 1-20, three model
families, paired by seed (the seed fixes the tariff world, so each pair shares its world). Seeds 1-5 come from the folders
the write-up cites, seeds 6-20 from the `-extra` folders (`robust.py --extra`).

Per family and tariff world: median paired difference in 12-month GM, pairs won, 90% bootstrap interval of the median
(2,000 resamples, fixed RNG seed). Per family: expected difference at the market's 27% deal odds (stratified bootstrap
of the per-world means) and the deal probability at which the sign flips.

python tie.py  -> runs/tie-<time>.json
"""
import collections
import random
import statistics
import time

import robust
import sim

DEAL, NODEAL = "tariff deal (duty back to 5%)", "no deal (duty stays 15%)"
P_DEAL = 0.27  # market odds of the revisit trigger (WRITEUP "What the proposal misses")
FAM = {"Claude Haiku": ["ensemble", "ensemble-extra"],
       "Gemini": ["ensemble-gemini-3.8-flash", "ensemble-fixinc-gemini-3.8-flash", "ensemble-fixinc-gemini-3.8-flash-extra"],
       "DeepSeek": ["ensemble-deepseek-v4-flash", "ensemble-fixinc-deepseek-v4-flash", "ensemble-fixinc-deepseek-v4-flash-extra"]}
HOLD, SP, FIX, HFIX = "hold-sea", "surcharge_protect-sea", "surcharge_protect-sea-fixinc", "hold-sea-fixinc"
B, CI = 2000, (0.05, 0.95)


def gm(t):
    return t["final"]["gm_effect_12m_eur"]


def runs(folders):
    """(move key, seed) -> run; first folder wins, so seeds 1-5 always come from the cited folders."""
    out = {}
    for d in folders:
        p = sim.RUNS / d
        for t in (robust.load_all(p) if p.exists() else []):
            k = (robust.key(t["move"]), t["seed"])
            if k[0] in (HOLD, SP, FIX, HFIX) and k not in out:
                out[k] = t
    return out


def q(xs, p):
    xs = sorted(xs)
    return xs[min(len(xs) - 1, max(0, round(p * (len(xs) - 1))))]


def compare(r, a, b, rng):
    seeds = sorted(s for (m, s) in r if m == a and (b, s) in r)
    by = collections.defaultdict(list)
    for s in seeds:
        w = DEAL if r[(a, s)]["final"]["duty_pct"] <= 5 else NODEAL
        by[w].append(gm(r[(a, s)]) - gm(r[(b, s)]))
    out = {"pairs": len(seeds), "won": sum(d > 0 for w in by for d in by[w]), "worlds": {}}
    for w, ds in by.items():
        meds = [statistics.median(rng.choices(ds, k=len(ds))) for _ in range(B)]
        out["worlds"][w] = {"pairs": len(ds), "won": sum(d > 0 for d in ds), "median_diff": round(statistics.median(ds)),
                            "ci90": [round(q(meds, CI[0])), round(q(meds, CI[1]))]}
    if len(by) == 2:
        ev = lambda p, d, n: p * statistics.mean(d) + (1 - p) * statistics.mean(n)
        evs = [ev(P_DEAL, rng.choices(by[DEAL], k=len(by[DEAL])), rng.choices(by[NODEAL], k=len(by[NODEAL]))) for _ in range(B)]
        out["ev_at_27"] = round(ev(P_DEAL, by[DEAL], by[NODEAL]))
        out["ev_ci90"] = [round(q(evs, CI[0])), round(q(evs, CI[1]))]
        md, mn = statistics.mean(by[DEAL]), statistics.mean(by[NODEAL])
        out["flip_deal_prob"] = round(mn / (mn - md), 2) if (md > 0) != (mn > 0) else None  # p where p*md + (1-p)*mn = 0
    return out


def ev_move(r, m):
    by = collections.defaultdict(list)
    for (k, s), t in r.items():
        if k == m:
            by[DEAL if t["final"]["duty_pct"] <= 5 else NODEAL].append(gm(t))
    return P_DEAL * statistics.mean(by[DEAL]) + (1 - P_DEAL) * statistics.mean(by[NODEAL]) if len(by) == 2 else None


def voi(moves=(HOLD, SP, FIX, HFIX)):
    """Value of knowing which model family is right about the actors (families equally likely): choose the move with the
    best average expected 12-month GM now, versus choosing the best move per family once you know. Mean over families of
    (best there - chosen there). Run separately for the price moves alone (HOLD, SP) and with the incentive rewrite."""
    out = {}
    for name, ms in (("price_only", moves[:2]), ("with_rewrite", moves)):
        ev = {f: {m: ev_move(runs(d), m) for m in ms} for f, d in FAM.items()}
        if any(v is None for e in ev.values() for v in e.values()):
            continue
        chosen = max(ms, key=lambda m: statistics.mean(ev[f][m] for f in ev))
        out[name] = {"chosen": chosen, "eur": round(statistics.mean(max(e.values()) - e[chosen] for e in ev.values())),
                     "best_per_family": {f: max(e, key=e.get) for f, e in ev.items()},
                     "ev_by_family": {f: {m: round(v) for m, v in e.items()} for f, e in ev.items()}}
    return out


MENU = (HOLD, "surcharge-sea", SP, "us_assembly-split")


def regret20(menu=MENU, rng=None, disc=None):
    """Minimax regret (as flip.regret) of the four menu moves on seeds 1-20: median 12-month GM per family x tariff world,
    regret = best median there minus own. Seeds 6-20 of the plain surcharge and US assembly come from ensemble-<family>-extra."""
    cells, n = {}, {}
    for f, folders in FAM.items():
        fs = folders + [x + "-extra" for x in folders[:1] if not x.endswith("extra") and f != "Claude Haiku"]
        r = {}
        for d in fs:
            p = sim.RUNS / d
            for t in (robust.load_all(p) if p.exists() else []):
                k = (robust.key(t["move"]), t["seed"])
                if k[0] in menu and k not in r:
                    r[k] = t
        for (m, s), t in r.items():
            w = DEAL if t["final"]["duty_pct"] <= 5 else NODEAL
            cells.setdefault((f, w), {}).setdefault(m, []).append(gm_at(t, disc) if disc is not None else gm(t))
        n[f] = {m: sum(k[0] == m for k in r) for m in menu}
    worst = {}
    for k, by in cells.items():
        med = {m: statistics.median(rng.choices(v, k=len(v)) if rng else v) for m, v in by.items()}  # rng: resample seeds within the cell
        top = max(med.values())
        for m, v in med.items():
            if top - v >= worst.get(m, (-1,))[0]:
                worst[m] = (top - v, list(k))
    return {"runs_per_family": n, "worst_regret": {m: {"eur": round(r), "worst_in": k} for m, (r, k) in sorted(worst.items(), key=lambda x: x[1][0])}}


def us_flip20():
    """With no tariff deal, the US final-assembly setup cost below which US assembly beats holding prices (median 12-month
    GM, seeds 1-20 per family; flip.flip_k scales the 'US final-assembly setup' line, assumed EUR 600k, on a 0.05 grid)."""
    import flip
    out = {}
    for f, folders in FAM.items():
        r = {}
        for d in folders + [x + "-extra" for x in folders[:1] if not x.endswith("extra") and f != "Claude Haiku"]:
            p = sim.RUNS / d
            for t in (robust.load_all(p) if p.exists() else []):
                k = (robust.key(t["move"]), t["seed"])
                if k[0] in (HOLD, "us_assembly-split") and t["final"]["duty_pct"] > 5 and k not in r:
                    r[k] = t
        A, B = [t for (m, _), t in r.items() if m != HOLD], [t for (m, _), t in r.items() if m == HOLD]
        k = flip.flip_k(A, B, "US final-assembly setup") if A and B else None
        out[f] = {"runs": [len(A), len(B)], "setup_below_eur": round(k * 600_000) if k is not None else None}
    return out


def regret_boot(menu=MENU + (FIX, HFIX), b=500):
    """How often each move has the smallest worst regret when seeds are resampled within each family x tariff-world cell
    (b draws, fixed RNG seed). Idea from viran's cross-attack check."""
    rng, wins = random.Random(11), collections.Counter()
    for _ in range(b):
        wins[next(iter(regret20(menu, rng)["worst_regret"]))] += 1
    return {"draws": b, "smallest_worst_regret_share": {m: round(n / b, 2) for m, n in wins.most_common()}}


DISC = "Sales discounts to book US volume"  # sim.py: EUR 150k per round the sales force discounts (assumption)


def disc_cost(t):
    return -sum(v for l, v in t["final"]["gm_breakdown"] if l.startswith(DISC))


def gm_at(t, per_round):
    """12-month GM with the sales-discount cost set to per_round EUR per round of discounting instead of the assumed 150k.
    The discounts book no US volume in the world model (us_win_factor is reported, never priced), so this is one-sided."""
    return gm(t) + disc_cost(t) * (1 - per_round / 150_000)


def rewrite_breakeven(grid=range(0, 300_001, 5_000)):
    """Per family, for the rewrite with the surcharge (FIX vs SP) and with prices held (HFIX vs HOLD), paired by seed: runs where
    the sales force discounts before/after, wins and median gain at a discount cost of 0 / 50k / 150k per round, and the
    break-even per round (smallest cost on the grid where the median paired gain is >= 0)."""
    out = {}
    for name, a, b in (("with_surcharge", FIX, SP), ("prices_held", HFIX, HOLD)):
        res, allp = {}, []
        for f, folders in FAM.items():
            r = runs(folders)
            ps = [(r[(a, s)], r[(b, s)]) for (m, s) in sorted(r) if m == a and (b, s) in r]
            allp += ps
            med = lambda c: statistics.median(gm_at(x, c) - gm_at(y, c) for x, y in ps)
            res[f] = {"pairs": len(ps), "discount_runs_before": sum(disc_cost(y) > 0 for _, y in ps), "discount_runs_after": sum(disc_cost(x) > 0 for x, _ in ps),
                      "won": {c: sum(gm_at(x, c) > gm_at(y, c) for x, y in ps) for c in (0, 50_000, 150_000)},
                      "median_gain": {c: round(med(c)) for c in (0, 50_000, 150_000)},
                      "breakeven_per_round": next((c for c in grid if med(c) >= 0), None)}
        res["all"] = {"pairs": len(allp), "discount_runs_before": sum(disc_cost(y) > 0 for _, y in allp), "discount_runs_after": sum(disc_cost(x) > 0 for x, _ in allp),
                      "won": {c: sum(gm_at(x, c) > gm_at(y, c) for x, y in allp) for c in (0, 50_000, 150_000)}}
        out[name] = res
    out["regret_at"] = {c: {m: v["eur"] for m, v in regret20(MENU + (FIX, HFIX), disc=c)["worst_regret"].items()} for c in (0, 50_000)}
    return out


BOOT_AT = (0, 25_000, 50_000, 100_000, 150_000)


def pick_by_disc(grid=range(0, 300_001, 25_000), b=300):
    """Which move has the smallest worst regret (six-move race) at each assumed cost of a round of sales discounting:
    tells whether fetching the real cost can change the pick or only the size of the rewrite gain."""
    out = {}
    for c in grid:
        w = list(regret20(MENU + (FIX, HFIX), disc=c)["worst_regret"].items())
        out[c] = {"pick": w[0][0], "eur": w[0][1]["eur"], "runner_up": w[1][0], "runner_up_eur": w[1][1]["eur"]}
        if c in BOOT_AT:  # resample seeds within cells (as regret_boot): how often each move has the smallest worst regret at this cost
            rng, wins = random.Random(11), collections.Counter()
            for _ in range(b):
                wins[next(iter(regret20(MENU + (FIX, HFIX), rng, disc=c)["worst_regret"]))] += 1
            out[c]["resample_share"] = {m: round(n / b, 2) for m, n in wins.most_common()}
    return out


def build():
    rng = random.Random(7)
    fams = {}
    for f, folders in FAM.items():
        r = runs(folders)
        fams[f] = {"seeds": sorted({s for (_, s) in r}), "protect_vs_hold": compare(r, SP, HOLD, rng),
                   "rewrite_vs_hold": compare(r, FIX, HOLD, rng), "rewrite_vs_protect": compare(r, FIX, SP, rng),
                   "hold_rewrite_vs_hold": compare(r, HFIX, HOLD, rng), "hold_rewrite_vs_rewrite": compare(r, HFIX, FIX, rng)}
    return {"made": time.strftime("%Y-%m-%dT%H:%M:%S"), "p_deal": P_DEAL, "bootstrap": B, "families": fams, "value_of_knowing": voi(), "regret20": regret20(), "regret20_with_rewrite": regret20(MENU + (FIX, HFIX)), "us_setup_flip20": us_flip20(), "regret_boot": regret_boot(), "rewrite_breakeven": rewrite_breakeven(), "pick_by_discount_cost": pick_by_disc(),
            "method": "paired by seed (seed fixes the tariff world); difference = first move minus second, 12-month GM"}


def demo():
    rng = random.Random(1)
    mk = lambda m, s, g, d: ((m, s), {"final": {"gm_effect_12m_eur": g, "duty_pct": d}})
    r = dict([mk(SP, 1, 10, 5), mk(HOLD, 1, 0, 5), mk(SP, 2, -30, 15), mk(HOLD, 2, 0, 15)])
    c = compare(r, SP, HOLD, rng)
    assert c["pairs"] == 2 and c["won"] == 1 and c["ev_at_27"] == round(0.27 * 10 - 0.73 * 30)
    assert c["flip_deal_prob"] == 0.75  # 0.75*10 - 0.25*30 = 0


if __name__ == "__main__":
    demo()
    out = build()
    sim.save(out, f'tie-{time.strftime("%d%H%M%S")}.json')
    print("value of knowing which family is right:", {k: (v["chosen"], v["eur"], v["best_per_family"]) for k, v in out["value_of_knowing"].items()})
    for f, x in out["families"].items():
        print(f, len(x["seeds"]), "seeds")
        for k in ("protect_vs_hold", "rewrite_vs_hold", "rewrite_vs_protect", "hold_rewrite_vs_hold", "hold_rewrite_vs_rewrite"):
            c = x[k]
            print("  ", k, f'{c["won"]}/{c["pairs"]} won', "EV@27", c.get("ev_at_27"), c.get("ev_ci90"), "flip p", c.get("flip_deal_prob"),
                  {w[:9]: (v["pairs"], v["median_diff"], v["ci90"]) for w, v in c["worlds"].items()})
