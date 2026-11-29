"""Strategic Response Simulation for Vireon.

Loop per round: AI actors react (in parallel, each sees only what it would see) -> referee applies
effects in code (numbers never come from the LLM, overly aggressive moves are downgraded) ->
surprise events (seeded, probabilities from case data) -> Vireon responds -> next round.
After the last round a synthesis turns the log into plans, contingencies, decision points, risks, signals.

CLI:  python sim.py --tariff surcharge --spearhead sea [--seed 7] [--pct 10] [--rounds 3]   (the AI leadership picks each round)
"""
import argparse
import concurrent.futures as cf
import contextvars
import datetime as dt
import json
import random
import re
import time
from pathlib import Path

import os
import urllib.error
import urllib.request

import world as W

ROOT = Path(__file__).resolve().parents[2]
RUNS = Path(__file__).resolve().parent / "runs"
ACTOR_MODEL = "anthropic/claude-haiku-5.5"
SYNTH_MODEL = "anthropic/claude-sonnet-5.5"

MOVE_TEXT = {
    "hold": "Hold US list prices on separators and absorb the 15% tariff in the margin.",
    "surcharge": "Add a {pct}% tariff surcharge to every US separator order not yet in final assembly.",
    "surcharge_protect": "Add a {pct}% surcharge to US separator orders, but honour price protection for the 4 customers who asked.",
    "us_assembly": "Bring US final assembly forward: from mid-February 2027 separators get final assembly in the US (duty only on imported kits).",
}
SPEAR_TEXT = {
    "sea": "Put the whole EUR 6M 2027 spearhead budget into Southeast Asia (the sales director's proposal).",
    "us": "Make the US the 2027 spearhead market with the EUR 6M budget.",
    "split": "Split the EUR 6M spearhead budget: EUR 3M Southeast Asia, EUR 3M US.",
}


def move_text(move):
    return (MOVE_TEXT[move["tariff"]].format(pct=move.get("surcharge_pct", 10)) + " " + SPEAR_TEXT[move["spearhead"]]
            + (" Plus: the 2027 incentive plan is rewritten in the December review to pay for the spearhead." if move.get("incentives") == "fixed" else "")
            + (" Committed now, before any reaction: " + "; ".join(COMPANY_ACTIONS[x] for x in move["precommit"]) + "." if move.get("precommit") else ""))


# ---------------- LLM ----------------

class NoKey(RuntimeError):
    pass


def _key():
    """OPENROUTER_API_KEY from the environment, else from the project root .env. Replays need no key."""
    k = os.environ.get("OPENROUTER_API_KEY")
    env = ROOT / ".env"
    if not k and env.exists():
        for line in env.read_text(encoding="utf-8").splitlines():
            if line.startswith("OPENROUTER_API_KEY="):
                k = line.split("=", 1)[1].strip().strip('"')
    if not k:
        raise NoKey("No OpenRouter key: set OPENROUTER_API_KEY (environment or project-root .env) to play live. "
                    "Without a key, use Replay a saved run and open a saved brief.")
    return k


USAGE = {"calls": 0, "cost": 0.0}  # process total
RUN_USAGE = contextvars.ContextVar("run_usage", default=None)  # this run only, also across its actor threads


def llm(system, user, model=ACTOR_MODEL, max_tokens=900, temperature=0.8, effort="low"):
    # Reasoning tokens count against max_tokens: give room for both.
    body = {"model": model, "max_tokens": max_tokens + 2500, "temperature": temperature, "reasoning": {"effort": effort},
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            "response_format": {"type": "json_object"}, "usage": {"include": True}}
    key = _key()  # fail fast, no retries, when there is no key
    last = None
    for attempt in range(3):
        try:
            req = urllib.request.Request("https://openrouter.ai/api/v1/chat/completions", data=json.dumps(body).encode(),
                                         headers={"Authorization": "Bearer " + key, "Content-Type": "application/json"})
            try:
                with urllib.request.urlopen(req, timeout=120) as r:
                    j = json.loads(r.read())
            except urllib.error.HTTPError as e:  # OpenRouter puts the reason in the JSON body
                j = json.loads(e.read() or b"{}")
            if "choices" not in j:
                raise RuntimeError(str(j.get("error", j))[:300])
            for u in (USAGE, RUN_USAGE.get() or {}):  # ponytail: unlocked +=, a lost count under thread races only skews the log
                u["calls"] = u.get("calls", 0) + 1
                u["cost"] = u.get("cost", 0.0) + float((j.get("usage") or {}).get("cost") or 0)
            txt = j["choices"][0]["message"]["content"] or ""
            m = re.search(r"\{.*\}", txt, re.S)
            if not m:
                raise RuntimeError("no JSON in reply (finish: %s)" % j["choices"][0].get("finish_reason"))
            return json.loads(m.group(0))
        except Exception as e:  # retry on network / parse errors
            last = e
            time.sleep(1.5 * (attempt + 1))
    raise RuntimeError(f"LLM failed: {last}")


# ---------------- actors ----------------

def _orders_view(s, only=None):
    out = []
    for o in s["orders"]:
        if only and o["id"] not in only:
            continue
        out.append(f'{o["id"]} {o["customer"]} ({o["segment"]}) list EUR {int(o["list"]):,}, status {o["status"]}, '
                   f'ship {o["ship"]}, surcharge {int(o["surcharge"]*100)}%, state {o["state"]}'
                   + (f', running {o["delay_weeks"]} weeks late' if o["delay_weeks"] else "")
                   + (", asked for price protection" if o["protection_asked"] else ""))
    return out


def _renewals_view(s, cids=None):
    return [f'{r["contract"]} {r["customer"]} renewal due {r["due"]}, EUR {int(r["value"]):,}/yr, state {r["state"]}'
            for r in s["renewals"] if cids is None or r["customer_id"] in cids]


PROTECT = ["US-SEP-2601", "US-SEP-2603", "US-SEP-2604", "US-SEP-2605"]

# Counterfactual plan (incentive_plan_2027.csv rewritten in the December review to pay for the spearhead). Without this the
# sales actor kept reading the old plan line by line and ignored a one-line "plan changed" note.
FIXED_PLAN = [
    "The 2027 incentive plan was REWRITTEN in the December review (replaces incentive_plan_2027.csv):",
    "Sales leadership bonus (Sales director): 60% on the spearhead region's bookings growth, 40% on group bookings growth; US bookings count only in the group share",
    "New-market accelerator (regional sales teams): 1.5x commission on bookings in the spearhead region",
    "Spearhead new hires: standard commission from day one",
    "Executive long-term incentive (leadership team): spearhead revenue counts toward vesting",
    "US entry bonus and the Harbor Ridge rebate are unchanged",
]


