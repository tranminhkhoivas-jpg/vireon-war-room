"""Ensemble: play each move with several seeds and keep only what holds up.

A single run is one story. Seeds change the surprises (RNG) and the actors' sampling, so a reaction that shows up in
most seeds is a robust response to the move; one that shows up once is noise. Numbers are spread (min / median / max).

python robust.py --seeds 5            -> runs/ensemble/<move>-s<seed>.json + runs/ensemble-<time>.json
python robust.py --aggregate-only     -> rebuild the summary from runs already in runs/ensemble/
"""
import argparse
import collections
import concurrent.futures as cf
import json
import statistics
import time

import sim

MOVES = [{"tariff": "hold", "spearhead": "sea"}, {"tariff": "surcharge", "spearhead": "sea"},
         {"tariff": "surcharge_protect", "spearhead": "sea"}, {"tariff": "us_assembly", "spearhead": "split"}]
# The move the room walks out with: best-regret move + December incentive fix + the brief's untested ideas committed up front.
# ponytail: no SEA budget tranche rule; add one to sim if the strengthened move still shows hiring shortfalls.
STRONG = {"tariff": "surcharge_protect", "spearhead": "sea", "incentives": "fixed", "precommit": ["temp_hire", "apply_waiver"]}
DIR = sim.RUNS / "ensemble"
ROBUST = 0.6  # share of seeds a reaction needs to count as robust
NUMS = ["open_orders_margin_pct", "orders_cancelled_eur", "service_lost_eur", "late_orders", "sea_hires_made", "gm_effect_12m_eur"]


def key(m):
    return f'{m["tariff"]}-{m["spearhead"]}' + ("-fixinc" if m.get("incentives") == "fixed" else "") + ("-pre" if m.get("precommit") else "") + (f'-F{m["force"][0]}.{m["force"][1]}.r{m["force"][2]}' if m.get("force") else "") + ("-pipe" if m.get("pipeline") else "") + ("-cost" if m.get("costshown") else "")


def one(move, seed):
    tr = sim.run({**move, "surcharge_pct": 10}, seed=seed, emit=lambda e: None)
    sim.save(tr, f"{DIR.name}/{key(move)}-s{seed}.json")
    return key(move), seed


def _num(v):
    return len(v) if isinstance(v, list) else v


def aggregate(traces):
    out = []
    by = collections.defaultdict(list)
    for t in traces:
        by[key(t["move"])].append(t)
    def spread_of(ts):
        out = {}
        for f in NUMS:
            vals = sorted(_num(t["final"].get(f)) for t in ts if t["final"].get(f) is not None)
            if vals:
                out[f] = {"min": vals[0], "median": statistics.median(vals), "max": vals[-1]}
        return out

    for k, ts in by.items():
        n = len(ts)
        spread = spread_of(ts)
        # The seeded tariff deal splits outcomes into two worlds; medians across both would describe neither.
        worlds = {}
        for name, grp in (("tariff deal (duty back to 5%)", [t for t in ts if t["final"]["duty_pct"] <= 5]),
                          ("no deal (duty stays 15%)", [t for t in ts if t["final"]["duty_pct"] > 5])):
            if grp:
                worlds[name] = {"runs": len(grp), "seeds": sorted(t["seed"] for t in grp), "spread": spread_of(grp)}
        reactions = []
        for ri, label in enumerate(r["label"] for r in ts[0]["rounds"]):
            cnt = collections.Counter()
            for t in ts:
                if ri >= len(t["rounds"]):
                    continue
                for aid, d in t["rounds"][ri]["actors"].items():
                    cnt[(aid, d.get("action"))] += 1
                    for o in d.get("orders") or []:
                        if isinstance(o, dict):
                            cnt[(f'{aid}:{o.get("order")}', o.get("action"))] += 1
            for (aid, act), c in cnt.items():
                reactions.append({"round": label, "actor": aid, "action": act, "seeds": c, "of": n,
                                  "robust": c / n >= ROBUST})
        flags = collections.Counter(f for t in ts for f in set(t["rounds"][-1]["flags"] if t["rounds"] else []))
        out.append({"move": k, "move_text": ts[0]["move_text"], "runs": n, "seeds": sorted(t["seed"] for t in ts),
                    "spread": spread, "worlds": worlds, "reactions": sorted(reactions, key=lambda x: (x["round"], -x["seeds"])),
                    "flags": [{"flag": f, "seeds": c, "of": n} for f, c in flags.most_common()]})
    return out


