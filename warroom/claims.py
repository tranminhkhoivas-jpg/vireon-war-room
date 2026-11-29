"""Claim check: the headline numbers in WRITEUP.md and DEMO.md are recomputed from the saved runs. Zero AI calls.

Pass 1: every recomputed phrase must appear verbatim. Pass 2 (reverse): every EUR amount in the docs must be either a
recomputed number or a listed case fact, so a stale number left in another sentence fails too. Exit 1 on any miss.
python claims.py
"""
import collections
import glob
import json
import re
import statistics
import sys
from pathlib import Path

import flip
import sim

ROOT = Path(__file__).resolve().parent.parent
DEAL, NODEAL = flip.DEAL, flip.NODEAL
J = lambda p: json.loads(Path(p).read_text(encoding="utf-8"))
latest = lambda pat: J(sorted(sim.RUNS.glob(pat))[-1])  # ponytail: newest by name; scripts stamp %d%H%M%S so a run after midnight sorts last (day-28 files are HHMMSS only; breaks at month end)
M = lambda x: f"{int(abs(x) / 1e4 + 0.5) / 100:.2f}M"  # half-up, as written in the docs (1,345,000 -> 1.35M)
K = lambda x: f"{round(abs(x) / 1e3)}k"

ens = {m["move"]: m for m in latest("ensemble-*.json")["moves"]}
gm = lambda m, w: ens[m]["worlds"][w]["spread"]["gm_effect_12m_eur"]["median"]
xm = {}
for f in sorted(sim.RUNS.glob("xmodel-*.json")):
    xm[f.name.rsplit("-", 1)[0]] = J(f)
X = {x["actor_model"]: {c["move"]: c["gm_median_by_world"] for c in x["cross_model"]} for x in xm.values()}
gem, ds = X["google/gemini-3.8-flash"], X["deepseek/deepseek-v4-flash"]
fl = latest("flip-*.json")
reg = {r["move"]: r for r in flip.regret(list(xm.values()))}
nreg = {r["move"]: r["worst_regret_eur"] for r in flip.regret([dict(x, cross_model=[dict(c, gm_median_by_world={w: [None, v[1]] for w, v in c["gm_median_by_world"].items()}) for c in x["cross_model"]]) for x in xm.values()])}  # Gemini + DeepSeek only


def cancels(d, move):
    v = [json.loads(Path(p).read_text(encoding="utf-8"))["final"]["orders_cancelled_eur"] or 0
         for p in glob.glob(str(sim.RUNS / d / f"{move}-s*.json"))]
    return sum(x > 0 for x in v), max(v)


C = {(d, m): cancels(d, m) for d in ("ensemble", "ensemble-gemini-3.8-flash", "ensemble-deepseek-v4-flash")
     for m in ("hold-sea", "surcharge-sea", "surcharge_protect-sea")}
cf = fl["counterfactual"]
tot = sorted(c["median_total_change"] for c in cf)
svc = max(x["median_change"] for c in cf for x in c["lines"] if x["line"].startswith("Service"))
usa = next(p for p in fl["pairs"] if {p["a"], p["b"]} == {"hold-sea", "us_assembly-split"})["worlds"][NODEAL]["flips"]
usa = next(f["scale"] for f in usa if f["assumption"].startswith("US assembly")) * 600_000
cus = next(p for p in fl["pairs"] if {p["a"], p["b"]} == {"hold-sea", "surcharge-sea"})["worlds"]
cus_x = next(f["scale"] for f in cus[DEAL]["flips"] if f["assumption"].startswith("Customs"))
assert not cus[NODEAL]["flips"], "hold vs surcharge now flips with no deal too"
deal_seeds = len(ens["hold-sea"]["worlds"][DEAL]["seeds"])
sales = collections.Counter()
for p in glob.glob(str(sim.RUNS / "ensemble" / "*.json")):
    t = J(p)
    a = [e["action"] for e in t["events"] if e.get("type") == "actor" and e.get("id") == "sales_org"]
    sales["fixed" if t["move"].get("incentives") == "fixed" else "base", "disc"] += sum(x == "push_us_volume_discounts" for x in a)
    sales["fixed" if t["move"].get("incentives") == "fixed" else "base", "all"] += len(a)
assert sales["base", "disc"] == sales["base", "all"] and sales["fixed", "disc"] == 0

emp = collections.Counter()  # opt-in Brno fitters actor (robust.py --employees)
for p in glob.glob(str(sim.RUNS / "ensemble-employees" / "*.json")):
    t = J(p)
    for r in t["rounds"]:
        emp["rounds"] += 1
        emp[r["actors"]["employees"]["action"]] += 1
        o = r["company"]["options"]
        emp["offered"] += bool(re.search("retention|bonus", json.dumps(o).lower()))
    emp["min_h"] = min(emp.get("min_h", 9999), t["final"]["brno_us_hours_week"])
shock = []  # forced first domino (robust.py --shock rushholt_cancel), paired with the base seed
for p in glob.glob(str(sim.RUNS / "ensemble-shock" / "surcharge-sea-s*.json")):
    t, b = J(p), J(sim.RUNS / "ensemble" / Path(p).name)
    shock.append((t["final"]["orders_cancelled"] - 1, t["final"]["gm_effect_12m_eur"] - b["final"]["gm_effect_12m_eur"]))
rw = latest("rewind-*.json")  # rewind test (rewind.py): past moves vs answer key
rwc = lambda fam: [sum(v == "ask_protection" for v in x.values()) for x in rw["raw"][fam]["c:order_customers"] if "error" not in x]
rwasks = [k for f in rw["models"] for k in rwc(f)]
rows = {"hold-sea": "the proposal)", "surcharge-sea": "final assembly", "surcharge_protect-sea": "protection requests",
        "us_assembly-split": "budget split"}