ACTORS = [
    {"id": "harbor_ridge", "name": "Harbor Ridge (US distributor)", "side": "outside",
     "persona": "You are the owner of Harbor Ridge, Vireon's exclusive US distributor. You earn a 23% commission on list value plus a 3% "
                "rebate on US volume growth that has paid almost nothing since the tariffs. You also sell local US brands. You care about "
                "your own margin, keeping customers happy and not wasting sales effort on a brand that loses on price.",
     "actions": {"push_vireon": "Push Vireon harder in the field", "hold_course": "Keep current effort",
                 "shift_to_local_brands": "Quietly steer new deals to local US brands",
                 "demand_margin_support": "Demand a higher commission or a price-support fund to sell through the surcharge",
                 "escalate_customer_complaints": "Relay customer anger to Vireon leadership and stall"},
     "facts": lambda s: [
         "Lost US deals with price as reason: 43% over 12 months to Oct 2026, 30% in Oct (us_lost_deals_price_share_monthly.csv)",
         "Local rivals Tallgrass Pump Works (2nd US plant, 8-week lead times since May 2026), Bramwell Fluid Controls, Keelson Metering (events_log.csv, us_pipeline_deals.csv)",
         "Quarterly growth rebate mostly zero since US volume fell (harbor_ridge_monthly.csv)",
         "Vireon's 2027 plan pays your rebate from its international growth budget (incentive_plan_2027.csv)",
     ] + _orders_view(s)},
    {"id": "protect_customers", "name": "The 4 customers who asked for price protection", "side": "outside",
     "persona": "You speak for the four US customers with open separator orders who asked Vireon for price protection: Juniper Reach Poultry "
                "Processing, Brindlemoor Regional Water Utility, Juniper Reach Wastewater Commission, Rushholt Produce Packers. Utilities "
                "answer to boards and budgets; food processors to plant schedules. You compare Vireon with local suppliers. Decide per order.",
     "per_order": True,
     "actions": {"accept": "Accept the terms", "ask_protection": "Formally insist on price protection", "delay": "Delay the order",
                 "cancel": "Cancel (only possible for orders still 'scheduled')", "tie_service": "Tie your service contract renewal to price relief"},
     "facts": lambda s: _orders_view(s, PROTECT) + _renewals_view(s, {o["customer_id"] for o in s["orders"] if o["id"] in PROTECT})},
    {"id": "other_customers", "name": "The other 7 open-order customers", "side": "outside",
     "persona": "You speak for the seven other US customers with open separator orders. You did not ask for price protection, but you hear "
                "from Harbor Ridge and peers what others get. Decide per order.",
     "per_order": True,
     "actions": {"accept": "Accept the terms", "ask_protection": "Now ask for price protection too", "delay": "Delay the order",
                 "cancel": "Cancel (only possible for orders still 'scheduled')", "tie_service": "Tie your service contract renewal to price relief"},
     "facts": lambda s: _orders_view(s, [o["id"] for o in s["orders"] if o["id"] not in PROTECT])
                         + _renewals_view(s, {o["customer_id"] for o in s["orders"] if o["id"] not in PROTECT})},
    {"id": "us_rivals", "name": "US local rivals (Tallgrass, Bramwell, Keelson)", "side": "outside",
     "persona": "You are the commercial leads of Vireon's US local rivals: Tallgrass Pump Works (second US plant, 8-week lead times), "
                "Bramwell Fluid Controls and Keelson Metering. You pay no EU tariff. You watch Vireon's pricing, lead times and service gaps.",
     "actions": {"undercut_price": "Cut prices on deals where Vireon competes", "lead_time_offer": "Offer fast delivery to Vireon customers facing delays or surcharges",
                 "target_service": "Offer cheaper local service to Vireon's service customers", "hold": "Hold prices and wait"},
     "facts": lambda s: ["Rivals beat Vireon in 164 lost US deals since Dec 2024 (us_pipeline_deals.csv)",
                         "Local US makers raised list prices ~1.5% (Jul 2025) and ~2% (Mar 2026) (events_log.csv)",
                         "Some US service customers switched to local service providers in 2025 (us_service_contract_renewals.csv)"]
                        + _orders_view(s)},
    {"id": "us_regulators", "name": "US regulators and public funders (federal water funding, customs, municipal procurement)", "side": "outside",
     "persona": "You speak for the US public side Vireon's move runs into: officials who run federal water-infrastructure funding and its "
                "Build America, Buy America rules, municipal procurement officers at utilities, and customs officers who check the declared "
                "value of imports. You do not target Vireon; you apply rules when a case crosses your desk, and you react to visibility. In most two-month windows nothing new crosses your desk.",
     "actions": {"no_change": "Nothing crosses your desk; no new scrutiny",
                 "buy_america_enforcement": "A federally funded utility project enforces Buy America on manufactured equipment; EU-built units need a waiver",
                 "customs_valuation_review": "Customs reviews the declared value of Vireon's delivered-duty-paid imports",
                 "waiver_window": "A waiver or product-exclusion window opens that Vireon could apply for"},
     "facts": lambda s: [
         f'{sum(1 for o in s["orders"] if o["segment"] == "Water utility" and o["state"] != "cancelled")} of the open separator orders are for '
         "water utilities, which often use federal infrastructure funding (us_separator_orders_open.csv, customers.csv)",
         "Vireon invoices US customers delivered duty paid, so it is the importer of record (us_separator_orders_open.csv)",
         ("Vireon is bringing US final assembly forward (assumption: ready mid-February 2027)." if s["move"]["tariff"] == "us_assembly"
          else "All US separators are built in Brno, Czechia (sites.csv)"),
     ]},
    {"id": "brno_ops", "name": "Brno plant (COO Aino Niemi's operations)", "side": "inside",
     "persona": "You are the Brno plant manager reporting to COO Aino Niemi. Brno assembles all US separator orders. Two fitters left in "
                "November; the decision rests on at least 400 US assembly hours a week. You protect your people and your delivery promises.",
     "actions": {"overtime": "Run overtime on US orders", "reassign_from_eu": "Move fitters from European orders to US orders",
                 "temp_hire": "Hire temporary fitters (6 weeks to productive)", "accept_slip": "Accept that some US orders slip"},
     "facts": lambda s: [f'US assembly hours now {W.metrics(s)["brno_us_hours_week"]:.0f}/week; tripwire 400 (instruments.csv)',
                         "Nov 2026: actuals 372 and 368 h/week, this week's plan 376 h (brno_assembly_hours_weekly.csv); instrument still reads 410 (instrument_readings.csv)",
                         "The 11 open orders plan 8,120 assembly hours in total (us_separator_orders_open.csv)"]
                        + [f'{x["id"]} {x["customer"]} {x["weeks"]} weeks late' for x in W.metrics(s)["late_orders"]]},
    {"id": "sales_org", "name": "Vireon sales organisation (sales director and regional teams)", "side": "inside",
     "persona": "You are Vireon's sales organisation: the sales director who wrote the Southeast Asia proposal and the regional sales teams. "
                "You act on how you are actually paid in 2027, even when that contradicts the official strategy. Be honest about incentives.",
     "actions": {"comply_with_plan": "Execute the leadership's plan as decided", "push_us_volume_discounts": "Discount to book US volume",
                 "slow_walk_sea_hiring": "Let Southeast Asia hiring drift", "lobby_to_reverse": "Lobby leadership to change the spearhead choice"},
     "facts": lambda s: (FIXED_PLAN if s["incentives_changed"] else
                         [f'{r["component"]} ({r["who"]}): {r["terms"]}' for r in W.load()["incentive_plan_2027"]]
                         + ["The incentive plan was NOT changed in the December review; it holds for all of 2027."])},
    {"id": "sea_market", "name": "Southeast Asia (Singapore team, distributors, regional rival)", "side": "outside",
     "persona": "You speak for Southeast Asia: Vireon's Singapore team, prospective local distributors in Jakarta and Ho Chi Minh City, "
                "candidate sales hires and the regional pump maker that opened a service centre in Ho Chi Minh City in Feb 2026.",
     "actions": {"smooth_hiring": "Hiring and distributor sign-ups go to plan", "hiring_bottleneck": "Good candidates decline the offers",
                 "distributor_exclusivity_demand": "Distributors demand exclusivity and bigger margins before committing",
                 "rival_price_cut": "The regional rival cuts prices and promotes local service"},
     "facts": lambda s: [f'Spearhead budget for SEA: EUR {s["sea"]["budget_m"]}M; sales hires made {s["sea"]["hires_made"]} of {s["sea"]["hires_planned"]}',
                         "SEA dosing-pump market EUR 458M in 2026E, growing 10.4%; Vireon share 2.9% (dosing_pump_market_annual.csv)",
                         "Tariffs on EU pumps 0-5% in SEA (tariff_schedule.csv); price at par with local competitors",
                         ("Vireon rewrote the 2027 incentive plan in December: SEA hires and quotas now earn commission and count for executive awards."
                          if s["incentives_changed"] else
                          "New SEA hires get no commission in their first six months; SEA quotas get no accelerator (incentive_plan_2027.csv)")]},
    # opt-in (move["employees"]): the people on the Brno line as their own actor, separate from plant management
    {"id": "employees", "name": "Brno separator fitters (the people on the line)", "side": "inside", "only_if": "employees",
     "persona": "You speak for the separator fitters at Vireon's Brno plant: skilled people who build the US separators. Two colleagues "
                "resigned in September and left in November. You care about workload, pay, and whether management listens. You are loyal "
                "but tired; you are not a union campaign.",
     "actions": {"keep_going": "Keep working the plan, including the current overtime",
                 "refuse_extra_overtime": "Push back on more overtime through the shift leads",
                 "another_resigns": "Another experienced fitter hands in notice",
                 "ask_retention_bonus": "Ask management for a retention bonus to stay through the US orders"},
     "facts": lambda s: ["Separator fitters at Brno: 26 in Oct, 24 now; 10 on US orders this week (brno_assembly_hours_weekly.csv)",
                         "Overtime on US orders was 80-88 h/week in Oct-Nov; this week's plan cuts it to 40 h (brno_assembly_hours_weekly.csv)",
                         "Brno leavers: 2 in Oct, 5 planned in Nov incl. the two fitters (headcount_monthly.csv)",
                         f'US assembly hours now {W.metrics(s)["brno_us_hours_week"]:.0f}/week against the 400 h the plan rests on (instruments.csv)']
                        + [f'Management added: {x["kind"]} ({x["hours"]} h/week from {x["from"]})' for x in s["brno_extra"]]},
]


