"""Sealed forecast: what every model family expects to happen after each candidate move, written down before it happens.
Zero AI calls.

A reaction goes in when it is robust (in at least robust.ROBUST of the seeds) for that move under all three model families
(seeds 1-5, the folders the write-up cites). Each line settles at the end of its round, so anyone can check it later
against what Vireon and the market actually do. The sha256 of the file goes into the hub submission, whose timestamp seals it.

python seal.py  -> atenos-strategy/forecast_<date>.md, prints its sha256
"""
import hashlib
import time

import robust
import sim

FAM = {"Claude Haiku": "ensemble", "Gemini": "ensemble-gemini-3.8-flash", "DeepSeek": "ensemble-deepseek-v4-flash"}
MOVES = {"hold-sea": "Hold prices, all EUR 6M growth budget to Southeast Asia (the proposal)",
         "surcharge_protect-sea": "10% surcharge, but protect the four customers who asked; EUR 6M to Southeast Asia"}
SETTLE = {"Dec 2026": "31 Dec 2026", "Jan-Feb 2027": "28 Feb 2027", "Mar-Apr 2027": "30 Apr 2027"}
ACTOR = {"sales_org": "Vireon's own sales force", "harbor_ridge": "Harbor Ridge (US distributor)", "us_rivals": "US rivals",
         "us_regulators": "US regulators and public funders", "protect_customers": "the 4 customers who asked for price protection",
         "other_customers": "other customers", "brno_ops": "the Brno plant", "sea_market": "the Southeast Asia hiring market"}


def counts(move):
    """family -> {(round, actor, action): 'seeds/of'} for every reaction seen (robust or not)."""
    per = {}
    for f, d in FAM.items():
        ts = [t for t in robust.load_all(sim.RUNS / d) if t["move"].get("incentives") != "fixed"]
        m = next(x for x in robust.aggregate(ts) if x["move"] == move)
        per[f] = {(r["round"], r["actor"], r["action"]): f'{r["seeds"]}/{r["of"]}' for r in m["reactions"] if ":" not in r["actor"]}
    return per


def agreed(move):
    """(round, actor, action) -> {family: 'seeds/of'} for reactions robust under every family."""
    per = {}
    for f, d in FAM.items():
        ts = [t for t in robust.load_all(sim.RUNS / d) if t["move"].get("incentives") != "fixed"]
        m = next(x for x in robust.aggregate(ts) if x["move"] == move)
        per[f] = {(r["round"], r["actor"], r["action"]): f'{r["seeds"]}/{r["of"]}' for r in m["reactions"]
                  if r["robust"] and ":" not in r["actor"]}
    keys = set.intersection(*(set(v) for v in per.values()))
    return {k: {f: per[f][k] for f in FAM} for k in sorted(keys, key=lambda k: (list(SETTLE).index(k[0]), k[1]))}


def build():
    day = time.strftime("%Y-%m-%d")
    out = [f"# Vireon War Room: sealed forecast of {day}", "",
           "What all three AI model families (Claude Haiku, Gemini, DeepSeek) expect, in at least "
           f"{round(robust.ROBUST * 100)}% of their 5 seeds each, after each candidate move. Each line settles on its date: "
           "check it against Vireon's own records (orders, sales discount log, Harbor Ridge sell-through, Brno hours) or the case world's later releases. Written by `warroom/seal.py` from saved runs (no AI calls); "
           "the sha256 of this file is in the hub submission, whose timestamp seals it.", ""]
    rows = {m: agreed(m) for m in MOVES}
    both = set.intersection(*(set(r) for r in rows.values()))
    out += ["How to read it: \"this move only\" lines test the war game's advice (they differ between the moves); \"under both moves\" lines "
            "only test the world model, since they come true or fail whatever Vireon picks. \"this move only\" means the line misses the 60% bar "
            "under the other move in at least one family, not that it cannot happen there: the last column gives its seeds under the other move, "
            "so a line just under the bar (for example the Southeast Asia hiring line, where both moves send the same EUR 6M) is a weak "
            "difference, not advice. \"accept\" means the customers keep their orders "
            "unchanged, the no-change case. Only the table of the move Vireon actually takes can settle; the other is counterfactual. "
            "The same reaction in two rounds is one forecast held over time, not two independent ones.", ""]
    for move, text in MOVES.items():
        other = counts(next(m for m in MOVES if m != move))
        own = sum(k not in both for k in rows[move])
        out += [f"## If Vireon chooses: {text} ({len(rows[move])} lines, {own} this move only)", "",
                "| Settles by | Who | Does what | Seeds (Haiku, Gemini, DeepSeek) | Tests | Under the other move |", "|---|---|---|---|---|---|"]
        out += [f"| {SETTLE[r]} | {ACTOR.get(a, a)} | {act.replace('_', ' ')} | {', '.join(v.values())} | {'under both moves' if (r, a, act) in both else 'this move only'} | {', '.join(other[f].get((r, a, act), '0/5') for f in FAM)} |"
                for (r, a, act), v in rows[move].items()]
        out.append("")
    return day, "\n".join(out)


if __name__ == "__main__":
    day, text = build()
    p = sim.RUNS.parent.parent / f"forecast_{day}.md"
    p.write_text(text, encoding="utf-8", newline="\n")
    print(p.name, "sha256", hashlib.sha256(p.read_bytes()).hexdigest())