n = lambda d, m: C[(d, m)]
ho = latest("holdout-*.json")["holdout"]  # fresh seeds 6-10 (robust.py --holdout)
hof = lambda w, m: ho[w]["fresh"][m]["median"]
ST = {fam: latest(f"strengthened-{fam}-*.json") for fam in ("haiku", "gemini-3.8-flash", "deepseek-v4-flash")}  # robust.py --strengthened
sb = lambda m: sum(d["paired"][m]["better_gm"] for d in ST.values())
sn = lambda m: sum(d["paired"][m]["n"] for d in ST.values())
sfix = ST["haiku"]["paired"]["surcharge_protect-sea-fixinc"]
_sgm = lambda p: J(sim.RUNS / p)["final"]["gm_effect_12m_eur"]  # fifth move vs surcharge-protect + rewrite, same seeds 1-5 (Haiku pair as in ST["haiku"]["paired"])
_STF = [("ensemble-strengthened", "ensemble"), ("ensemble-strengthened-gemini-3.8-flash", "ensemble-fixinc-gemini-3.8-flash"), ("ensemble-strengthened-deepseek-v4-flash", "ensemble-fixinc-deepseek-v4-flash")]
st_trail = sum(_sgm(f"{a}/surcharge_protect-sea-fixinc-pre-s{s}.json") < _sgm(f"{b}/surcharge_protect-sea-fixinc-s{s}.json") for a, b in _STF for s in range(1, 6))
assert sum(_sgm(f"ensemble-strengthened/surcharge_protect-sea-fixinc-pre-s{s}.json") < _sgm(f"ensemble/surcharge_protect-sea-fixinc-s{s}.json") for s in range(1, 6)) == sfix["n"] - sfix["better_gm"], "Haiku pair differs from robust.py"
st_calls = sum(J(f)["usage"]["calls"] for f in sim.RUNS.glob("strengthened-*.json"))  # includes the one-seed smoke run
st_cost = sum(J(f)["usage"]["cost"] for f in sim.RUNS.glob("strengthened-*.json"))
xm5 = [json.loads(json.dumps(x)) for x in xm.values()]  # regret table with the fifth move as an extra row, same rule as flip.regret
_g = lambda m, w: m["worlds"].get(w, {}).get("spread", {}).get("gm_effect_12m_eur", {}).get("median")
for x in xm5:
    fam = {"haiku": "haiku"}.get(x["actor_model"], x["actor_model"].split("/")[-1])
    x["cross_model"].append({"move": "fifth", "gm_median_by_world": {w: [_g(ST["haiku"]["moves"][0], w), _g(ST[fam]["moves"][0], w)] for w in (DEAL, NODEAL)}})
reg5 = {r["move"]: r["worst_regret_eur"] for r in flip.regret(xm5)}
import robust  # pooled seeds 1-10: base Haiku ensemble (no incentive fix) + holdout
pool = {m["move"]: m for m in robust.aggregate([t for t in robust.load_all(sim.RUNS / "ensemble") if t["move"].get("incentives") != "fixed"]
                                               + robust.load_all(sim.RUNS / "ensemble-holdout"))}
pg = lambda m: pool[m]["worlds"][NODEAL]["spread"]["gm_effect_12m_eur"]["median"]
_hb = [t for t in robust.load_all(sim.RUNS / "ensemble") if t["seed"] <= 5]  # incentive-fix move without extras: Haiku from the base folder, others robust.py --actor-model --fixinc
FX = {"haiku": {"paired": robust.paired([t for t in _hb if robust.key(t["move"]) == "surcharge_protect-sea-fixinc"], [t for t in _hb if t["move"].get("incentives") != "fixed"])},
      **{f: latest(f"fixinc-{f}-*.json") for f in ("gemini-3.8-flash", "deepseek-v4-flash")}}
fb = lambda m: sum(d["paired"][m]["better_gm"] for d in FX.values())
fn = lambda m: sum(d["paired"][m]["n"] for d in FX.values())
fxg = [FX[f]["paired"]["hold-sea"]["median_gm_gain"] for f in FX]
fx_calls = sum(J(f)["usage"]["calls"] for f in sim.RUNS.glob("fixinc-*.json"))
fx_cost = sum(J(f)["usage"]["cost"] for f in sim.RUNS.glob("fixinc-*.json"))
_ho = robust.load_all(sim.RUNS / "ensemble-holdout")  # walk-out move on fresh Haiku seeds 6-10 (robust.py --holdout --fixinc --moves ...)
FXH = robust.paired([t for t in _ho if robust.key(t["move"]) == "surcharge_protect-sea-fixinc"], [t for t in _ho if t["move"].get("incentives") != "fixed"])["hold-sea"]
oos = FXH["better_gm"] + FX["gemini-3.8-flash"]["paired"]["hold-sea"]["better_gm"] + FX["deepseek-v4-flash"]["paired"]["hold-sea"]["better_gm"]
oon = FXH["n"] + FX["gemini-3.8-flash"]["paired"]["hold-sea"]["n"] + FX["deepseek-v4-flash"]["paired"]["hold-sea"]["n"]
fxc = [sum(1 for q in FX[f]["paired"]["hold-sea"]["pairs"] if q["orders_cancelled_eur"][1]) for f in FX]
_ens = {m["move"]: m for m in latest("ensemble-*.json")["moves"]}  # SEA candidates decline (hiring_bottleneck) robustly in the same round under all three families
_hb = lambda m: {r["round"] for r in _ens[m]["reactions"] if r["robust"] and r["actor"] == "sea_market" and r["action"] == "hiring_bottleneck"}
sea_shared = sum(any(all(f"{rd} / sea_market / hiring_bottleneck" not in c["only_base"] for x in xm.values() for c in x["cross_model"] if c["move"] == m) for rd in _hb(m)) for m in rows)
SC = [cancels(d, "surcharge_protect-sea-fixinc-pre") for d in ("ensemble-strengthened", "ensemble-strengthened-gemini-3.8-flash", "ensemble-strengthened-deepseek-v4-flash")]  # fifth move
_oc = [len(r["company"]["options"]) for f in sim.RUNS.glob("**/*.json") for d in [J(f)] if isinstance(d, dict) for r in d.get("rounds", []) if isinstance(r.get("company"), dict) and isinstance(r["company"].get("options"), list)]  # company options per saved round
an = latest("anchored-rewind-*.json")  # rewind.py --anchored: leave-one-move-out track record
amed = lambda r, f: statistics.median(r["counts"]["protection_asks_of_11"][f])
AF = ("gemini-3.8-flash", "deepseek-v4-flash")
ANC = {f: latest(f"anchored-{f}-*.json") for f in AF}  # robust.py --anchored: customers see Vireon's track record
areg = {r["move"]: r["worst_regret_eur"] for r in flip.regret([{"actor_model": f, "cross_model": [{"move": c["move"], "gm_median_by_world": {w: [None, v[1]] for w, v in c["gm_median_by_world"].items()}} for c in ANC[f]["vs_base"]]} for f in AF])}
acn = lambda f, m, anch: cancels(f"ensemble-anchored-{f}" if anch else f"ensemble-{f}", m)[0]
def osh(f, anch, act):  # share of customer order decisions (both customer actors, all rounds, menu moves) with this action
    c = [o.get("action") for p in glob.glob(str(sim.RUNS / (f"ensemble-anchored-{f}" if anch else f"ensemble-{f}") / "*-s*.json")) if "fixinc" not in p
         for r in J(Path(p))["rounds"] for aid in ("other_customers", "protect_customers") for o in ((r["actors"].get(aid) or {}).get("orders") or [])]
    return round(100 * c.count(act) / len(c))