ANCHOR_ACTORS = ("protect_customers", "other_customers")  # move flag anchored: customers see Vireon's real track record (robust.py --anchored)


def track_record():
    import rewind  # lazy: rewind imports sim
    return list(rewind.anchors().values())  # all four outcomes are dated before December 2026, so in the main runs this is plain history


def actor_prompt(a, s, events):
    m = W.metrics(s)
    r = W.ROUNDS[s["round"] - 1]
    pend = [p for p in s["pending"] if p.get("to") == a["id"]]
    return (f"Case date: {r['label']} (round {r['n']} of {len(W.ROUNDS)}). Vireon's move: {move_text(s['move'])}\n\n"
            f"What you know (with sources):\n- " + "\n- ".join(a["facts"](s)) + "\n\n"
            + (f"Vireon's track record: how people reacted after its past moves (from Vireon's own files):\n- " + "\n- ".join(track_record()) + "\n\n"
               if s["move"].get("anchored") and a["id"] in ANCHOR_ACTORS else "")
            + f"What happened last round (public to you):\n- " + ("\n- ".join(events) if events else "Nothing yet; this is the first reaction.") + "\n\n"
            + (f"Answers Vireon gave to your demands:\n- " + "\n- ".join(p["text"] for p in pend) + "\n\n" if pend else "")
            + f"Current numbers (computed by the model): margin on open US orders {m['open_orders_margin_pct']}%, US duty {m['duty_pct']}%, "
              f"tariff-end probability {m['tariff_end_prob']}%.\n\n"
            f"Choose your action from: {json.dumps(a['actions'])}\n"
            + ("Decide for EACH order id separately in `orders`: [{\"order\": id, \"action\": one of the actions}].\n" if a.get("per_order") else "")
            + "Reply as JSON: {\"action\": id, " + ("\"orders\": [...], " if a.get("per_order") else "")
            + "\"says\": what you would say or do, first person, max 2 sentences, \"why\": your real reason in 1 sentence, "
              "\"cites\": [source file names you relied on], \"signal\": the first thing Vireon could observe that shows you are doing this}")


SYSTEM = ("You are role-playing one actor in a strategy war-game for a leadership team. Stay in character and act in your own interest, "
          "realistically: most real actors are cautious, not dramatic. Use only the facts given. Output JSON only.")


def call_actor(a, s, events):
    if a["id"] == "us_regulators":  # a rule or review happens once; it does not re-fire every round
        done = [k for k, f in (("buy_america_enforcement", "buy_american"), ("customs_valuation_review", "customs_reviewed")) if s.get(f)]
        if done:
            a = dict(a, actions={k: v for k, v in a["actions"].items() if k not in done},
                     persona=a["persona"] + " Already done this year: " + ", ".join(done) + ".")
    try:
        d = llm(SYSTEM + "\n" + a["persona"], actor_prompt(a, s, events), model=s["move"].get("actor_model") or ACTOR_MODEL)
    except Exception as e:
        d = {"action": list(a["actions"])[1] if len(a["actions"]) > 1 else list(a["actions"])[0], "says": "(no answer)", "why": str(e)[:120],
             "cites": [], "signal": ""}
    if d.get("action") not in a["actions"]:
        d["action"] = list(a["actions"])[0]
    return d


# ---------------- referee: effects in code ----------------

def _order(s, oid):
    return next((o for o in s["orders"] if o["id"] == oid), None)


def _renewal(s, cid):
    return next((r for r in s["renewals"] if r["customer_id"] == cid and r["state"] in ("due", "at risk")), None)


