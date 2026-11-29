"""Chain audit: do the actors react to each other, or does each one just answer the move? Zero AI calls.

For every pair "actor A does x in round r" -> "actor B does y in round r+1" (B != A), compare how often B does y in the
runs where A did x against the runs where A did not, inside the same model family and move (so a move that drives both
actors does not count as a link). Strata are pooled with a Mantel-Haenszel weighted risk difference. Every actor sees all
other actors' statements of the previous round (sim.py "What happened last round (public to you)"), so every pair is
plausible on visibility alone.

A pair is kept when both sides have 10+ runs, the pooled difference is 25+ points (counts and weights use only strata with runs on both sides), and at least 2 of the 3 families show
the same sign. Observation alone can be coincidence: the same filter is run on data with A's action shuffled inside each
stratum (fixed RNG), and the number that pass there is the false-signal count to compare against.

python chains.py  -> runs/chains-<time>.json (observed links, plus the forcing check where runs/ensemble-force*/ exists)
"""
import collections
import random
import time

import predict
import robust
import sim

FAM = {"Claude Haiku": ["ensemble", "ensemble-extra"],
       "Gemini": ["ensemble-gemini-3.8-flash", "ensemble-fixinc-gemini-3.8-flash", "ensemble-gemini-3.8-flash-extra", "ensemble-fixinc-gemini-3.8-flash-extra"],
       "DeepSeek": ["ensemble-deepseek-v4-flash", "ensemble-fixinc-deepseek-v4-flash", "ensemble-deepseek-v4-flash-extra", "ensemble-fixinc-deepseek-v4-flash-extra"]}
ACTORS = [a["id"] for a in sim.ACTORS]
MIN_N, MIN_DIFF, ROUNDS = 10, 0.25, (1, 2, 3)


def load():
    """[(family, move key, {(round, actor): action})], one per (family, move, seed); first folder wins."""
    out, seen = [], set()
    for f, folders in FAM.items():
        for d in folders:
            p = sim.RUNS / d
            for t in (robust.load_all(p) if p.exists() else []):
                k = (f, robust.key(t["move"]), t["seed"])
                if k in seen or not t.get("events"):
                    continue
                seen.add(k)
                out.append((f, k[1], {(r, a): predict.act(t, r, a) for r in ROUNDS for a in ACTORS}))
    return out


def mh(cells):
    """cells: [(a, n1, c, n0)] per stratum -> Mantel-Haenszel risk difference (None if no stratum has both sides)."""
    num = den = 0.0
    for a, n1, c, n0 in cells:
        if n1 and n0:
            w = n1 * n0 / (n1 + n0)
            num += w * (a / n1 - c / n0)
            den += w
    return num / den if den else None


def scan(runs, rng=None):
    """Test every (r, A, x) -> (r+1, B, y). With rng, A's actions are shuffled inside each stratum (the null check)."""
    by = collections.defaultdict(list)
    for f, m, acts in runs:
        by[(f, m)].append(acts)
    if rng:
        for k, rs in by.items():
            rs = [dict(a) for a in rs]
            for r in ROUNDS:
                for A in ACTORS:
                    col = [a[(r, A)] for a in rs]
                    rng.shuffle(col)
                    for a, v in zip(rs, col):
                        a[(r, A)] = v
            by[k] = rs
    xs = {(r, A, x) for rs in by.values() for acts in rs for (r, A), x in acts.items() if x and r < 3}
    ys = {(r, B, y) for rs in by.values() for acts in rs for (r, B), y in acts.items() if y and r > 1}
    tested, kept = 0, []
    for r, A, x in sorted(xs):
        for r2, B, y in sorted(ys):
            if r2 != r + 1 or B == A:
                continue
            cells, fam = [], collections.defaultdict(list)
            for (f, m), rs in by.items():
                w = [acts[(r2, B)] == y for acts in rs if acts[(r, A)] == x]
                wo = [acts[(r2, B)] == y for acts in rs if acts[(r, A)] != x]
                cell = (sum(w), len(w), sum(wo), len(wo))
                cells.append(cell)
                fam[f].append(cell)
            cells = [c for c in cells if c[1] and c[3]]  # only strata with runs on both sides carry evidence (and the counts shown)
            fam = {f: [c for c in cs if c[1] and c[3]] for f, cs in fam.items()}
            n1, n0 = sum(c[1] for c in cells), sum(c[3] for c in cells)
            if n1 < MIN_N or n0 < MIN_N:
                continue
            tested += 1
            d = mh(cells)
            fd = {f: mh(c) if c else None for f, c in fam.items()}
            if d is None or abs(d) < MIN_DIFF or sum(v is not None and v * d > 0 for v in fd.values()) < 2:
                continue
            kept.append({"if": {"round": r, "actor": A, "action": x}, "then": {"round": r2, "actor": B, "action": y},
                         "with": [sum(c[0] for c in cells), n1], "without": [sum(c[2] for c in cells), n0],
                         "mh_diff": round(d, 3), "by_family": {f: None if v is None else round(v, 3) for f, v in fd.items()}})
    kept.sort(key=lambda k: -abs(k["mh_diff"]))
    return tested, kept


# forcing check (robust.py --force): A's round-r action fixed one way or the other on the same seeds, everything else free,
# so a common cause in earlier rounds cannot explain a difference in B's next-round action
FORCED = [("sea_market", 2, "smooth_hiring", "hiring_bottleneck", "sales_org", ("comply_with_plan", "push_us_volume_discounts")),
          ("sales_org", 2, "comply_with_plan", "push_us_volume_discounts", "sea_market", ("hiring_bottleneck", "smooth_hiring"))]