a_calls, a_cost = sum(ANC[f]["usage"]["calls"] for f in AF), sum(ANC[f]["usage"]["cost"] for f in AF)
def _lo(drop):  # flip.regret with one family's cells dropped (drop None keeps all)
    xs = [dict(x, cross_model=[dict(c, gm_median_by_world={w: [None if (drop == "anthropic/claude-haiku-5.5" or j) else v[0], None if drop == x["actor_model"] else v[1]] for w, v in c["gm_median_by_world"].items()}) for c in x["cross_model"]]) for j, x in enumerate(xm.values())]
    return {r["move"]: r["worst_regret_eur"] for r in flip.regret(xs)}
LO = [_lo(f) for f in ["anthropic/claude-haiku-5.5"] + [x["actor_model"] for x in xm.values()]]
assert all(max(l["hold-sea"], l["surcharge_protect-sea"]) < l["surcharge-sea"] for l in LO), "plain surcharge not worst price move in some leave-one-out"
_sp1 = sum(l["surcharge_protect-sea"] < l["hold-sea"] for l in LO)
WORST = f"On seeds 1 to 5 the plain surcharge has the largest worst regret (EUR {K(reg['surcharge-sea']['worst_regret_eur'])}), and stays the worst of the three price moves when any one model family is left out"
assert reg["surcharge-sea"]["worst_regret_eur"] == max(r["worst_regret_eur"] for r in reg.values())
assert all(l["surcharge-sea"] > max(l["hold-sea"], l["surcharge_protect-sea"]) for l in LO)
def _lost(k):  # worst regret with each run's open-order shortfall vs hold (same family, seed) scaled by k; seeds 1-5, menu moves
    cells = {}
    for fam, d in (("haiku", "ensemble"), ("gemini", "ensemble-gemini-3.8-flash"), ("deepseek", "ensemble-deepseek-v4-flash")):
        for m in ("hold-sea", "surcharge-sea", "surcharge_protect-sea", "us_assembly-split"):
            by = collections.defaultdict(list)
            for sd in range(1, 6):
                t, h = J(sim.RUNS / d / f"{m}-s{sd}.json"), J(sim.RUNS / d / f"hold-sea-s{sd}.json")
                op = lambda x: sum(v for l, v in x["final"]["gm_breakdown"] if l.startswith("Margin on open orders"))
                sh = min(0, op(t) - op(h))
                by[t["final"]["duty_pct"] == 5].append(t["final"]["gm_effect_12m_eur"] + (k - 1) * sh)
            for w, xs in by.items(): cells.setdefault((fam, w), {})[m] = statistics.median(xs)
    worst = collections.defaultdict(float)
    for c in cells.values():
        for m, v in c.items(): worst[m] = max(worst[m], max(c.values()) - v)
    return worst
LST = {k: _lost(k) for k in (1, 0.5, 0)}
assert round(LST[1]["surcharge-sea"]) == reg["surcharge-sea"]["worst_regret_eur"], "lost-order rescale does not reproduce the regret table"
assert all(L["surcharge-sea"] > max(L["hold-sea"], L["surcharge_protect-sea"]) for L in LST.values())
LOST = f"halve every lost order and it is still EUR {K(LST[0.5]['surcharge-sea'])}; remove them all and it is EUR {K(LST[0]['surcharge-sea'])}, still the worst of the three price moves"
_rw = {f: FX[f]["paired"]["surcharge_protect-sea"]["better_gm"] for f in ("haiku", "gemini-3.8-flash", "deepseek-v4-flash")}
_g = FX["gemini-3.8-flash"]["paired"]["hold-sea"]["better_gm"]
RW = f"(Haiku {_rw['haiku']}, Gemini {_rw['gemini-3.8-flash']}, DeepSeek {_rw['deepseek-v4-flash']} of 5"
RWG = f"Against the proposal, Gemini's {_g} of 5 alone is no better than chance with 5 seeds"
assert min(_rw.values()) >= 4 and _g == 3
TRUST = f"With customers shown Vireon's real history it falls to EUR {K(areg['surcharge-sea'])} and is still the worst price move"
assert areg["surcharge-sea"] > max(areg["hold-sea"], areg["surcharge_protect-sea"])
LOO = f"surcharge with protection comes first in {_sp1} of {len(LO)} cases and holding prices in {len(LO) - _sp1}, and the plain surcharge stays the worst of the three price moves every time"
NOH = f"without it, holding prices comes out EUR {K(nreg['surcharge_protect-sea'] - nreg['hold-sea'])} ahead (EUR {K(nreg['hold-sea'])} against EUR {K(nreg['surcharge_protect-sea'])})"
assert nreg["hold-sea"] < nreg["surcharge_protect-sea"], "no-Haiku flip gone: reword WRITEUP/DEMO"
# 20-seed tie (tie.py): the incentive rewrite and the price choice, paired by seed, EV at the market's 27% deal odds
TI = latest("tie-*.json"); TF = TI["families"]; FAMS = list(TF)
_us = [v["setup_below_eur"] for v in TI["us_setup_flip20"].values()]
US20 = f"less than about EUR {K(min(_us))} to {K(max(_us))}, depending on the model family (20 seeds"  # tie.us_flip20, no deal
tw = lambda k: sum(TF[f][k]["won"] for f in FAMS)
tp = lambda k: sum(TF[f][k]["pairs"] for f in FAMS)
tlo = lambda k: K(min(TF[f][k]["ev_at_27"] for f in FAMS))
thi = lambda k: K(max(TF[f][k]["ev_at_27"] for f in FAMS))
_side = {f: "surcharge" if TF[f]["hold_rewrite_vs_rewrite"]["ev_ci90"][1] < 0 else "hold" if TF[f]["hold_rewrite_vs_rewrite"]["ev_ci90"][0] > 0 else "tie" for f in FAMS}
assert _side == {"Claude Haiku": "surcharge", "Gemini": "hold", "DeepSeek": "tie"}, _side  # the docs say who favours which price
assert all(TF[f]["rewrite_vs_protect"]["ev_ci90"][0] > 0 for f in FAMS)
assert [f for f in FAMS if TF[f]["hold_rewrite_vs_hold"]["ev_ci90"][0] <= 0] == ["Gemini"]
_gem = TF["Gemini"]["rewrite_vs_hold"]; assert _gem["ev_at_27"] < 0
assert TI["value_of_knowing"]["with_rewrite"]["chosen"] == "surcharge_protect-sea-fixinc"  # docs: "best bet across the three families"
TIE1 = (f"helps the surcharge with protection in {tw('rewrite_vs_protect')} of {tp('rewrite_vs_protect')} paired runs (expected gain at the market's 27% deal odds "
        f"EUR {tlo('rewrite_vs_protect')} to EUR {thi('rewrite_vs_protect')} per family, every 90% interval above zero) and helps holding prices in "
        f"{tw('hold_rewrite_vs_hold')} of {tp('hold_rewrite_vs_hold')} (EUR {tlo('hold_rewrite_vs_hold')} to EUR {thi('hold_rewrite_vs_hold')}; in Gemini the interval includes zero)")