def apply(s, aid, d, notes):
    rnd = W.ROUNDS[s["round"] - 1]
    act = d["action"]
    if aid == "harbor_ridge":
        if act == "push_vireon":
            s["us_win_factor"] *= 1.05; s["lost_on_price_pct"] -= 2
        elif act == "shift_to_local_brands":
            s["us_win_factor"] *= 0.85; s["lost_on_price_pct"] += 6
            s["flags"].append(f"{rnd['label']}: Harbor Ridge steering new deals to local brands")
        elif act == "demand_margin_support":
            s["pending"].append({"from": "harbor_ridge", "ask": "higher commission / price-support fund", "round": s["round"]})
        elif act == "escalate_customer_complaints":
            s["flags"].append(f"{rnd['label']}: Harbor Ridge escalates customer complaints instead of selling")
        s["hr_stance"] = act
    elif aid in ("protect_customers", "other_customers"):
        for x in d.get("orders") or []:
            o = _order(s, x.get("order"))
            if not o or o["state"] == "cancelled":
                continue
            a = x.get("action")
            if a == "cancel":
                pressured = o["surcharge"] > 0 or o["delay_weeks"] >= 4 or s.get("rival_offer")
                if o["status"] != "scheduled" or not pressured:
                    notes.append(f'Referee: {o["id"]} cancel downgraded to delay ({"already in assembly" if o["status"] != "scheduled" else "no price or delay pressure"})')
                    a = "delay"
                else:
                    o["state"] = "cancelled"
                    r = _renewal(s, o["customer_id"])
                    if r:
                        r["state"] = "at risk"
            if a == "delay":
                o["ship"] = (W._d(o["ship"]) + dt.timedelta(weeks=8)).isoformat(); o["state"] = "delayed"
            elif a in ("ask_protection", "tie_service"):
                if not o["protection_asked"]:
                    o["protection_asked"] = True
                s["pending"].append({"from": aid, "order": o["id"], "ask": "price protection" + (" or service contract lapses" if a == "tie_service" else ""),
                                     "round": s["round"]})
                if a == "tie_service":
                    r = _renewal(s, o["customer_id"])
                    if r:
                        r["state"] = "at risk"
    elif aid == "us_rivals":
        if act == "undercut_price":
            s["lost_on_price_pct"] += 5; s["us_win_factor"] *= 0.93
        elif act == "lead_time_offer":
            s["rival_offer"] = True
        elif act == "target_service":
            hits = [r for r in s["renewals"] if r["state"] == "due" and any(o["customer_id"] == r["customer_id"] and o["surcharge"] > 0 for o in s["orders"])][:2]
            for r in hits:
                r["state"] = "at risk"
            if hits:
                notes.append("Referee: rival service offers put " + ", ".join(r["customer"] for r in hits) + " renewals at risk")
    elif aid == "us_regulators":
        if act == "buy_america_enforcement" and not s.get("buy_american"):
            s["buy_american"] = True
            if s["move"]["tariff"] == "us_assembly":
                s["flags"].append(f"{rnd['label']}: Buy America enforced on a funded utility project; US final assembly may help qualify (to verify)")
            else:
                s["us_win_factor"] *= 0.92
                hit = [o for o in s["orders"] if o["segment"] == "Water utility" and o["status"] == "scheduled" and o["state"] != "cancelled"][:1]
                for o in hit:
                    s["pending"].append({"from": "us_regulators", "order": o["id"], "ask": "Buy America waiver or compliance proof", "round": s["round"]})
                s["flags"].append(f"{rnd['label']}: Buy America enforced on a funded utility project; EU-built equipment needs a waiver")
        elif act == "customs_valuation_review" and not s.get("customs_reviewed"):
            s["customs_reviewed"] = True
            s["costs"].append(["Customs valuation review: advisers and possible back duty (assumption)", 40_000])
            s["flags"].append(f"{rnd['label']}: US customs reviews the declared value of Vireon's DDP imports")
        elif act == "waiver_window":
            s["flags"].append(f"{rnd['label']}: opportunity - a waiver or exclusion window opens that Vireon could apply for")
    elif aid == "brno_ops":
        start = rnd["start"].isoformat()
        if act == "overtime":
            s["brno_extra"].append({"hours": W.ASSUMPTIONS["overtime_hours"], "from": start, "kind": "overtime"})
            s["costs"].append(["Brno overtime (30 h x 9 weeks x EUR 45, assumption)", W.ASSUMPTIONS["overtime_hours"] * 9 * 45])
            if sum(1 for x in s["brno_extra"] if x["kind"] == "overtime") >= 2:
                s["brno_us_hours_week"] -= 40
                notes.append("Referee: second round of overtime - fatigue, one more fitter resigns (-40 h/week)")
        elif act == "reassign_from_eu":
            s["brno_extra"].append({"hours": W.ASSUMPTIONS["reassign_hours"], "from": start, "kind": "reassign"})
            s["flags"].append(f"{rnd['label']}: European separator orders slip because Brno fitters moved to US orders")
        elif act == "temp_hire":
            s["brno_extra"].append({"hours": W.ASSUMPTIONS["temp_hours"], "from": (rnd["start"] + dt.timedelta(weeks=6)).isoformat(), "kind": "temp"})
            s["costs"].append(["Temporary fitters at Brno (assumption EUR 60k per batch)", 60_000])
    elif aid == "sales_org":
        if act == "push_us_volume_discounts":
            s["us_win_factor"] *= 1.08; s["lost_on_price_pct"] -= 3; s["costs"].append(["Sales discounts to book US volume (assumption EUR 150k per round)", 150_000])
            s["flags"].append(f"{rnd['label']}: sales discounting to book US volume (incentive-driven), new-deal margins erode")
        elif act == "slow_walk_sea_hiring":
            s["sea"]["slow"] = True
            s["flags"].append(f"{rnd['label']}: Southeast Asia hiring drifts - incentives reward the US, not the spearhead")
        elif act == "lobby_to_reverse":
            s["pending"].append({"from": "sales_org", "ask": "switch the spearhead to the US", "round": s["round"]})
    elif aid == "employees":
        if act == "refuse_extra_overtime":
            s["brno_us_hours_week"] -= 20
            s["flags"].append(f"{rnd['label']}: Brno fitters push back on overtime (-20 US hours/week)")
        elif act == "another_resigns":
            s["brno_us_hours_week"] -= 40
            s["flags"].append(f"{rnd['label']}: another Brno fitter hands in notice (-40 US hours/week)")
        elif act == "ask_retention_bonus":
            s["pending"].append({"from": "employees", "ask": "retention bonus for Brno fitters through the US orders", "round": s["round"]})
    elif aid == "sea_market" and s["sea"]["budget_m"] > 0:
        per = s["sea"]["hires_planned"] / len(W.ROUNDS)
        if act == "smooth_hiring":
            got = per
        elif act == "hiring_bottleneck":
            got = per / 2
            s["flags"].append(f"{rnd['label']}: SEA candidates decline (no commission for 6 months)")
        else:
            got = per * 0.75
        if act == "distributor_exclusivity_demand":
            s["pending"].append({"from": "sea_market", "ask": "distributor exclusivity and bigger margins", "round": s["round"]})
        if act == "rival_price_cut":
            s["sea"]["rival_pressure"] += 1
            s["flags"].append(f"{rnd['label']}: regional rival cuts prices in SEA")
        if s["sea"].get("slow"):
            got /= 2
        s["sea"]["hires_made"] = min(s["sea"]["hires_planned"], round(s["sea"]["hires_made"] + got))


def surprises(s, rng):
    """Seeded world events; probabilities tied to case data."""
    out = []
    rnd = s["round"]
    s["tariff_end_prob"] = max(5, min(95, round(s["tariff_end_prob"] + rng.gauss(2, 6))))
    if rnd >= 2 and s["duty_pct"] > 5 and rng.random() < s["tariff_end_prob"] / 100 * 0.6:
        s["duty_pct"] = 5.0
        out.append("US and EU announce a tariff deal: duty on EU process equipment back to 5% (prediction market had it at "
                   f"{s['tariff_end_prob']}%). The spearhead proposal's revisit trigger is near.")
    if rng.random() < 0.25 and s.get("fitter_quits", 0) < 2:
        s["fitter_quits"] = s.get("fitter_quits", 0) + 1
        s["brno_us_hours_week"] -= 40
        out.append("Another Brno separator fitter resigns (two already left in November): -40 US assembly hours a week.")
    if rng.random() < 0.2 and not s.get("buy_american"):
        s["buy_american"] = True
        out.append("A large US water utility tender adds a Buy-American content preference for process equipment.")
        s["flags"].append(f"{W.ROUNDS[rnd-1]['label']}: Buy-American preference appears in a utility tender")
    return out