def forced():
    out = []
    for A, r, x, x0, B, ys in FORCED:
        fam = {}
        for d in sorted(sim.RUNS.glob("ensemble-force*")):
            arm = {}
            for t in robust.load_all(d):
                f = t["move"].get("force")
                if f and f[0] == A and f[2] == r and f[1] in (x, x0) and t.get("events"):
                    arm.setdefault(f[1], {})[t["seed"]] = predict.act(t, r + 1, B)
            seeds = sorted(set(arm.get(x, {})) & set(arm.get(x0, {})))
            if seeds:
                fam[d.name.replace("ensemble-force-", "").replace("ensemble-force", "haiku")] = {
                    "seeds": len(seeds), **{f"{y} if {v}": sum(arm[v][s] == y for s in seeds) for y in ys for v in (x, x0)}}
        out.append({"force": {"actor": A, "round": r, "actions": [x, x0]}, "then": {"actor": B, "round": r + 1}, "by_family": fam})
    return out


def confirm(kept, fc):
    """Mark each observed link the forcing check covers: forced difference in B's action (A forced to x minus A forced to the
    other action, same seeds), pooled over families; confirmed if 25+ points with the observed sign and no family against it."""
    for k in kept:
        for c in fc:
            A, r, (x1, x2), B = c["force"]["actor"], c["force"]["round"], c["force"]["actions"], c["then"]["actor"]
            i, t = k["if"], k["then"]
            if (i["actor"], i["round"], t["actor"]) != (A, r, B) or i["action"] not in (x1, x2) or not c["by_family"]:
                continue
            x, x0, y = i["action"], x2 if i["action"] == x1 else x1, t["action"]
            per = {f: (v.get(f"{y} if {x}"), v.get(f"{y} if {x0}"), v["seeds"]) for f, v in c["by_family"].items()}
            if any(a is None for a, _, _ in per.values()):
                continue
            n = sum(v[2] for v in per.values())
            d = sum(a - b for a, b, _ in per.values()) / n
            k["forced"] = {"diff": round(d, 3), "seeds": n, "by_family": {f: f"{a} vs {b} of {m}" for f, (a, b, m) in per.items()},
                           "confirmed": abs(d) >= MIN_DIFF and (d > 0) == (k["mh_diff"] > 0)
                           and not any((a - b) * k["mh_diff"] < 0 for a, b, _ in per.values())}
    return kept


def build():
    runs = load()
    tested, kept = scan(runs)
    null = [len(scan(runs, random.Random(s))[1]) for s in range(5)]
    fc = forced()
    kept = confirm(kept, fc)
    return {"forced": fc, "made": time.strftime("%Y-%m-%dT%H:%M:%S"), "runs": len(runs), "pairs_tested": tested, "kept": kept,
            "null_kept_per_shuffle": null,
            "method": "A action in round r -> B action in round r+1, B != A; Mantel-Haenszel risk difference over family x move strata; "
                      f"kept if {MIN_N}+ runs each side, |diff| >= {MIN_DIFF}, same sign in 2+ of 3 families; null = same filter with A shuffled inside strata"}


def demo():
    assert abs(mh([(5, 10, 1, 10)]) - 0.4) < 1e-9
    assert mh([(1, 0, 1, 5)]) is None
    # a planted link survives, and shuffling A removes it
    rng = random.Random(3)
    runs = []
    for f in FAM:
        for s in range(30):
            x = "a" if s % 2 else "b"
            acts = {(r, a): "n" for r in ROUNDS for a in ACTORS}
            acts[(1, ACTORS[0])] = x
            acts[(2, ACTORS[1])] = "y" if x == "a" else "z"
            runs.append((f, "m", acts))
    fc = [{"force": {"actor": "x", "round": 1, "actions": ["a", "b"]}, "then": {"actor": "y", "round": 2},
           "by_family": {"F": {"seeds": 5, "c if a": 4, "c if b": 1}}}]
    k1 = confirm([{"if": {"actor": "x", "round": 1, "action": "b"}, "then": {"actor": "y", "round": 2, "action": "c"}, "mh_diff": -0.4}], fc)
    assert k1[0]["forced"]["confirmed"] and k1[0]["forced"]["diff"] == -0.6
    t, k = scan(runs)
    assert any(c["if"]["action"] == "a" and c["then"]["action"] == "y" for c in k)
    assert not any(c["if"]["actor"] == ACTORS[0] and c["then"]["actor"] == ACTORS[1] for c in scan(runs, rng)[1])


if __name__ == "__main__":
    demo()
    out = build()
    sim.save(out, f'chains-{time.strftime("%d%H%M%S")}.json')
    print("runs", out["runs"], "pairs tested", out["pairs_tested"], "kept", len(out["kept"]), "null kept per shuffle", out["null_kept_per_shuffle"])
    for c in out["forced"]:
        print("forced", c["force"], "->", c["then"], c["by_family"])
    for c in out["kept"][:15]:
        print(f'  r{c["if"]["round"]} {c["if"]["actor"]}={c["if"]["action"]} -> r{c["then"]["round"]} {c["then"]["actor"]}={c["then"]["action"]}: '
              f'{c["with"][0]}/{c["with"][1]} vs {c["without"][0]}/{c["without"][1]}, diff {c["mh_diff"]}, {c["by_family"]}', c.get("forced", ""))