def load_all(d=None):
    return [json.loads(p.read_text(encoding="utf-8")) for p in sorted((d or DIR).glob("*.json"))]


def holdout(base, fresh):
    """Per tariff world: median 12-month GM per move on the base seeds and on the fresh seeds, and each side's ranking."""
    out = {}
    for side, ms in (("base", base), ("fresh", fresh)):
        for m in ms:
            for w, d in (m.get("worlds") or {}).items():
                g = d["spread"].get("gm_effect_12m_eur")
                if g:
                    out.setdefault(w, {}).setdefault(side, {})[m["move"]] = {"median": g["median"], "runs": d.get("runs")}
    for w, d in out.items():
        for side in ("base", "fresh"):
            if side in d:
                d[side + "_ranking"] = sorted(d[side], key=lambda k: -d[side][k]["median"])
        d["same_top"] = bool(d.get("base_ranking") and d.get("fresh_ranking") and d["base_ranking"][0] == d["fresh_ranking"][0])
        d["same_order"] = d.get("base_ranking") == d.get("fresh_ranking")
    return out


def paired(strong, base):
    """Strengthened move vs each base move, same seed: GM, cancellations, SEA hires, service lost; better-in counts by GM."""
    by = {(key(t["move"]), t["seed"]): t["final"] for t in base}
    out = {}
    for t in strong:
        for (k, sd), f in by.items():
            if sd != t["seed"]:
                continue
            d = out.setdefault(k, {"pairs": [], "better_gm": 0})
            g = t["final"]
            d["pairs"].append({"seed": sd, "duty_pct": g["duty_pct"], **{n: [_num(f.get(n)), _num(g.get(n))] for n in NUMS}})
            d["better_gm"] += g["gm_effect_12m_eur"] > f["gm_effect_12m_eur"]
    for d in out.values():
        d["n"] = len(d["pairs"])
        d["median_gm_gain"] = statistics.median(p["gm_effect_12m_eur"][1] - p["gm_effect_12m_eur"][0] for p in d["pairs"])
    return out