def end_of_round(s, notes):
    r = W.ROUNDS[s["round"] - 1]
    for x in s["renewals"]:
        if x["due"] <= r["end"].isoformat():
            if x["state"] == "due":
                x["state"] = "renewed"
            elif x["state"] == "at risk" and x.get("risk_since", s["round"]) < s["round"]:
                x["state"] = "lapsed"
                notes.append(f'{x["customer"]} lets its service contract lapse (EUR {int(x["value"]):,}/yr)')
        if x["state"] == "at risk":
            x.setdefault("risk_since", s["round"])
    s["date"] = r["end"].isoformat()


# ---------------- company response ----------------

COMPANY_ACTIONS = {
    "concede_protection": "Grant price protection (no surcharge) on listed orders",
    "service_discount": "Offer a renewal discount (pct) to listed customers whose service contracts are at risk",
    "accept_hr_commission": "Raise Harbor Ridge commission to 25% to keep the channel selling (cuts margin on every open order)",
    "reject_demands": "Reject the open demands",
    "add_overtime": "Order overtime at Brno", "temp_hire": "Hire temporary fitters at Brno",
    "fix_incentives": "Rewrite the 2027 incentive plan to match the spearhead (only possible in the December review, round 1)",
    "shift_budget": "Change the spearhead budget split (to sea, us or split)",
    "apply_waiver": "File for a Buy America waiver or tariff exclusion and prepare compliance proof (advisers, about EUR 15k)",
    "hold": "Change nothing",
}


def company_options(s, events):
    m = W.metrics(s)
    pend = [p for p in s["pending"] if not p.get("answered")]
    sysm = ("You are Vireon's leadership team (CEO Elina Kallio, CFO Mikko Saar, CCO Jonas Lehto, COO Aino Niemi, EVP Services Oskari Laine, "
            "sales director). Propose responses to the new situation. Be specific and use only the facts given. JSON only.")
    user = (f"Round {s['round']} ({W.ROUNDS[s['round']-1]['label']}) just ended. Our move: {move_text(s['move'])}\n"
            f"Events:\n- " + "\n- ".join(events) + "\n\nOpen demands:\n- " + ("\n- ".join(json.dumps(p) for p in pend) or "none")
            + f"\n\nNumbers: {json.dumps({k: v for k, v in m.items() if k != 'late_orders'})}; late orders {m['late_orders']}\n"
            # move flag pipeline (robust.py --switch): leadership also sees an SEA 2027 pipeline, placeholder EUR 0.4M per seller hired (2x seller cost)
            + (f"SEA 2027 pipeline built so far (assumption: EUR 0.4M per seller hired): EUR {s['sea']['hires_made'] * 400_000}\n" if s["move"].get("pipeline") and s["sea"]["budget_m"] > 0 else "")
            + f"Service contracts at risk: {[r['customer'] + ' ' + r['customer_id'] for r in s['renewals'] if r['state'] == 'at risk']}\n"
            f"Actions available: {json.dumps(dict(COMPANY_ACTIONS, shift_budget=COMPANY_ACTIONS['shift_budget'] + ' (costs about EUR 250k in sunk hiring and fair commitments)') if s['move'].get('costshown') else COMPANY_ACTIONS)}\n"
            "Give 3 distinct response options (mild to bold) and say which you recommend. Leadership time and money are limited: each option has "
            "AT MOST 3 actions and the options must be real alternatives, not one bundle of everything. JSON: {\"options\": [{\"label\": short, "
            "\"actions\": [{\"action\": id, \"orders\": [order ids], \"customers\": [customer ids], \"pct\": number, \"to\": sea|us|split}], "
            "\"rationale\": 1 sentence, \"risk\": 1 sentence}], \"recommended\": index}")
    try:
        out = llm(sysm, user, model=ACTOR_MODEL, max_tokens=1400, temperature=0.5)
        for o in out.get("options", []):  # referee: a response is a choice, not everything at once
            o["actions"] = [a for a in o.get("actions", []) if isinstance(a, dict) and a.get("action") in COMPANY_ACTIONS][:3]
        return out
    except Exception as e:
        return {"options": [{"label": "Change nothing", "actions": [{"action": "hold"}], "rationale": str(e)[:100], "risk": ""}], "recommended": 0}


def apply_company(s, option, notes):
    for a in option.get("actions", []):
        act = a.get("action")
        if act == "concede_protection":
            ids = a.get("orders") or [p["order"] for p in s["pending"] if p.get("order") and not p.get("answered") and "protection" in p.get("ask", "")]
            for oid in ids:
                o = _order(s, oid)
                if o:
                    o["surcharge"] = 0.0
            msgs = []
            for p in s["pending"]:
                if p.get("order") in ids and not p.get("answered"):
                    p["answered"] = True
                    msgs.append({"to": p["from"], "text": f"Vireon granted price protection on {p['order']}", "answered": True})
            s["pending"] += msgs
        elif act == "service_discount":
            pct = float(a.get("pct") or 10) / 100
            for r in s["renewals"]:
                if r["state"] == "at risk" and (not a.get("customers") or r["customer_id"] in a["customers"]):
                    r["state"] = "renewed at discount"; s["costs"].append(["Service renewal discounts", r["value"] * pct])
        elif act == "accept_hr_commission":
            s["hr_commission"] = 0.25; s["us_win_factor"] *= 1.05
        elif act == "add_overtime":
            s["brno_extra"].append({"hours": 30, "from": W.ROUNDS[min(s["round"], len(W.ROUNDS) - 1)]["start"].isoformat(), "kind": "overtime"})
        elif act == "temp_hire":
            s["brno_extra"].append({"hours": 40, "from": (W.ROUNDS[min(s["round"], len(W.ROUNDS) - 1)]["start"] + dt.timedelta(weeks=6)).isoformat(), "kind": "temp"})
            s["costs"].append(["Temporary fitters at Brno (assumption EUR 60k per batch)", 60_000])
        elif act == "fix_incentives":
            if s["round"] == 1:
                s["incentives_changed"] = True; s["sea"]["slow"] = False
            else:
                notes.append("Referee: incentive plan can only change in the December review (incentive_plan_2027.csv) - not applied")
        elif act == "apply_waiver":
            s["costs"].append(["Waiver / exclusion filing and compliance proof (assumption)", 15_000])
            for p in s["pending"]:
                if p.get("from") == "us_regulators" and not p.get("answered"):
                    p["answered"] = True
                    s["pending"].append({"to": "us_regulators", "text": f"Vireon filed for a waiver and sent compliance proof ({p.get('order', '')})", "answered": True})
            s["us_win_factor"] *= 1.03
        elif act == "shift_budget" and a.get("to") in ("sea", "us", "split") and                 {"sea": 6.0, "us": 0.0, "split": 3.0}[a["to"]] != s["sea"]["budget_m"]:
            s["sea"]["budget_m"] = {"sea": 6.0, "us": 0.0, "split": 3.0}[a["to"]]
            s["sea"]["hires_planned"] = round(W.ASSUMPTIONS["sea_hires_planned"] * s["sea"]["budget_m"] / 6.0)
            s["costs"].append(["Budget switch: sunk hiring and fair commitments (assumption)", 250_000])
    for p in s["pending"]:
        if not p.get("answered") and p.get("from"):
            p["answered"] = True
            s["pending"].append({"to": p["from"], "text": f"Vireon did not grant: {p['ask']}" + (f" ({p['order']})" if p.get("order") else ""), "answered": True})