TIE2 = f"worth about EUR {K(TI['value_of_knowing']['with_rewrite']['eur'])} in expected 12-month margin"
TIE3 = f"beats the proposal in {tw('rewrite_vs_hold')} of {tp('rewrite_vs_hold')} paired runs, but in Gemini it does worse ({_gem['won']} of {_gem['pairs']}, expected EUR {K(_gem['ev_at_27'])} behind)"
TIE4 = f"it helps in {tw('rewrite_vs_protect')} of {tp('rewrite_vs_protect')} paired runs with the surcharge and {tw('hold_rewrite_vs_hold')} of {tp('hold_rewrite_vs_hold')} with prices held"
CH = latest("chains-*.json")  # chains.py: observed next-round links, then the forcing check (robust.py --force)
_chf = [k for k in CH["kept"] if "forced" in k]
assert _chf and not any(k["forced"]["confirmed"] for k in _chf)  # the phrases below say no forced link held
_top = CH["kept"][0]
assert (_top["if"]["actor"], _top["if"]["action"], _top["then"]["action"]) == ("sea_market", "smooth_hiring", "comply_with_plan")
_rev = next(k for k in _chf if (k["if"]["actor"], k["if"]["action"], k["then"]["action"]) == ("sales_org", "comply_with_plan", "hiring_bottleneck"))
assert _rev["mh_diff"] < 0 < _rev["forced"]["diff"]
_rf = next(c for c in CH["forced"] if c["force"]["actor"] == "sales_org")["by_family"].values()
_fc = sum(t["usage"]["cost"] for d in sim.RUNS.glob("ensemble-force*") for t in robust.load_all(d))
_fn = sum(len(robust.load_all(d)) for d in sim.RUNS.glob("ensemble-force*"))
CH1 = (f"tested {CH['pairs_tested']:,} pairs across {CH['runs']} saved runs: {len(CH['kept'])} passed, against "
       f"{min(CH['null_kept_per_shuffle'])} to {max(CH['null_kept_per_shuffle'])} on shuffled data")
CH2 = f"in {_top['with'][0]} of {_top['with'][1]} runs, against {_top['without'][0]} of {_top['without'][1]} otherwise"
CH4 = f"none of the {len(_chf)} observed links it covers held up, and one reversed"
CH3 = (f"({_fn} runs, about USD {_fc:.2f}): none of the {len(_chf)} observed links it covers held up, and one reversed "
       f"(with the sales force forced to follow the plan, hiring stalled in {sum(v['hiring_bottleneck if comply_with_plan'] for v in _rf)} of "
       f"{sum(v['seeds'] for v in _rf)} runs, against {sum(v['hiring_bottleneck if push_us_volume_discounts'] for v in _rf)} of {sum(v['seeds'] for v in _rf)} when it pushed discounts)")
_r20 = {m: v["eur"] for m, v in TI["regret20"]["worst_regret"].items()}
assert all(n == 20 for f in TI["regret20"]["runs_per_family"].values() for n in f.values())
assert _r20["surcharge-sea"] > _r20["surcharge_protect-sea"] > _r20["hold-sea"] and _r20["us_assembly-split"] > _r20["surcharge-sea"]
R20 = (f"On 20 seeds per model family it is still the worst of the three price moves (EUR {K(_r20['surcharge-sea'])}, against EUR "
       f"{K(_r20['surcharge_protect-sea'])} for surcharge with protection and EUR {K(_r20['hold-sea'])} for holding prices), though US final assembly "
       f"is now higher (EUR {K(_r20['us_assembly-split'])})")
_r5 = {m: v["eur"] for m, v in TI["regret20_with_rewrite"]["worst_regret"].items()}
assert sorted(_r5, key=_r5.get)[:2] == ["surcharge_protect-sea-fixinc", "hold-sea-fixinc"]
R5 = (f"on 20 seeds per family, with holding prices plus the rewrite added as a sixth row for a fair race, EUR {K(_r5['surcharge_protect-sea-fixinc'])}, "
      f"against EUR {K(_r5['hold-sea-fixinc'])} for holding prices plus the rewrite")
