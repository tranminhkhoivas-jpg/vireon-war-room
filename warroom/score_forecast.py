"""Score the sealed forecast against what really happened. Zero AI calls.

1. Refuses to run unless the forecast file still has the sha256 published in HUB.md (so nobody edits lines after the fact).
2. Lines are numbered per move table: H1.. (hold prices), S1.. (surcharge with protection).
3. Outcomes: a CSV `line,came_true` (came_true = yes / no / blank for not yet known). Without it, writes a blank template.
4. Prints hits for "this move only" lines (tests the advice) and "under both moves" lines (tests the world model) separately,
   for the table of the move Vireon actually took (the other table is counterfactual and cannot settle).

python score_forecast.py --move hold [--outcomes outcomes.csv] [--as-of 2027-02-28]
"""
import argparse
import csv
import datetime as dt
import hashlib
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FORECAST = ROOT / "forecast_2026-11-28.md"


def published_hash():
    m = re.search(r"forecast_2026-11-28\.md` \(sha256 ([0-9a-f]{64})\)", (ROOT / "HUB.md").read_text(encoding="utf-8"))
    return m.group(1) if m else None


def lines(text):
    """[(id, settles date, who, what, tests)] from the two move tables."""
    out, tag, n = [], None, 0
    for ln in text.splitlines():
        if ln.startswith("## If Vireon chooses:"):
            tag, n = ("H" if ln.startswith("## If Vireon chooses: Hold") else "S"), 0
        elif tag and re.match(r"\| \d", ln):
            c = [x.strip() for x in ln.strip("|").split("|")]
            n += 1
            out.append((f"{tag}{n}", dt.datetime.strptime(c[0], "%d %b %Y").date(), c[1], c[2], c[4]))
    return out


def score(ls, outcomes, move, as_of):
    res = {}
    for i, d, who, what, tests in ls:
        if not i.startswith(move) or d > as_of:
            continue
        v = outcomes.get(i, "").strip().lower()
        r = res.setdefault(tests, {"settled": 0, "true": 0, "unknown": 0})
        if v in ("yes", "no"):
            r["settled"] += 1
            r["true"] += v == "yes"
        else:
            r["unknown"] += 1
    return res


def demo():
    t = ("## If Vireon chooses: Hold prices\n| 31 Dec 2026 | a | accept | x | this move only | y |\n"
         "| 28 Feb 2027 | b | cancel | x | under both moves | y |\n## If Vireon chooses: 10% surcharge\n| 31 Dec 2026 | c | accept | x | this move only | y |\n")
    ls = lines(t)
    assert [x[0] for x in ls] == ["H1", "H2", "S1"]
    r = score(ls, {"H1": "yes", "H2": "no"}, "H", dt.date(2027, 3, 1))
    assert r == {"this move only": {"settled": 1, "true": 1, "unknown": 0}, "under both moves": {"settled": 1, "true": 0, "unknown": 0}}
    assert score(ls, {"H1": "yes"}, "H", dt.date(2027, 1, 1))["this move only"]["true"] == 1 and "under both moves" not in score(ls, {}, "H", dt.date(2027, 1, 1))


if __name__ == "__main__":
    demo()
    ap = argparse.ArgumentParser()
    ap.add_argument("--move", choices=["hold", "surcharge_protect"], required=True, help="the move Vireon actually took")
    ap.add_argument("--outcomes", help="CSV line,came_true; omitted: writes forecast_outcomes_template.csv")
    ap.add_argument("--as-of", default=dt.date.today().isoformat(), help="only lines settled by this date count")
    a = ap.parse_args()
    data = FORECAST.read_bytes()
    h = hashlib.sha256(data).hexdigest()
    if h != published_hash():
        sys.exit(f"refused: {FORECAST.name} sha256 {h[:8]} does not match the hash published in HUB.md")
    ls = lines(data.decode("utf-8"))
    if not a.outcomes:
        p = ROOT / "forecast_outcomes_template.csv"
        with p.open("w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["line", "settles_by", "who", "does_what", "tests", "came_true"])
            w.writerows([[i, d.isoformat(), who, what, tests, ""] for i, d, who, what, tests in ls])
        print("hash ok;", len(ls), "lines; template written:", p.name)
        raise SystemExit
    with open(a.outcomes, newline="", encoding="utf-8") as f:
        oc = {r["line"]: r.get("came_true", "") for r in csv.DictReader(f)}
    for tests, r in score(ls, oc, "H" if a.move == "hold" else "S", dt.date.fromisoformat(a.as_of)).items():
        print(f"{tests}: {r['true']} of {r['settled']} settled lines came true ({r['unknown']} due but not yet recorded)")