# ---------------- run ----------------

def run(move, seed=7, emit=print, choose=None, rounds=None):
    """choose(options) -> index lets a human pick the company response; default: AI recommendation."""
    _key()  # no key: stop before any actor silently falls back to a default action
    RUN_USAGE.set({"calls": 0, "cost": 0.0})
    events_out = []
    _emit = emit
    def emit(e):
        events_out.append(e)
        _emit(e)
    t = W.load()
    s = W.initial_state(t, move)
    rng = random.Random(seed)
    trace = {"move": move, "move_text": move_text(move), "seed": seed, "scan": W.scan(t), "assumptions": {k: str(v) for k, v in W.ASSUMPTIONS.items()},
             "start": W.metrics(s), "rounds": [], "started": dt.datetime.now().isoformat(timespec="seconds")}
    emit({"type": "start", "move": move, "move_text": trace["move_text"], "scan": trace["scan"], "metrics": trace["start"],
          "tripwires": W.tripwires(s, trace["start"])})
    events = []
    if move.get("precommit"):  # strengthened move: Vireon acts before round 1, same referee and costs as a later company response
        apply_company(s, {"actions": [{"action": x} for x in move["precommit"]]}, [])  # actors see it in the move text
    for r in W.ROUNDS[: rounds or len(W.ROUNDS)]:
        s["round"] = r["n"]
        emit({"type": "round", "n": r["n"], "label": r["label"]})
        acts = [a for a in ACTORS if not (a["id"] == "sea_market" and s["sea"]["budget_m"] == 0)
                and (not a.get("only_if") or move.get(a["only_if"]))]
        with cf.ThreadPoolExecutor(len(acts)) as ex:
            futs = {ex.submit(contextvars.copy_context().run, call_actor, a, W.clone(s), events): a for a in acts}
            res = {}
            for f in cf.as_completed(futs):
                a = futs[f]
                res[a["id"]] = f.result()
                fa = move.get("force")  # robust.py --force actor:action:round: one actor's action fixed in one round, everyone else plays freely
                if fa and a["id"] == fa[0] and r["n"] == fa[2]:
                    res[a["id"]] = dict(res[a["id"]], action=fa[1], says=a["actions"][fa[1]] + ".")
                emit({"type": "actor", "round": r["n"], "id": a["id"], "name": a["name"], "side": a["side"], **res[a["id"]]})
        notes = []
        if move.get("shock") == "rushholt_cancel" and r["n"] == 1 and "protect_customers" in res:
            # forced first domino (robust.py --shock): one big customer walks in December, everything else plays freely, same seeds
            d = res["protect_customers"]
            d["orders"] = [x for x in d.get("orders") or [] if x.get("order") != "US-SEP-2605"] + [{"order": "US-SEP-2605", "action": "cancel"}]
            d["says"] = ("Rushholt Produce Packers cancels its EUR 530k separator order over the surcharge and buys from a US rival. "
                         + d.get("says", ""))
            notes.append("Forced shock for this test: Rushholt cancels order US-SEP-2605 in December")
        for a in acts:  # fixed order so results are reproducible for the same answers
            apply(s, a["id"], res[a["id"]], notes)
        sur = surprises(s, rng)
        end_of_round(s, notes)
        m = W.metrics(s)
        events = [f'{a["name"]}: {res[a["id"]].get("says", "")}' for a in acts] + sur + notes
        emit({"type": "world", "round": r["n"], "surprises": sur, "notes": notes, "metrics": m, "tripwires": W.tripwires(s, m),
              "flags": list(s["flags"])})
        opts = company_options(s, events)
        rec = opts.get("recommended", 0) if isinstance(opts.get("recommended"), int) else 0
        o = opts.get("options", [])
        rec = rec if 0 <= rec < len(o) else 0
        if len(o) > 3:  # the model is asked for 3 and gives 4-5 in about 4% of rounds; keep 3, including its recommendation
            opts["options"] = o[:3] if rec < 3 else o[:2] + [o[rec]]
            rec = min(rec, 2)
        opts["recommended"] = rec
        idx = choose(opts) if choose else rec
        idx = idx if 0 <= idx < len(opts.get("options", [])) else 0
        pick = opts["options"][idx] if opts.get("options") else {"label": "hold", "actions": []}
        apply_company(s, pick, notes)
        m2 = W.metrics(s)
        emit({"type": "company", "round": r["n"], "options": opts.get("options", []), "recommended": rec, "chosen": idx,
              "metrics": m2, "tripwires": W.tripwires(s, m2)})
        events.append(f"Vireon responds: {pick.get('label')} - {pick.get('rationale', '')}")
        trace["rounds"].append({"n": r["n"], "label": r["label"], "actors": res, "surprises": sur, "notes": notes,
                                "company": {"options": opts.get("options", []), "chosen": idx}, "metrics": m2,
                                "tripwires": W.tripwires(s, m2), "flags": list(s["flags"])})
    trace["final"] = W.metrics(s)
    trace["usage"] = dict(RUN_USAGE.get())
    emit({"type": "end", "final": trace["final"], "usage": trace["usage"]})
    trace["events"] = events_out
    return trace


def ensemble_view(ens):
    """Compact ensemble summary for the brief: spread of numbers and reactions that held across seeds."""
    return [{"move": m["move_text"], "runs": m["runs"], "spread": m["spread"], "by_world": m.get("worlds"),
             "robust_reactions": [f'{r["round"]}: {r["actor"]} -> {r["action"]} ({r["seeds"]}/{r["of"]} seeds)'
                                  for r in m["reactions"] if r["robust"] and ":" not in r["actor"]],
             "flags_in_most_seeds": [f["flag"] for f in m["flags"] if f["seeds"] / f["of"] >= ens["robust_share"]]}
            for m in ens["moves"]]


def leaders(ens):
    """Per tariff world and metric: which move has the highest and lowest median (code, so superlatives in the brief are checkable)."""
    out = {}
    moves = [m for m in ens["moves"] if "fixinc" not in m["move"]]
    for w in moves[0].get("worlds", {}):
        for k in moves[0]["worlds"][w]["spread"]:
            v = {m["move_text"]: m["worlds"][w]["spread"][k]["median"] for m in moves if k in m["worlds"][w]["spread"]}
            if len(set(v.values())) > 1:
                out.setdefault(w, {})[k] = {"highest": max(v, key=v.get), "lowest": min(v, key=v.get), "medians": v}
    return out


SUP = re.compile(r"\b(highest|lowest|best|worst|leads?(?! to\b)|largest|smallest)\b", re.I)  # "leads to" is a verb, not a ranking


