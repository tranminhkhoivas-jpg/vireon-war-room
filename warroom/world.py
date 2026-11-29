"""Vireon world model: loads the case CSVs, computes numbers in code (never by the LLM).

Every fact carries a source (file + row key) so each AI actor reaction can be traced to data.
"""
import copy
import csv
import datetime as dt
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "Vireon-mock-data" / "vireon-data"
TODAY = dt.date(2026, 11, 23)
COMMISSION = 0.23          # Harbor Ridge commission on list value (company_profile.csv)
BRNO_MAX = 500  # 12 fitters gave 480 h/week in Sep 2026 (brno_assembly_hours_weekly.csv); line ceiling with temps (assumption)
SERVICE_GM = 8.096895 / 17.887791  # US lifecycle service gross margin, Dec25-Nov26 (revenue_margin_monthly.csv)

# Rounds of the simulation (case time). Each round is one stretch of the calendar.
ROUNDS = [
    {"n": 1, "label": "Dec 2026", "start": dt.date(2026, 12, 1), "end": dt.date(2026, 12, 31)},
    {"n": 2, "label": "Jan-Feb 2027", "start": dt.date(2027, 1, 1), "end": dt.date(2027, 2, 28)},
    {"n": 3, "label": "Mar-Apr 2027", "start": dt.date(2027, 3, 1), "end": dt.date(2027, 4, 30)},
]

# Explicit modelling assumptions (shown in the UI; not in the case data).
ASSUMPTIONS = {
    "remaining_share": {"in final assembly": 0.2, "in assembly": 0.5, "scheduled": 1.0},
    "us_assembly_dutiable_share": 0.55,   # duty on imported kits only if final assembly moves to the US
    "us_assembly_ready": dt.date(2027, 2, 15),
    "us_assembly_setup_eur": 600_000,
    "overtime_hours": 30, "reassign_hours": 60, "temp_hours": 40,
    "sea_hires_planned": 12,              # EUR 2.5M sales expansion (spearhead_budget.csv) at ~EUR 0.2M per seller
}


def _read(name):
    with open(DATA / name, encoding="utf-8") as f:
        return list(csv.DictReader(f))


def _d(s):
    return dt.date.fromisoformat(s[:10])


def load():
    """Raw tables used by the model."""
    t = {n: _read(n + ".csv") for n in [
        "us_separator_orders_open", "us_service_contract_renewals", "brno_assembly_hours_weekly",
        "incentive_plan_2027", "instruments", "instrument_readings", "decisions", "assumptions",
        "us_lost_deals_price_share_monthly", "us_tariffs_end_probability_daily", "spearhead_budget",
        "tariff_schedule", "events_log", "customers", "us_pipeline_deals", "dosing_pump_market_annual",
        "spearhead_market_comparison", "people"]}
    return t


def initial_state(t, move):
    """World state on 2026-11-23 plus the chosen move.

    move = {"tariff": hold|surcharge|surcharge_protect|us_assembly, "surcharge_pct": 10,
            "spearhead": sea|us|split}
    """
    orders = []
    for r in t["us_separator_orders_open"]:
        orders.append({
            "id": r["order_id"], "customer_id": r["customer_id"], "customer": r["customer_name"],
            "segment": r["segment"], "list": float(r["order_value_eur_list"]),
            "cogs": float(r["cost_of_goods_ex_duty_eur"]), "hours": float(r["assembly_hours_planned"]),
            "status": r["status"], "ship": r["planned_ship_date"],
            "protection_asked": r["price_protection_requested"] == "yes",
            "surcharge": 0.0, "state": "open", "delay_weeks": 0,
        })
    # Service contracts whose renewal falls in the window (open Q4 2026 + Q1/Q2 2027 anniversaries one year on).
    renewals = []
    for r in t["us_service_contract_renewals"]:
        if r["quarter"] == "2026-Q4" and r["outcome"] in ("not yet due", "in negotiation"):
            renewals.append({"contract": r["contract_id"], "customer_id": r["customer_id"], "customer": r["customer_name"],
                             "due": r["anniversary_date"], "value": float(r["annual_value_eur"]),
                             "state": "at risk" if r["outcome"] == "in negotiation" else "due"})
        if r["quarter"] in ("2026-Q1", "2026-Q2") and r["outcome"] == "renewed at list price":
            d = _d(r["anniversary_date"])
            renewals.append({"contract": r["contract_id"], "customer_id": r["customer_id"], "customer": r["customer_name"],
                             "due": d.replace(year=2027).isoformat(), "value": float(r["annual_value_eur"]), "state": "due"})
    brno = t["brno_assembly_hours_weekly"][-1]
    lop = t["us_lost_deals_price_share_monthly"]
    s = {
        "move": move, "round": 0, "date": TODAY.isoformat(),
        "duty_pct": 15.0, "tariff_end_prob": float(t["us_tariffs_end_probability_daily"][-1]["probability_pct"]),
        "orders": orders, "renewals": renewals,
        "brno_us_hours_week": float(brno["assembly_hours_us_orders"]), "brno_fitters_us": int(brno["fitters_on_us_orders"]),
        "brno_extra": [],  # list of {"hours": h, "from": iso date}
        "hr_commission": COMMISSION, "hr_stance": "normal",
        "lost_on_price_pct": float([r for r in lop if r["period_status"] == "closed"][-1]["price_share_pct"]),
        "us_win_factor": 1.0,
        "sea": {"budget_m": {"sea": 6.0, "us": 0.0, "split": 3.0}[move["spearhead"]],
                "hires_planned": 0, "hires_made": 0, "distributor_terms": "standard", "rival_pressure": 0},
        "us_spend_m": {"sea": 0.0, "us": 6.0, "split": 3.0}[move["spearhead"]],
        "costs": [], "incentives_changed": move.get("incentives") == "fixed",  # costs: [label, eur] items, all indicative
        "pending": [],   # demands waiting for a company answer
        "flags": [],     # execution risks raised by actors
        "log": [],
    }
    s["sea"]["hires_planned"] = round(ASSUMPTIONS["sea_hires_planned"] * s["sea"]["budget_m"] / 6.0)
    if move["tariff"] == "surcharge":
        for o in orders:
            if o["status"] != "in final assembly":
                o["surcharge"] = move.get("surcharge_pct", 10) / 100
    elif move["tariff"] == "surcharge_protect":
        for o in orders:
            if o["status"] != "in final assembly" and not o["protection_asked"]:
                o["surcharge"] = move.get("surcharge_pct", 10) / 100
    elif move["tariff"] == "us_assembly":
        s["costs"].append(["US final-assembly setup (assumption)", ASSUMPTIONS["us_assembly_setup_eur"]])
    return s