BU = latest("budget-*.json")["families"]
_bs = lambda pr, k: [BU[f][pr][k] for f in FAMS]
SPL, USP, SFX = "hold-split vs hold-sea", "hold-us vs hold-sea", "hold-split-fixinc vs hold-sea-fixinc"
assert all(v["pairs"] == 20 for f in FAMS for v in BU[f].values()) and all(abs(x) < 70_000 for x in _bs(SPL, "median_gm_diff_ex_switch"))
assert BU["Gemini"][SPL]["harbor_local_by_feb"][1] - BU["Gemini"][SPL]["harbor_local_by_feb"][0] >= 15
assert all(abs(BU[f][SPL]["harbor_local_by_feb"][1] - BU[f][SPL]["harbor_local_by_feb"][0]) <= 3 for f in ("Claude Haiku", "DeepSeek"))
_sw = latest("budget-*.json")["switch_test"]
assert all(v["pairs"] == 20 for v in _sw.values()) and _sw["hold-sea-cost"]["switched"][0] < _sw["hold-sea-cost"]["switched"][1] - 5
SW = (f"shown that moving the money costs about EUR 250k, the leadership player moves it in {_sw['hold-sea-cost']['switched'][0]} of 20 runs instead of "
      f"{_sw['hold-sea-cost']['switched'][1]} of 20; shown a placeholder Southeast Asia pipeline instead, it still moves it in {_sw['hold-sea-pipe']['switched'][0]} of 20")
_sg = lambda x: ("-" if x < 0 else "+") + "EUR " + K(x)
BUD1 = (f"splitting it EUR 3M / 3M beats all-SEA in {sum(_bs(SPL, 'alt_better'))} of 60 paired runs (median EUR {K(min(_bs(SPL, 'median_gm_diff')))} to "
        f"EUR {K(max(_bs(SPL, 'median_gm_diff')))} per family), but almost all of that is the assumed EUR 250k cost of moving the budget mid-year: without it "
        f"the median difference is between {_sg(min(_bs(SPL, 'median_gm_diff_ex_switch')))} and {_sg(max(_bs(SPL, 'median_gm_diff_ex_switch')))} per family")
BUD2 = (f"Vireon's own leadership player moves money out of all-SEA in {sum(x[1] for x in _bs(SPL, 'switched'))} of 60 runs, against "
        f"{sum(x[0] for x in _bs(SPL, 'switched'))} of 60 when it starts split; with the rewrite, all-SEA is still moved in {sum(x[1] for x in _bs(SFX, 'switched'))} of 60")
BUD3 = (f"All in the US beats all-SEA in {sum(_bs(USP, 'alt_better'))} of 60 (Claude Haiku {BU['Claude Haiku'][USP]['alt_better']} of 20, Gemini "
        f"{BU['Gemini'][USP]['alt_better']}, DeepSeek {BU['DeepSeek'][USP]['alt_better']})")
BUD4 = (f"under Gemini, Harbor Ridge steers to local brands by February in {BU['Gemini'][SPL]['harbor_local_by_feb'][1]} of 20 all-SEA runs against "
        f"{BU['Gemini'][SPL]['harbor_local_by_feb'][0]} of 20 split runs")
CT = latest("custtest-*.json")
_acc = {f: round(100 * (1 - v)) for f, v in CT["pushback_share"].items()}
assert [r["pick"] for r in CT["table"]][-1] == "hold-sea-fixinc" and CT["accepts_needed_for_surcharge"] == 1 and CT["accepts_needed_runs_as_one_draw"] == 1
assert abs(CT["pushback_share"]["Gemini"] - CT["pushback_share"]["DeepSeek"]) < 0.05
CT1 = (f"Claude Haiku's customer actors accept it outright on {_acc['Claude Haiku']}% of the other seven customers' orders in December, "
       f"Gemini's on {_acc['Gemini']}% and DeepSeek's on {_acc['DeepSeek']}%")
_p3 = [_r5[m] for m in ("surcharge-sea", "surcharge_protect-sea", "hold-sea")]
assert max(_p3) == _r5["surcharge-sea"]  # plain surcharge: largest worst regret of the price moves in the six-row race
H1 = f"it has the largest worst regret of the three price moves on 20 seeds per model family (EUR {K(_r5['surcharge-sea'])}, in the six-move race that includes the rewrite)"
H2 = (f"worst regret EUR {K(_r5['surcharge_protect-sea-fixinc'])} for surcharge with protection plus the rewrite and EUR {K(_r5['hold-sea-fixinc'])} "
      f"for holding prices plus the rewrite, against EUR {K(min(_p3))} to EUR {K(max(_p3))} for the price moves without it")
H2S = f"With the rewrite, surcharge with protection is at worst EUR {K(_r5['surcharge_protect-sea-fixinc'])} behind, holding prices EUR {K(_r5['hold-sea-fixinc'])}."
H1S = f"the largest worst regret of the three price moves on 20 seeds per model family (EUR {K(_r5['surcharge-sea'])})"
H4 = f"beats all-SEA in {sum(_bs(SPL, 'alt_better'))} of 60 paired runs"
_rb = TI["regret_boot"]; _rs = _rb["smallest_worst_regret_share"]
RBS = f"a move with the rewrite has the smallest worst regret in every one of {_rb['draws']} seed resamples"
assert set(_rs) <= {"surcharge_protect-sea-fixinc", "hold-sea-fixinc"}, "a move without the rewrite now wins some resamples"
RB = (f"Resampling the seeds {_rb['draws']} times, a move with the rewrite has the smallest worst regret every time (surcharge with protection "
      f"plus the rewrite in {round(_rs.get('surcharge_protect-sea-fixinc', 0) * 100)}%, holding prices plus the rewrite in {round(_rs.get('hold-sea-fixinc', 0) * 100)}%)")
_be = TI["rewrite_breakeven"]; _ws, _wh = _be["with_surcharge"], _be["prices_held"]
assert _ws["all"]["discount_runs_after"] == 0 and _wh["all"]["discount_runs_after"] == 0, "the rewrite no longer stops all discounting"
_bv = lambda d: [d[f]["breakeven_per_round"] for f in FAMS]
_e = lambda c: "0" if c == 0 else K(c)
DB = (f"the sales force discounts to book US volume in {_ws['all']['discount_runs_before']} of 60 runs with the surcharge "
      f"({_wh['all']['discount_runs_before']} of 60 with prices held); after a December rewrite, in none")
DBE = (f"more than about EUR {_e(min(_bv(_ws)))} to {_e(max(_bv(_ws)))} per round with the surcharge and EUR {_e(min(_bv(_wh)))} to "
       f"{_e(max(_bv(_wh)))} with prices held")