def check_superlatives(out, ens, xmodels=None):
    """Code check on the brief's compare section: every superlative about a move must hold in the runs, else the sentence is
    dropped and listed. Rankings: regret from flip.regret; numbers from leaders() (Haiku) or gm_by_model() (named other model)."""
    lead = leaders(ens)
    worlds = list(lead)
    deal, nodeal = [w for w in worlds if not w.startswith("no deal")][0], [w for w in worlds if w.startswith("no deal")][0]
    keyof = {m["move_text"]: m["move"] for m in ens["moves"]}
    reg = __import__("flip").regret(xmodels) if xmodels else []
    gmx = gm_by_model(xmodels) if xmodels else {}
    removed = []

    def move_key(t):
        if t in keyof:
            return keyof[t]
        t = t.lower()  # surcharge before assembly: the plain surcharge text says "not yet in final assembly"
        return ("surcharge_protect-sea" if "protect" in t else "surcharge-sea" if "surcharge" in t
                else "us_assembly-split" if "assembly" in t else "hold-sea" if "hold" in t else None)

    def holds(sent, mk):
        low = sent.lower()
        if "regret" in low:
            if not reg:
                return True
            order = [r["move"] for r in reg]
            pos = 1 if "second" in low else 0
            want = order[-1 - pos] if re.search(r"\b(largest|highest|most)\b", low) else order[pos]
            return mk == want
        nd = re.search(r"no[ -]deal|without a deal|if (they|tariffs) (do not|don't|stay)|tariffs? (stay|remain)", low)
        dl = re.search(r"\bdeal\b|tariffs? end", low.replace("no deal", "").replace("no-deal", "").replace("without a deal", ""))
        ws = [deal, nodeal] if (nd and dl) or not (nd or dl) else [nodeal] if nd else [deal]
        metric = ("open_orders_margin_pct" if "margin" in low else "service_lost_eur" if "service" in low
                  else "sea_hires_made" if re.search(r"hire|hiring", low) else "orders_cancelled_eur" if "cancel" in low else "gm_effect_12m_eur")
        hi = bool(re.search(r"\b(highest|best|leads?|largest|most)\b", low))
        if metric in ("service_lost_eur", "orders_cancelled_eur") and re.search(r"\b(best|leads?)\b", low):
            hi = False
        other = next((m for m in (xmodels or []) if m.get("actor_model", "").split("/")[-1].split("-")[0] in low), None)
        for w in ws:
            if other and metric == "gm_effect_12m_eur":
                vals = {k: v[w][other["actor_model"]] for k, v in gmx.items()}
            else:
                c = lead.get(w, {}).get(metric)
                if not c:
                    continue
                vals = {keyof[t]: v for t, v in c["medians"].items()}
            best = (max if hi else min)(vals.values())
            if vals.get(mk) != best:
                return False
        return True

    for c in out.get("compare", []):
        mk = move_key(c.get("move", ""))
        if not mk:
            continue
        for f in ("strength", "weakness"):
            keep = []
            for sent in re.split(r"(?<=\.)\s+", c.get(f) or ""):
                s2 = re.sub(r"\bworst(-case)? regret|\bat (its )?worst\b", "regret", sent, flags=re.I)  # the metric's name, not a ranking claim
                parts = re.split(r",? and (?=the |its? )", s2)  # "highest X if tariffs end and the lowest Y if they do not": check each claim
                if any(SUP.search(x) and not holds(x, mk) for x in parts):
                    removed.append({"move": c["move"], "field": f, "sentence": sent})
                else:
                    keep.append(sent)
            c[f] = " ".join(keep)
    return removed


def tag_strengthen(out, ens, flips=None, xmodels=None):
    """Code tag per "how to strengthen" sentence: which saved test backs it, or "untested". Only three levers were tested:
    the incentive rewrite (paired counterfactual), protection for the four on a plain surcharge (surcharge_protect vs surcharge,
    minimax regret), the US setup cost (flip finder), and temps / waiver committed up front on surcharge with protection (fifth move,
    robust.py --strengthened). Everything else the brief suggests is an idea, and is marked so."""
    keyof = {m["move_text"]: m["move"] for m in ens["moves"]}
    cf = {c["move"]: c for c in (flips or {}).get("counterfactual") or []}
    reg = {r["move"]: r["worst_regret_eur"] for r in (__import__("flip").regret(xmodels) if xmodels else [])}
    setup = [(p, w, f["scale"]) for p in (flips or {}).get("pairs", []) for w, d in p["worlds"].items() for f in d["flips"]
             if f["assumption"].startswith("US assembly setup") and "hold-sea" in (p["a"], p["b"])]
    st = sorted(RUNS.glob("strengthened-haiku-*.json"))  # robust.py --strengthened: temps + waiver committed up front
    fifth = json.loads(st[-1].read_text(encoding="utf-8"))["paired"].get("surcharge_protect-sea-fixinc") if st else None
    for c in out.get("compare", []):
        t = c.get("move", "")
        mk = keyof.get(t) or ("surcharge_protect-sea" if "protect" in t.lower() else "surcharge-sea" if "surcharge" in t.lower()
                              else "us_assembly-split" if "assembly" in t.lower() else "hold-sea" if "hold" in t.lower() else None)
        tags = []
        for sent in [x for x in re.split(r"(?<=\.)\s+", c.get("how_to_strengthen") or "") if x.strip()]:
            low, tag = sent.lower(), None
            if re.search(r"incentive|commission|bonus|quota|2027 plan|sea (package|offer)", low) and mk in cf:
                x = cf[mk]
                tag = f'tested: plan rewritten in December, same seeds, better in {x["better_in"]} of {x["pairs"]} (median GM {x["median_total_change"]/1e3:+,.0f}k EUR)'
            elif "protect" in low and mk == "surcharge-sea" and {"surcharge-sea", "surcharge_protect-sea"} <= set(reg):
                tag = f'tested: surcharge with protection for the four, worst regret {reg["surcharge_protect-sea"]/1e3:,.0f}k EUR vs {reg["surcharge-sea"]/1e3:,.0f}k EUR'
            elif re.search(r"temp|fitter|waiver|exclusion", low) and mk == "surcharge_protect-sea" and fifth:
                tag = (f'tested: committed up front in the fifth move (with the December incentive fix), better than the incentive fix alone in '
                       f'{fifth["better_gm"]} of {fifth["n"]} (median GM {fifth["median_gm_gain"]/1e3:+,.0f}k EUR, Claude Haiku)')
            elif "setup" in low and mk == "us_assembly-split" and setup:
                p, w, k = max(setup, key=lambda s: s[2])  # the world where assembly comes closest
                tag = f'tested: flip finder, beats holding prices ({w.split(" (")[0]}) only if setup is below about {600*k:,.0f}k EUR (assumed 600k)'
            tags.append({"sentence": sent, "tag": tag or "untested idea"})
        c["strengthen_tags"] = tags
    return out


def gm_by_model(xmodels):
    """{move: {world: {actor model: GM median}}} from the cross-model files, so a number is never quoted under the wrong model."""
    out = {}
    for x in xmodels:
        for c in x["cross_model"]:
            for w, (base, other) in c["gm_median_by_world"].items():
                cell = out.setdefault(c["move"], {}).setdefault(w, {})
                cell[ACTOR_MODEL] = base
                cell[x.get("actor_model")] = other
    return out