# ---------- numbers (all deterministic) ----------

def order_margin(o, s):
    """Margin on one order: Vireon invoices DDP at list(+surcharge); commission on invoiced value; duty on customs value."""
    inv = o["list"] * (1 + o["surcharge"])
    duty_rate = s["duty_pct"] / 100
    if s["move"]["tariff"] == "us_assembly" and o["ship"] >= ASSUMPTIONS["us_assembly_ready"].isoformat():
        duty_rate *= ASSUMPTIONS["us_assembly_dutiable_share"]
    net = inv * (1 - s["hr_commission"])
    m = net - o["cogs"] - inv * duty_rate
    return net, m


def brno_schedule(s):
    """Assemble orders in ship-date order with the weekly US hours available; return finish date per order."""
    week = TODAY
    remaining = []
    for o in sorted(s["orders"], key=lambda o: o["ship"]):
        if o["state"] in ("cancelled",):
            continue
        if s["move"]["tariff"] == "us_assembly" and o["ship"] >= ASSUMPTIONS["us_assembly_ready"].isoformat():
            share = ASSUMPTIONS["remaining_share"][o["status"]] * 0.5  # final assembly in the US halves Brno work
        else:
            share = ASSUMPTIONS["remaining_share"][o["status"]]
        remaining.append([o, o["hours"] * share])
    finish = {}
    i = 0
    while i < len(remaining) and week < dt.date(2027, 12, 31):
        cap = min(BRNO_MAX, s["brno_us_hours_week"] + sum(x["hours"] for x in s["brno_extra"] if x["from"] <= week.isoformat()))
        while cap > 0 and i < len(remaining):
            take = min(cap, remaining[i][1])
            remaining[i][1] -= take
            cap -= take
            if remaining[i][1] <= 0.01:
                finish[remaining[i][0]["id"]] = week + dt.timedelta(days=6)
                i += 1
        week += dt.timedelta(days=7)
    return finish