_pd = TI["pick_by_discount_cost"]
assert _pd["0"]["pick"] == "surcharge_protect-sea-fixinc", "at zero discount cost another move has the smallest worst regret on the seeds as run"
_sh = lambda c, *ms: round(100 * sum(_pd[str(c)]["resample_share"].get(m, 0) for m in ms))
_F, _HF, _HO = "surcharge_protect-sea-fixinc", "hold-sea-fixinc", "hold-sea"
PD = (f"on the seeds as run surcharge with protection plus the rewrite still has the smallest worst regret at zero cost (EUR {K(_pd['0']['eur'])}), "
      f"but resampled it is first in {_sh(0, _F)}% there, against {_sh(0, _HO)}% for holding prices without the rewrite "
      f"({_sh(25000, _F)}% against {_sh(25000, _HO)}% at EUR 25k per round; at EUR 50k it is first in {_sh(50000, _F)}% and a move with the rewrite in {_sh(50000, _F, _HF)}%)")
RR = (f"surcharge with protection plus the rewrite comes first (EUR {K(_r5['surcharge_protect-sea-fixinc'])} against EUR "
      f"{K(_r5['hold-sea-fixinc'])} for holding prices plus the rewrite)")
need = {
    "WRITEUP.md": [H1, H2, RB, DB, DBE, PD, H4, SW, CT1, R20, R5, RR, BUD1, BUD2, BUD3, BUD4, TIE1, TIE2, TIE3, CH1, CH2, CH3, NOH, LOO, WORST, TRUST, LOST, RW, RWG, f"with no deal, surcharge -EUR {M(pg('surcharge-sea'))}, surcharge-but-protect -EUR {M(pg('surcharge_protect-sea'))}, hold -EUR {M(pg('hold-sea'))}, US final assembly -EUR {M(pg('us_assembly-split'))}",
                   f"it has the smallest worst regret on seeds 1 to 5, EUR {K(reg5['fifth'])}" if reg5["fifth"] == min(reg5.values()) else "REGRET-NOT-SMALLEST",
                   f"15 runs, {st_calls} calls, about USD {st_cost:.2f}", f"it does better in {sb('hold-sea')} of {sn('hold-sea')} paired runs",
                   f"also in {sb('surcharge_protect-sea')} of {sn('surcharge_protect-sea')}",
                   f"it is better in {sfix['better_gm']} of {sfix['n']} runs and a median EUR {K(sfix['median_gm_gain'])} worse",
                   f"does worse: on the same 5 seeds it trails surcharge with protection plus the rewrite in {st_trail} of {sn('hold-sea')} paired runs", f"279 calls, about USD {fx_cost:.2f}".replace("279", str(fx_calls)), f"it beats the proposal in {fb('hold-sea')} of {fn('hold-sea')} paired runs (Haiku {FX['haiku']['paired']['hold-sea']['better_gm']}, Gemini {FX['gemini-3.8-flash']['paired']['hold-sea']['better_gm']}, DeepSeek {FX['deepseek-v4-flash']['paired']['hold-sea']['better_gm']} of 5) and the best menu move (surcharge but protect) in {fb('surcharge_protect-sea')} of {fn('surcharge_protect-sea')}", f"On fresh Haiku seeds 6 to 10 it beats the proposal in {FXH['better_gm']} of {FXH['n']} paired runs (median EUR {K(FXH['median_gm_gain'])})", f"On the fresh Haiku seeds, {sum(1 for q in FXH['pairs'] if q['orders_cancelled_eur'][1])} of 5", f"big orders are cancelled in {fxc[0]} Haiku, {fxc[1]} Gemini and {fxc[2]} DeepSeek runs of 5"] + [f"surcharge -EUR {M(hof(DEAL, 'surcharge-sea'))}, surcharge-but-protect -EUR {M(hof(DEAL, 'surcharge_protect-sea'))}, "
                   f"hold -EUR {M(hof(DEAL, 'hold-sea'))}, US final assembly -EUR {M(hof(DEAL, 'us_assembly-split'))}",
                   f"holding prices comes first (-EUR {M(hof(NODEAL, 'hold-sea'))}), ahead of the surcharge (-EUR {M(hof(NODEAL, 'surcharge-sea'))}) and "
                   f"surcharge-but-protect (-EUR {M(hof(NODEAL, 'surcharge_protect-sea'))})"] + [f"{rows[m]} | -EUR {M(gm(m, DEAL))} | -EUR {M(gm(m, NODEAL))} |" for m in rows] + [
        f"fired in {deal_seeds} of 5 seeds",
        f"with a deal (+EUR {M(gem['surcharge_protect-sea'][DEAL][1])})", f"with no deal (-{M(gem['hold-sea'][NODEAL][1])})",
        f"(-{M(ds['surcharge_protect-sea'][DEAL][1])} with a deal, -{M(ds['surcharge_protect-sea'][NODEAL][1])} with no deal)",
        f"loses badly with a deal (-{M(ds['surcharge-sea'][DEAL][1])})",
        f"cancelled in {n('ensemble', 'surcharge-sea')[0]} of 5 Haiku runs (EUR {M(n('ensemble', 'surcharge-sea')[1])})",
        f"{n('ensemble-gemini-3.8-flash', 'surcharge-sea')[0]} of 5 Gemini runs (up to EUR {M(n('ensemble-gemini-3.8-flash', 'surcharge-sea')[1])})",
        f"{n('ensemble-deepseek-v4-flash', 'surcharge-sea')[0]} of 5 DeepSeek runs (up to EUR {M(n('ensemble-deepseek-v4-flash', 'surcharge-sea')[1])})",
        "it was {}, {} and {} of 5 runs, at most EUR {}, {} and {}".format(
            *[n(d, "surcharge_protect-sea")[0] for d in ("ensemble", "ensemble-gemini-3.8-flash", "ensemble-deepseek-v4-flash")],
            *[M(n(d, "surcharge_protect-sea")[1]) for d in ("ensemble", "ensemble-gemini-3.8-flash", "ensemble-deepseek-v4-flash")]),
        f"worst regret EUR {K(reg['surcharge_protect-sea']['worst_regret_eur'])}",
        f"Holding prices: EUR {K(reg['hold-sea']['worst_regret_eur'])}. US final assembly: EUR {K(reg['us_assembly-split']['worst_regret_eur'])}. "
        f"Plain surcharge: EUR {K(reg['surcharge-sea']['worst_regret_eur'])}",
        US20, f"flips it at {cus_x:g} times that, about EUR {K(cus_x * 40_000)}",
        f"in all {sales['base', 'all']} rounds", f"in {sum(c['better_in'] for c in cf)} of "
        f"{sum(c['pairs'] for c in cf)} pairs", f"EUR {abs(tot[0]) / 1e6:.2f}-{abs(tot[-1]) / 1e6:.2f}M per move", f"up to EUR {K(svc)}",
        f"in {emp['refuse_extra_overtime']} of {emp['rounds']} rounds and never resign" if not emp["another_resigns"] else "fitters resign",
        f"retention bonus in {emp['ask_retention_bonus']} rounds", f"in {emp['offered']} of {emp['rounds']} rounds and never chose it",
        f"ends at {emp['min_h']:.0f} hours a week or more",
        f"In {sum(f == 0 for f, _ in shock)} of {len(shock)} seeds no other customer cancelled",
        f"a median EUR {K(statistics.median(g for _, g in shock))} worse", f"better in {sum(g > 0 for _, g in shock)} of the {len(shock)} seeds",
        "matched {} to {} of {} dated facts".format(min(rw["score"].values()), max(rw["score"].values()), rw["of"]), f"in {sea_shared} of {len(rows)} moves SEA candidates turn down offers", f"--anchored`, {sum(len(robust.load_all(sim.RUNS / f'ensemble-anchored-{f}')) for f in AF)} runs, {a_calls:,} calls, about USD {a_cost:.2f};", f"(from {acn(AF[0], 'surcharge_protect-sea', 0)} to {acn(AF[0], 'surcharge_protect-sea', 1)} of 5 runs in Gemini, {acn(AF[1], 'surcharge_protect-sea', 0)} to {acn(AF[1], 'surcharge_protect-sea', 1)} in DeepSeek)", f"(Gemini {acn(AF[0], 'surcharge-sea', 0)} to {acn(AF[0], 'surcharge-sea', 1)}, DeepSeek {acn(AF[1], 'surcharge-sea', 0)} to {acn(AF[1], 'surcharge-sea', 1)})", f"EUR {K(areg['hold-sea'])} for holding prices, EUR {K(areg['surcharge_protect-sea'])} for surcharge with protection and EUR {K(areg['surcharge-sea'])} for the plain surcharge", f"stay close (EUR {K(areg['hold-sea'])} and EUR {K(areg['surcharge_protect-sea'])} worst regret)", f"cancel was {osh(AF[0], 0, 'cancel')}% of their order decisions in Gemini both times and {osh(AF[1], 0, 'cancel')}% to {osh(AF[1], 1, 'cancel')}% in DeepSeek" if osh(AF[0], 0, 'cancel') == osh(AF[0], 1, 'cancel') else "Gemini cancel share changed", f"protection asks went from {osh(AF[0], 0, 'ask_protection')}% to {osh(AF[0], 1, 'ask_protection')}% (Gemini) and {osh(AF[1], 0, 'ask_protection')}% to {osh(AF[1], 1, 'ask_protection')}% (DeepSeek)", "Facts matched rose to Gemini {}, DeepSeek {} and Claude Haiku {} of {}".format(an["score"]["gemini-3.8-flash"], an["score"]["deepseek-v4-flash"], an["score"]["Claude Haiku"], an["of"]), f"--anchored`, {an['usage']['calls']} calls, about USD {an['usage']['cost']:.2f})", "for Gemini (median {:g} to {:g} of 11) and DeepSeek ({:g} to {:g}), but not for Claude Haiku ({:g} to {:g})".format(*[v for f in ("gemini-3.8-flash", "deepseek-v4-flash", "Claude Haiku") for v in (amed(rw, f), amed(an, f))]), f"exactly three in {'over 95%' if _oc.count(3) / len(_oc) > 0.95 else str(round(100 * _oc.count(3) / len(_oc))) + '%'} of saved rounds", f"loses big orders in {min(c[0] for c in SC)} to {max(c[0] for c in SC)} of 5 runs (up to EUR {M(max(c[1] for c in SC))}; Haiku {SC[0][0]} of 5 here, against {C[('ensemble', 'surcharge_protect-sea')][0]} of 5 for the plain protect move", "Gemini {}, DeepSeek {} and Claude Haiku {} of {}".format(rw["score"]["gemini-3.8-flash"], rw["score"]["deepseek-v4-flash"], rw["score"]["Claude Haiku"], rw["of"]),
        f"had {min(rwasks)}-{max(rwasks)} of 11 in every sample",
        "(median {} Haiku, {} Gemini, {} DeepSeek)".format(*[statistics.median(rwc(f)) for f in ("Claude Haiku", "gemini-3.8-flash", "deepseek-v4-flash")]),
        "would get {} orders right; the family medians were {} Haiku, {} Gemini and {} DeepSeek".format(rw['per_order_baseline_all_same'], *[rw['per_order_correct_median'][f] for f in ("Claude Haiku", "gemini-3.8-flash", "deepseek-v4-flash")]),
        "(DeepSeek {} of 5, Haiku {}, Gemini {};".format(*[rw['facts'][0][f]['shown_in'] for f in ("deepseek-v4-flash", "Claude Haiku", "gemini-3.8-flash")]), "Brno fitters resigning in September 2026 ({} of 5 each)".format(max(x[f]['shown_in'] for x in rw['facts'] if x['id']=='fitters-resign' for f in rw['models'])), f"{rw['usage']['calls']} calls, about USD {rw['usage']['cost']:.2f}"],
    "HUB.md": [H1S, DB, DBE, H4, TIE4, RBS, CH4, f"expected {min(rwasks)}-{max(rwasks)} of 11 customers",
               "(sha256 {})".format(__import__("hashlib").sha256((ROOT / "forecast_2026-11-28.md").read_bytes()).hexdigest())],
    "DEMO.md": [H1, H2S, DB, DBE, SW, TIE4, CH4, BUD1, f"did worse: on the same 5 seeds it trails surcharge with protection plus the rewrite in {st_trail} of {sn('hold-sea')} paired runs", US20,
                "they matched {} to {} of {}, and Gemini's protection asks fell to a median of {:g} of 11".format(min(an["score"].values()), max(an["score"].values()), an["of"], amed(an, "gemini-3.8-flash")), "matched {} to {} of {} dated facts".format(min(rw["score"].values()), max(rw["score"].values()), rw["of"]), f"expected {min(rwasks)}-{max(rwasks)} of 11 customers", f"In {sum(f == 0 for f, _ in shock)} of {len(shock)} seeds no other customer followed", f"overtime in {emp['refuse_extra_overtime']} of {emp['rounds']} rounds but never resign", f"every model expected {min(rwasks)} or more of the 11 customers"],
}
# EUR amounts that are case inputs or labelled assumptions, not run results (source in brackets)
FACTS = {"6M",  # growth budget [case background]
         "108k", "183k",  # December service renewals [us_service_contract_renewals.csv]
         "150k", "450k",  # sales-discount assumption per round and x3 [sim.py gm_breakdown]
         "600k",  # US setup assumption; flip threshold is also recomputed above
         "530k",  # Rushholt order US-SEP-2605 value [us_separator_orders_open.csv], the forced shock
         "40k"}  # customs valuation review assumption [sim.py ASSUMPTIONS]