def synthesize(traces, emit=print, ensemble=None, flips=None, xmodel=None, blind=None, rewind=None):
    """Turn several runs (one per move) into the leadership outputs. The LLM only interprets the logged runs."""
    brief = []
    for tr in traces:
        brief.append({"move": tr["move_text"], "final_numbers": {k: v for k, v in tr["final"].items()},
                      "rounds": [{"when": r["label"],
                                  "actors": {k: {"action": v.get("action"), "says": v.get("says"), "signal": v.get("signal")} for k, v in r["actors"].items()},
                                  "surprises": r["surprises"], "referee": r["notes"],
                                  "vireon_response": (r["company"]["options"][r["company"]["chosen"]].get("label") if r["company"]["options"] else None),
                                  "tripwires_firing": [w["id"] for w in r["tripwires"] if w["fires"]]} for r in tr["rounds"]],
                      "risk_flags": tr["rounds"][-1]["flags"] if tr["rounds"] else []})
    scan = traces[0]["scan"]
    sysm = ("You are a strategy facilitator preparing a leadership team (5-8 people, one meeting) to decide. You only use the simulation log "
            "and the data scan given; never invent numbers. Never write highest, lowest, best or worst unless it holds across every run given. Plain, short sentences. JSON only.")
    user = ("Data scan (facts computed from the case data before any simulation):\n" + json.dumps(scan) +
            "\n\nSimulated runs, one per alternative move:\n" + json.dumps(brief) +
            ("\n\nEnsemble (each move replayed with several seeds; numbers as min/median/max; reactions that held in most seeds). "
             "Prefer these spreads over single-run numbers, compare moves within the same world (tariff deal / no deal) using by_world, and say when a single-run reaction did not hold up:\n"
             + json.dumps(ensemble_view(ensemble)) + "\n\nLeaders per world and metric by median (computed by code). Any highest/lowest/best/worst/leads "
               "claim about a number must match this table exactly; otherwise do not use the superlative:\n" + json.dumps(leaders(ensemble)) if ensemble else "") +
            ("\n\nDecision flips (code, zero AI): for each pair of moves and tariff world, the leader, its median gap, and the scale of one "
             "labelled assumption cost at which the ranking flips (x0.5 = half the assumed cost); deal_prob_flip = probability of a tariff "
             "deal at which the expected-value ranking changes (null = never):\n" + json.dumps(flips["pairs"]) if flips else "") +
            ("\n\nIncentive counterfactual (same seeds, 2027 plan rewritten in December vs not), paired change per gross-margin line. "
             "When you cite its gain, say how much of it is assumption lines and how much is modelled lines:\n"
             + json.dumps(flips["counterfactual"]) if flips and flips.get("counterfactual") else "") +
            ("\n\nCross-model check (same seeds, actors played by other model families instead of Claude Haiku; per other model and move: "
             "robust reactions shared / only Haiku / only the other model, and GM medians per world [Haiku, other]). "
             "Treat findings that hold under every model as solid, and name any conclusion that flips with the model as a belief to test, "
             "saying how many of the models back each side:\n"
             + json.dumps([{"actor_model": x.get("actor_model"), "cross_model": x["cross_model"]} for x in xmodel])
             + "\nThe same GM medians as one table per move and world, named by actor model (use only this table when you quote a model's GM "
               "median, and name the model next to each number):\n" + json.dumps(gm_by_model(xmodel))
             + "\nMinimax regret across actor models and tariff worlds, computed by code (regret = best median GM in that model and world "
             "minus the move's; smallest worst regret = most robust when we do not know which model's actors are right). Say which move "
             "is most robust in this sense and how far behind the best it can fall:\n"
             + json.dumps(__import__("flip").regret(xmodel)) if xmodel else "") +
            ("\n\nThis team's own predictions before the run, compared by code with this run and the saved runs per actor model "
             "(finding = code's category; team = each person's pick). Build \"missed\" from these first: name who expected what, what the "
             "runs show, and why it matters; then add other misses only if fewer than 3:\n" + json.dumps(blind) if blind and blind.get("rows") else "") +
            ("\n\nRewind test (rewind.py): three moves Vireon really made, replayed with actors that saw only facts dated before each move, "
             "scored per actor model against what the case files say happened next (shown_in = samples that showed the fact). Use it to say "
             "how far to trust each kind of simulated reaction, and name where every model was wrong about the past:\n"
             + json.dumps({k: rewind[k] for k in ("score", "of", "facts", "per_order_correct_median", "per_order_baseline_all_same", "counts") if k in rewind}) if rewind else "") +
            "\n\nWrite JSON: {\"headline\": one sentence a CEO would remember, "
            "\"missed\": [{\"title\", \"why_it_matters\", \"evidence\"}] (3-5 things the team would likely have missed"
            + ("; start from this team's blind spots above" if blind and blind.get("rows") else "") + "), "
            "\"compare\": [{\"move\", \"strength\", \"weakness\", \"how_to_strengthen\"}], "
            "\"decision_points\": [{\"when\", \"decide\", \"trigger\"}], \"contingencies\": [{\"if\", \"then\"}], "
            "\"signals\": [{\"signal\", \"where_to_look\", \"threshold\", \"means\"}], "
            "\"chains\": [{\"title\", \"steps\": [short steps, each naming the round and actor, from the move to the end effect]}] (2-3 chains where one "
            "reaction triggered the next and the effect grew), "
            "\"opportunities\": [{\"title\", \"evidence\"}] (1-3 openings the runs exposed, not only risks), "
            "\"beliefs_to_test\": [{\"belief\", \"flips_if\", \"how_to_test\"}] (only if decision flips are given: 2-3 assumptions whose "
            "plausible error would change the choice, with the flip threshold in EUR, and a cheap way to test it before committing; if the cross-model check shows a ranking of moves flipping with the actor model, one belief must be that ranking, phrased as the open question of which actor model is closer to how the real actors behave (never as a claim the runs already disprove), with flips_if naming the model swap and the GM medians under each model), "
            "\"trust\": " + ("2 sentences from the rewind test: which kinds of simulated reaction matched Vireon's own past, and where every actor model was wrong about it and in which direction (too many or too few, from counts), with the counts, " if rewind else "null, ") + "\"recommendation\": 2 sentences}. Gross-margin effects are indicative: items labelled 'assumption' are modelling assumptions, "
            "say so when they drive a difference between moves.")
    out = llm(sysm, user, model=SYNTH_MODEL, max_tokens=4000, temperature=0.3, effort="medium")
    if ensemble:
        out["removed_claims"] = check_superlatives(out, ensemble, xmodel)
        tag_strengthen(out, ensemble, flips, xmodel)
    if blind and blind.get("rows"):
        out["team_predictions"] = blind  # saved with the brief, so a reopened brief shows whose blind spots it was built from
    emit({"type": "synthesis", **out})
    return out


def save(obj, name):
    RUNS.mkdir(exist_ok=True)
    p = RUNS / name
    p.write_text(json.dumps(obj, indent=1, default=str), encoding="utf-8")
    return p


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--tariff", default="hold", choices=list(MOVE_TEXT))
    ap.add_argument("--spearhead", default="sea", choices=list(SPEAR_TEXT))
    ap.add_argument("--pct", type=float, default=10)
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--rounds", type=int, default=None)
    a = ap.parse_args()
    def show(e):
        if e["type"] == "actor":
            print(f'  [{e["name"]}] {e["action"]}: {e.get("says", "")}')
        elif e["type"] in ("round", "world", "end"):
            print(json.dumps({k: v for k, v in e.items() if k not in ("tripwires",)}, default=str)[:600])
        elif e["type"] == "company":
            o = e["options"][e["chosen"]] if e["options"] else {}
            print("  [Vireon]", o.get("label"), o.get("actions"))
    try:
        tr = run({"tariff": a.tariff, "surcharge_pct": a.pct, "spearhead": a.spearhead}, seed=a.seed, emit=show, rounds=a.rounds)
    except NoKey as e:
        raise SystemExit(str(e))
    print("saved", save(tr, f"{a.tariff}-{a.spearhead}-s{a.seed}.json"), USAGE)