def metrics(s):
    finish = brno_schedule(s)
    live = [o for o in s["orders"] if o["state"] != "cancelled"]
    net = mar = 0.0
    late = []
    for o in live:
        n, m = order_margin(o, s)
        net += n
        mar += m
        f = finish.get(o["id"])
        slip = 0 if f is None else max(0, (f - _d(o["ship"])).days // 7)
        o["delay_weeks"] = slip
        if slip > 0:
            late.append({"id": o["id"], "customer": o["customer"], "weeks": slip})
    lost_orders = [o for o in s["orders"] if o["state"] == "cancelled"]
    svc_lost = sum(r["value"] for r in s["renewals"] if r["state"] == "lapsed")
    svc_risk = sum(r["value"] for r in s["renewals"] if r["state"] == "at risk")
    # Indicative 12-month gross-margin effect vs the case baseline (hold prices, nothing lost):
    base = sum(order_margin(dict(o, surcharge=0.0), dict(s, hr_commission=COMMISSION, duty_pct=15.0, move={"tariff": "hold"}))[1]
               for o in s["orders"])
    one_off = sum(c[1] for c in s["costs"])
    gm_delta = (mar - base) - svc_lost * SERVICE_GM - one_off
    breakdown = [["Margin on open orders vs hold", round(mar - base)], ["Service gross margin lost", -round(svc_lost * SERVICE_GM)]]
    agg = {}
    for c in s["costs"]:
        agg[c[0]] = agg.get(c[0], 0) + c[1]
    breakdown += [[k, -round(v)] for k, v in agg.items()]
    return {
        "open_orders_margin_eur": round(mar), "open_orders_margin_pct": round(100 * mar / net, 1) if net else 0,
        "orders_cancelled": len(lost_orders), "orders_cancelled_eur": round(sum(o["list"] for o in lost_orders)),
        "late_orders": late, "brno_us_hours_week": min(BRNO_MAX, s["brno_us_hours_week"] + sum(x["hours"] for x in s["brno_extra"])),
        "service_lost_eur": round(svc_lost), "service_at_risk_eur": round(svc_risk),
        "lost_on_price_pct": round(s["lost_on_price_pct"], 1), "us_win_factor": round(s["us_win_factor"], 2),
        "duty_pct": s["duty_pct"], "tariff_end_prob": s["tariff_end_prob"],
        "sea_hires": f'{s["sea"]["hires_made"]}/{s["sea"]["hires_planned"]}', "sea_hires_made": s["sea"]["hires_made"],
        "gm_effect_12m_eur": round(gm_delta), "gm_breakdown": breakdown,
    }


def tripwires(s, m):
    """The case's own instruments (instruments.csv), re-read on the simulated state."""
    out = []
    brno = m["brno_us_hours_week"]
    out.append({"id": "brno-assembly-hours", "value": brno, "unit": "h/week",
                "status": "holding" if brno >= 400 else ("weakened" if brno >= 300 else "not holding"),
                "fires": brno < 400, "rule": "Revisit Brno decision below 400 h/week"})
    # Q4 2026 so far (us_service_contract_renewals.csv): 9 renewed at list, 1 lapsed; plus simulated outcomes.
    done = [r for r in s["renewals"] if r["state"] in ("lapsed", "renewed", "renewed at discount")]
    ren = 100 * (9 + sum(1 for r in done if r["state"] != "lapsed")) / (10 + len(done))
    if True:
        out.append({"id": "renewals", "value": round(ren), "unit": "%",
                    "status": "holding" if ren >= 90 else ("weakened" if ren >= 80 else "not holding"),
                    "fires": ren < 90, "rule": "Revisit renewal pricing below 90%"})
    out.append({"id": "us-duty-rate", "value": s["duty_pct"], "unit": "%",
                "status": "holding" if s["duty_pct"] >= 12 else ("weakened" if s["duty_pct"] >= 6 else "not holding"),
                "fires": s["duty_pct"] < 5, "rule": "Revisit spearhead if duty below 5%"})
    out.append({"id": "tariffs-end-probability", "value": s["tariff_end_prob"], "unit": "%",
                "status": "holding" if s["tariff_end_prob"] < 40 else ("weakened" if s["tariff_end_prob"] < 70 else "not holding"),
                "fires": s["tariff_end_prob"] > 70, "rule": "Revisit spearhead above 70%"})
    out.append({"id": "lost-on-price", "value": m["lost_on_price_pct"], "unit": "%",
                "status": "holding" if m["lost_on_price_pct"] >= 35 else ("weakened" if m["lost_on_price_pct"] >= 25 else "not holding"),
                "fires": m["lost_on_price_pct"] < 20, "rule": "Revisit spearhead below 20%"})
    return out


def clone(s):
    return copy.deepcopy(s)


# ---------- the scan: couplings the data already shows, before any AI ----------

def scan(t):
    """Cross-file facts a 1-2 meeting leadership team is likely to miss. Pure code, each with its sources."""
    out = []
    orders = t["us_separator_orders_open"]
    ren = {r["customer_id"]: r for r in t["us_service_contract_renewals"] if r["quarter"] == "2026-Q4"}
    linked = [(o, ren[o["customer_id"]]) for o in orders
              if o["price_protection_requested"] == "yes" and o["customer_id"] in ren and ren[o["customer_id"]]["outcome"] == "not yet due"]
    if linked:
        out.append({"id": "protection-meets-renewal", "severity": "high",
                    "title": f"{len(linked)} of the 4 price-protection customers also renew service contracts in December",
                    "detail": "; ".join(f'{o["customer_name"]}: order {o["order_id"]} EUR {int(float(o["order_value_eur_list"])):,}, service renewal {r["anniversary_date"]} EUR {int(float(r["annual_value_eur"])):,}/yr' for o, r in linked)
                              + ". A surcharge decision on the order is also a renewal decision on the most profitable US line (service gross margin "
                              + f"{SERVICE_GM*100:.0f}% vs separators). Q4 renewals already show 1 lapse and 1 open discount request.",
                    "sources": ["us_separator_orders_open.csv", "us_service_contract_renewals.csv", "revenue_margin_monthly.csv"]})
    b = t["brno_assembly_hours_weekly"]
    last3 = [f'{int(x["assembly_hours_us_orders"])} ({x["basis"]} w/c {x["week_start"]})' for x in b[-3:]]
    rd = [r for r in t["instrument_readings"] if r["instrument_id"] == "brno-assembly-hours"][-1]
    need = sum(float(o["assembly_hours_planned"]) for o in orders)
    out.append({"id": "brno-tripwire-silent", "severity": "high",
                "title": f"Brno tripwire has already fired, but the instrument still reads {rd['value']} ({rd['outcome']})",
                "detail": f"US assembly hours since the first fitter left: {', '.join(last3)}: two actuals and this week's plan, all below the 400 h tripwire. "
                          f"Last instrument reading {rd['value']} on {rd['read_at']}. The 11 open orders plan {int(need):,} assembly hours.",
                "sources": ["brno_assembly_hours_weekly.csv", "instrument_readings.csv", "instruments.csv", "us_separator_orders_open.csv"]})
    inc = {r["component"]: r["terms"] for r in t["incentive_plan_2027"]}
    out.append({"id": "incentives-point-west", "severity": "high",
                "title": "Every 2027 incentive pays for the Americas, while the proposal bets on Southeast Asia",
                "detail": f"Sales director: {inc['Sales leadership bonus']}; {inc['US entry bonus']}. Regional teams: {inc['New-market accelerator']}. "
                          f"SEA: {inc['Southeast Asia quotas']}; new SEA hires: {inc['Southeast Asia new hires']}. Executives: {inc['Executive long-term incentive']}. "
                          f"Plan review: {inc['Review']} - so it must be fixed in this December review or it holds for all of 2027.",
                "sources": ["incentive_plan_2027.csv", "decisions.csv"]})
    out.append({"id": "rebate-from-growth-budget", "severity": "medium",
                "title": "Harbor Ridge's growth rebate is paid from the same international growth budget",
                "detail": f"{inc['Distributor rebate']}. A US recovery would pull money from the EUR 6M spearhead pot, and the distributor gains nothing from Vireon's Southeast Asia push.",
                "sources": ["incentive_plan_2027.csv", "harbor_ridge_monthly.csv", "spearhead_budget.csv"]})
    p = t["us_tariffs_end_probability_daily"]
    out.append({"id": "revisit-trigger-vs-lockin", "severity": "medium",
                "title": f"The proposal's own revisit trigger has a {p[-1]['probability_pct']}% market-implied chance of firing within 12 months",
                "detail": "If US tariffs end, the duty-rate trigger (<5%) fires after the EUR 6M, hires and distributor contracts are committed, "
                          "and incentives cannot change until the next fiscal year. The proposal names the trigger but no pre-agreed response.",
                "sources": ["us_tariffs_end_probability_daily.csv", "instruments.csv", "decisions.csv", "incentive_plan_2027.csv"]})
    lop = {r["month"]: float(r["price_share_pct"]) for r in t["us_lost_deals_price_share_monthly"]}
    ev = t["events_log"]
    sur = [e for e in ev if e["category"] == "pricing" and "surcharge" in e["event"]]
    riv = [e for e in ev if e["category"] == "competitor" and "raise list prices" in e["event"] and e["date"] < "2026"]
    if sur and riv:
        pre = [lop[m] for m in ("2025-01", "2025-02", "2025-03", "2025-04")]
        post = [lop[m] for m in ("2025-06", "2025-07", "2025-08", "2025-09", "2025-10")]
        out.append({"id": "surcharge-tried-before", "severity": "high",
                    "title": "Vireon has run the surcharge experiment before, on US pumps in 2025",
                    "detail": "; ".join(f'{e["date"]}: {e["event"]}' for e in sur + riv)
                              + f". US lost-on-price share: {min(pre):g}-{max(pre):g}% in Jan-Apr 2025, {lop['2025-05']:g}% in May (tariff in force, no surcharge yet), "
                              f"{min(post):g}-{max(post):g}% in Jun-Oct 2025 with the surcharge. Local rivals raised prices rather than undercut. "
                              "Caveat: pumps, not separators, and the tariff and the surcharge arrived a month apart, so this history cannot separate their effects.",
                    "sources": ["events_log.csv", "us_lost_deals_price_share_monthly.csv"]})
    return out