amount = re.compile(r"EUR (\d+(?:\.\d+)?)(M|k)")
bad_seed = ["HUB.md: says 'seeds 1 to 5' (front page is 20 seeds only)"] if "seeds 1 to 5" in (ROOT / "HUB.md").read_text(encoding="utf-8") else []
if "seeds 1 to 5" in (ROOT / "DEMO.md").read_text(encoding="utf-8").split("## Questions")[0]:
    bad_seed.append("DEMO.md: spoken script says 'seeds 1 to 5' (script is 20 seeds only)")
bad = [f"{d}: '{s}' missing" for d, ph in need.items() for s in ph if s not in (ROOT / d).read_text(encoding="utf-8")]
for d in need:  # per doc: an amount must sit in a recomputed phrase of the same doc, or be a listed case fact
    known = {m for s in need[d] for m in ("".join(x) for x in amount.findall(s))} | FACTS
    known |= {v for s in need[d] for v in re.findall(r"(\d+\.\d+M)", s)}
    for v in sorted({"".join(x) for x in amount.findall((ROOT / d).read_text(encoding="utf-8"))} - known):
        bad.append(f"{d}: EUR {v} is neither recomputed nor a listed case fact")
count = re.compile(r"\b\d+(?:(?: to |-)\d+)? of \d+\b")  # reverse pass for "x of y" counts, same idea as the EUR pass
CFACTS = {"3 of 19",  # service renewals lapsed after asking a discount [events_log.csv 2026-06-30]
          "4 of 11"}  # customers asking price protection after the 15% tariff [events_log.csv 2026-10-21]