def cross_model(base, other):
    """Per move: robust reactions (actor-level, not per order) under the base actor model vs another model family."""
    rob = lambda m: {(r["round"], r["actor"], r["action"]) for r in m["reactions"] if r["robust"] and ":" not in r["actor"]}
    b = {m["move"]: m for m in base}
    out = []
    for m in other:
        if m["move"] not in b:
            continue
        x, y = rob(b[m["move"]]), rob(m)
        gm = lambda mm, w: mm["worlds"].get(w, {}).get("spread", {}).get("gm_effect_12m_eur", {}).get("median")
        out.append({"move": m["move"], "base_robust": len(x), "other_robust": len(y), "shared": len(x & y),
                    "only_base": sorted(" / ".join(t) for t in x - y), "only_other": sorted(" / ".join(t) for t in y - x),
                    "gm_median_by_world": {w: [gm(b[m["move"]], w), gm(m, w)] for w in m["worlds"]}})
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", type=int, default=5)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--aggregate-only", action="store_true")
    ap.add_argument("--actor-model", help="play the actors with another model family (OpenRouter id); runs go to runs/ensemble-<name>/")
    ap.add_argument("--moves", help="comma list of move keys to play, e.g. hold-sea,surcharge-sea")
    ap.add_argument("--employees", action="store_true", help="add the Brno fitters as an actor; runs go to runs/ensemble-employees/, "
                    "compared with the base Haiku runs of the same seeds")
    ap.add_argument("--shock", choices=["rushholt_cancel"], help="force one first domino in December (Rushholt cancels); runs go to "
                    "runs/ensemble-shock/, compared with the base Haiku runs of the same seeds")
    ap.add_argument("--force", help="actor:action:round, e.g. sea_market:smooth_hiring:2: that actor's action is fixed in that round, the rest plays "
                    "freely; runs go to runs/ensemble-force[-<model>]/, read by chains.py against the opposite forcing on the same seeds")
    ap.add_argument("--holdout", action="store_true", help="fresh seeds after --seeds (6-10 by default): runs go to runs/ensemble-holdout/, "
                    "summary holdout-*.json compares the move ranking per tariff world with the base seeds")
    ap.add_argument("--strengthened", action="store_true", help="play only the strengthened move (STRONG); runs go to "
                    "runs/ensemble-strengthened[-<model>]/, compared seed by seed with the same family's base runs")
    ap.add_argument("--anchored", action="store_true", help="customer actors also see Vireon's real track record after past moves (sim.ANCHOR_ACTORS); runs go to runs/ensemble-anchored[-<family>]/, summary anchored-<family>-HHMMSS.json vs the same family's base runs")
    ap.add_argument("--fixinc", action="store_true", help="also play each move with the incentive plan fixed in December (counterfactual)")
    ap.add_argument("--switch", action="store_true", help="why the leadership leaves all-SEA: hold-sea with an SEA pipeline shown (-pipe) and with the switch cost shown (-cost); runs/ensemble-switch[-<model>]/")
    ap.add_argument("--budget", action="store_true", help="the budget half of the decision: hold prices with the EUR 6M split or all in the US "
                    "(with --fixinc also hold-split with the rewrite); runs go to runs/ensemble-budget[-<model>]/, paired by seed with hold-sea in budget.py")
    ap.add_argument("--extra", action="store_true", help="more seeds after 5 (6 to 5+N) into a sibling <folder>-extra/, no summary written, "
                    "so the seed 1-5 folders and summaries the write-up cites stay as they are; tie.py reads both")
    a = ap.parse_args()
    tag = a.actor_model.split("/")[-1] if a.actor_model else None
    if tag:
        DIR = sim.RUNS / f"ensemble-{tag}"
    if a.employees:
        DIR = sim.RUNS / "ensemble-employees"
    if a.shock:
        DIR = sim.RUNS / "ensemble-shock"
    if a.force:
        DIR = sim.RUNS / ("ensemble-force" + (f"-{tag}" if tag else ""))
    if a.holdout:
        DIR = sim.RUNS / "ensemble-holdout"
    if a.strengthened:
        DIR = sim.RUNS / ("ensemble-strengthened" + (f"-{tag}" if tag else ""))
    famfix = a.fixinc and not a.strengthened and (tag or a.aggregate_only)  # Haiku: --fixinc --aggregate-only --moves X reads the base folder; incentive-fix moves under another family: own folder, paired with that family's menu runs
    if famfix and tag:
        DIR = sim.RUNS / f"ensemble-fixinc-{tag}"
    if a.anchored:
        DIR = sim.RUNS / ("ensemble-anchored" + (f"-{tag}" if tag else ""))
    if a.budget:
        DIR = sim.RUNS / ("ensemble-budget" + (f"-{tag}" if tag else ""))
    if a.switch:
        DIR = sim.RUNS / ("ensemble-switch" + (f"-{tag}" if tag else ""))
    first = a.seeds + 1 if a.holdout else 1
    if a.extra:
        DIR, first = DIR.with_name(DIR.name + "-extra"), 6
    DIR.mkdir(parents=True, exist_ok=True)
    if not a.aggregate_only:
        moves = MOVES + ([dict(m, incentives="fixed") for m in MOVES] if a.fixinc else [])
        if a.strengthened:
            moves = [STRONG]
        if a.budget:
            moves = [{"tariff": "hold", "spearhead": sp} for sp in ("split", "us")] + ([{"tariff": "hold", "spearhead": "split", "incentives": "fixed"}] if a.fixinc else [])
        if a.switch:
            moves = [{"tariff": "hold", "spearhead": "sea", "pipeline": True}, {"tariff": "hold", "spearhead": "sea", "costshown": True}]
        if a.moves:
            moves = [m for m in moves if key(m) in a.moves.split(",")]
        if a.actor_model:
            moves = [dict(m, actor_model=a.actor_model) for m in moves]
        if a.employees:
            moves = [dict(m, employees=True) for m in moves]
        if a.shock:
            moves = [dict(m, shock=a.shock) for m in moves]
        if a.anchored:
            moves = [dict(m, anchored=True) for m in moves]
        if a.force:
            fa = a.force.split(":")
            assert fa[1] in next(x for x in sim.ACTORS if x["id"] == fa[0])["actions"], a.force
            moves = [dict(m, force=[fa[0], fa[1], int(fa[2])]) for m in moves]
        jobs = [(m, s) for s in range(first, first + a.seeds) for m in moves if not (DIR / f"{key(m)}-s{s}.json").exists()]
        with cf.ThreadPoolExecutor(a.workers) as ex:
            for f in cf.as_completed([ex.submit(one, m, s) for m, s in jobs]):
                try:
                    print("done", *f.result(), flush=True)
                except Exception as e:
                    print("failed", str(e)[:200], flush=True)
        if a.extra or a.force or a.budget or a.switch:
            print("extra done" if a.extra else "force done" if a.force else "budget done", DIR.name, sim.USAGE)
            raise SystemExit
    summary = {"made": time.strftime("%Y-%m-%dT%H:%M:%S"), "robust_share": ROBUST, "moves": aggregate(load_all()),
               "usage": dict(sim.USAGE)}
    name = f'ensemble-{time.strftime("%d%H%M%S")}.json'
    if tag and not a.strengthened and not famfix and not a.anchored:  # compare with the base (Claude Haiku) ensemble on the same moves and seeds
        summary["actor_model"] = a.actor_model
        summary["cross_model"] = cross_model(aggregate(load_all(sim.RUNS / "ensemble")), summary["moves"])
        name = f'xmodel-{tag}-{time.strftime("%d%H%M%S")}.json'
    if a.employees or a.shock:  # same moves and seeds without the fitters actor (base Haiku folder), so the difference is the new actor
        seeds = {t["seed"] for t in load_all()}
        base = [t for t in load_all(sim.RUNS / "ensemble") if t["seed"] in seeds and t["move"].get("incentives") != "fixed"]
        summary["vs_base"] = cross_model(aggregate(base), summary["moves"])
        name = f'{"shock" if a.shock else "employees"}-{time.strftime("%d%H%M%S")}.json'  # not ensemble-*.json: that glob means the base summary
    if a.anchored:  # same family, same moves and seeds, customers without the track record
        seeds = {t["seed"] for t in load_all()}
        base = [t for t in load_all(sim.RUNS / ("ensemble" + (f"-{tag}" if tag else ""))) if t["seed"] in seeds and t["move"].get("incentives") != "fixed"]
        summary["actor_model"] = a.actor_model or sim.ACTOR_MODEL
        summary["vs_base"] = cross_model(aggregate(base), summary["moves"])
        name = f'anchored-{tag or "haiku"}-{time.strftime("%d%H%M%S")}.json'
    if a.holdout:  # out-of-sample check: does the base ranking of moves hold on seeds the findings never saw?
        summary["holdout"] = holdout(aggregate([t for t in load_all(sim.RUNS / "ensemble") if t["move"].get("incentives") != "fixed"]), summary["moves"])
        name = f'holdout-{time.strftime("%d%H%M%S")}.json'
    if a.strengthened or famfix:  # paired by seed with the same family's runs of the menu moves (and the incentive fix where it exists)
        strong = [t for t in load_all() if not famfix or (t["move"].get("incentives") == "fixed" and (not a.moves or key(t["move"]) in a.moves.split(",")))]
        seeds = {t["seed"] for t in strong}
        base = load_all(sim.RUNS / ("ensemble" + (f"-{tag}" if tag else "")))
        summary["actor_model"] = a.actor_model or sim.ACTOR_MODEL
        summary["paired"] = paired(strong, [t for t in base if t["seed"] in seeds and not (famfix and t["move"].get("incentives") == "fixed")])
        name = f'{"fixinc" if famfix else "strengthened"}-{tag or "haiku"}-{time.strftime("%d%H%M%S")}.json'
    sim.save(summary, name)
    for m in summary["moves"]:
        print(m["move"], m["runs"], "runs", json.dumps(m["spread"]))
        for r in m["reactions"]:
            if r["robust"] and ":" not in r["actor"]:
                print("   ", r["round"], r["actor"], r["action"], f'{r["seeds"]}/{r["of"]}')
    print("saved", name, sim.USAGE)
