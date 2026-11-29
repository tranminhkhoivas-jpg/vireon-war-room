"""The cheapest test, made concrete: call the 7 customers who did not ask for protection. Zero AI calls.

Each model family's customer actors answer a December surcharge with protection for the four (move surcharge_protect-sea,
seeds 1-20, round 1, per order). Per family: share of the 7 other customers' orders that push back (anything but accept).
Ask the real 7 customers the same question; k of 7 push back. Treating orders as independent draws (binomial; a caveat,
answers in one run are correlated), Bayes with equal priors says how likely each family is to be the one that is right
about customers, and the move with the best posterior-weighted expected 12-month GM (tie.voi, with the rewrite) follows.

python custtest.py  -> runs/custtest-<time>.json: per k = 0..7, family odds and the move to pick
"""
import math
import statistics
import time

import sim
import tie

N = 7


def pushback_share(r):
    acts = [o["action"] for t in r.values() for e in t.get("events", [])
            if e.get("type") == "actor" and e.get("round") == 1 and e.get("id") == "other_customers"
            for o in (e.get("orders") or [{"action": e["action"]}])]
    return sum(a != "accept" for a in acts) / len(acts), len(acts)


def per_run_accepts(r):
    """Accept count among the 7 other customers' orders in round 1, one number per run."""
    return [sum(o["action"] == "accept" for o in e.get("orders") or []) for t in r.values() for e in t.get("events", [])
            if e.get("type") == "actor" and e.get("round") == 1 and e.get("id") == "other_customers"]


def posterior(k, ps):
    lik = {f: math.comb(N, k) * p ** k * (1 - p) ** (N - k) for f, p in ps.items()}
    z = sum(lik.values())
    return {f: v / z for f, v in lik.items()}


def pick(post, ev):
    moves = next(iter(ev.values())).keys()
    return max(moves, key=lambda m: sum(post[f] * ev[f][m] for f in post))


def build():
    ps, n = {}, {}
    for f, folders in tie.FAM.items():
        r = {k: t for k, t in tie.runs(folders).items() if k[0] == tie.SP}
        ps[f], n[f] = pushback_share(r)
    raw = dict(ps)
    ps = {f: min(max(p, 0.01), 0.99) for f, p in ps.items()}  # ponytail: clamp so one family never gets exactly zero odds
    ev = tie.voi()["with_rewrite"]["ev_by_family"]
    table = []
    for k in range(N + 1):
        post = posterior(k, ps)
        # closed-world odds (one family assumed right); fits_a_family flags when no family gives this answer a likelihood of 1% or more
        best = max(math.comb(N, k) * p ** k * (1 - p) ** (N - k) for p in ps.values())
        table.append({"pushbacks_of_7": k, "family_odds": {f: round(v, 2) for f, v in post.items()}, "pick": pick(post, ev), "fits_a_family": best >= 0.01})
    # robustness without the independence assumption: each run's 7 answers are one draw; likelihood of a accepts = share of runs
    # (per family, 20 seeds) with exactly a accepts, smoothed by 0.1 per count
    emp = {f: per_run_accepts({k: t for k, t in tie.runs(folders).items() if k[0] == tie.SP}) for f, folders in tie.FAM.items()}
    whole = []
    for a in range(N + 1):
        lik = {f: (c.count(a) + 0.1) / (len(c) + 0.1 * (N + 1)) for f, c in emp.items()}
        z = sum(lik.values())
        whole.append(pick({f: v / z for f, v in lik.items()}, ev))
    need_whole = min((a for a in range(N + 1) if all(x == tie.FIX for x in whole[a:])), default=None)
    fix = [r["pushbacks_of_7"] for r in table if r["pick"] == tie.FIX]
    need = N - max(fix) if fix else None  # fewest outright accepts among the 7 for which surcharge with protection plus rewrite is the pick
    return {"made": time.strftime("%Y-%m-%dT%H:%M:%S"), "accepts_needed_for_surcharge": need, "accepts_needed_runs_as_one_draw": need_whole, "accepts_per_run": {f: sorted(c) for f, c in emp.items()}, "pushback_share": {f: round(p, 3) for f, p in raw.items()},
            "orders_seen": n, "ev_by_family": ev, "table": table,
            "caveat": "orders treated as independent (binomial); round-1 answers of the 7 other customers under surcharge with protection; "
                      "equal prior on the three families; the rewind found every family overstates customer pushback"}


def demo():
    p = posterior(0, {"a": 0.1, "b": 0.9})
    assert p["a"] > 0.99
    assert pick({"a": 1.0, "b": 0.0}, {"a": {"x": 1, "y": 2}, "b": {"x": 9, "y": 0}}) == "y"
    assert math.isclose(sum(posterior(3, {"a": 0.2, "b": 0.5, "c": 0.7}).values()), 1)


if __name__ == "__main__":
    demo()
    out = build()
    sim.save(out, f'custtest-{time.strftime("%d%H%M%S")}.json')
    print("pushback share", out["pushback_share"], "orders", out["orders_seen"])
    for row in out["table"]:
        print(row)