for d in need:  # per doc: a count must sit in a recomputed phrase of the same doc
    kc = {c for s in need[d] for c in count.findall(s)} | CFACTS
    for c in sorted(set(count.findall((ROOT / d).read_text(encoding="utf-8"))) - kc):
        bad.append(f"{d}: count '{c}' is neither recomputed nor a listed case fact")
bad += bad_seed
syn = latest("synthesis-*.json")  # the brief the UI opens: its compare superlatives must still hold (sim.check_superlatives)
bad += [f"brief: '{x['sentence']}' does not hold in the runs" for x in sim.check_superlatives(syn, latest("ensemble-*.json"), list(xm.values()))]
# guard: the plain surcharge text says "not yet in final assembly"; its true regret superlative must not be dropped as a US-assembly claim
plain = next(m["move_text"] for m in latest("ensemble-*.json")["moves"] if m["move"] == "surcharge-sea")
assert not sim.check_superlatives({"compare": [{"move": plain, "weakness": "The largest worst regret."}]}, latest("ensemble-*.json"), list(xm.values()))
# walk-out card (UI section 7): short lines built from the numbers checked above, so the card cannot drift from them
_e2 = lambda a, b: f"EUR {_e(a)} to {_e(b)}"
WALK = {"decide": [
    ["Decide", f"Do not add the plain surcharge: the largest worst regret of the price moves (EUR {K(_r5['surcharge-sea'])})."],
    ["Fix", f"Rewrite the sales incentive plan in December: today the sales force discounts for US volume in {_ws['all']['discount_runs_before']} of 60 runs, after the rewrite in none."],
    ["Test", "Call the seven customers who did not ask for protection: one yes means surcharge with protection plus the rewrite; seven no means holding prices plus the rewrite."],
    ["Budget", f"Get the real cost of moving the money before choosing a split: the split's edge ({sum(_bs(SPL, 'alt_better'))} of 60 runs) rests on our assumed EUR 250k."]],
  "fetch": [
    ["Cost of one round of US discounting", "Finance", f"The rewrite pays above about {_e2(min(_bv(_ws)), max(_bv(_ws)))} per round with the surcharge, {_e2(min(_bv(_wh)), max(_bv(_wh)))} with prices held. Near zero, holding prices without the rewrite ties it ({_sh(0, _HO)}% against {_sh(0, _F)}% of resamples)."],
    ["What the seven customers say to a 10% surcharge", "Account managers", "One yes: surcharge with protection plus the rewrite. Seven no: holding prices plus the rewrite."],
    ["Cost of moving the budget mid-year", "CFO", f"Shown a EUR 250k cost, the leadership player moves the money in {_sw['hold-sea-cost']['switched'][0]} of 20 runs instead of {_sw['hold-sea-cost']['switched'][1]}."]],
  "trust": [f"Rewound to four moves Vireon really made, every model family expected {min(rwasks)}-{max(rwasks)} of 11 customers to ask for price protection; four did.",
            f"Forcing one side of each chain reaction: {CH4}."]}
(sim.RUNS / "walkout.json").write_text(json.dumps(WALK, indent=1), encoding="utf-8")
total = sum(map(len, need.values()))
print(f"claim check: {total - sum('missing' in b for b in bad)} of {total} phrases match the runs; "
      f"{sum('neither' in b and 'EUR' in b for b in bad)} unexplained EUR amounts, {sum('count' in b for b in bad)} unexplained counts")
print("\n".join(bad))
sys.exit(1 if bad else 0)
