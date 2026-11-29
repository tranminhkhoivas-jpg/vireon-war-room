"""Rewind test: replay moves Vireon really made, with actors that see only facts dated before the move, and score
their reactions against what the case files say happened next.

Three rewinds (each one actor round, no world model numbers needed):
  a) as of 2025-05-31: Vireon adds an 8% surcharge to US pump list prices (events_log 2025-06-01)
  b) as of 2026-06-29: Vireon renews US service contracts at list price, no discounts (decisions, 2026-06-30)
  c) as of 2026-10-20: US tariff on EU process equipment goes 5% -> 15% from 1 Nov; list prices held (events_log 2026-10-21)
The answer key is code over the CSVs (KEY below). Each fact is a hit when the actor shows it in >= 3 of 5 samples.
Hits are counts on a small key (8 facts), not percentages.

python rewind.py [--samples 5] [--models all|haiku] [--workers 6]
"""
import argparse, concurrent.futures as cf, json, statistics, time
import sim, world as W

T = W.load()
T.update({n: W._read(n + ".csv") for n in ("us_duty_rate_eu_dosing_pumps_monthly", "harbor_ridge_monthly")})
MODELS = {"Claude Haiku": sim.ACTOR_MODEL, "gemini-3.8-flash": "google/gemini-3.8-flash", "deepseek-v4-flash": "deepseek/deepseek-v4-flash"}


def month_end(m):  # "2025-05" -> "2025-05-31"-ish upper bound for a monthly row
    return m + "-31"


def facts_before(asof):
    """Every fact line with its date; asserted <= asof so no later fact can leak."""
    f = [(e["date"], f'{e["date"]}: {e["event"]} (events_log.csv)') for e in T["events_log"]
         if e["date"] <= asof and e["market"] in ("United States", "Czechia", "")]
    f += [(month_end(r["month"]), f'{r["month"]}: US lost deals with price as reason {r["price_share_pct"]}% '
           f'({r["lost_on_price"]} of {r["lost_deals"]}) (us_lost_deals_price_share_monthly.csv)')
          for r in T["us_lost_deals_price_share_monthly"] if month_end(r["month"]) <= asof and r["period_status"] == "closed"]
    f += [(month_end(r["month"]), f'{r["month"]}: US duty on EU dosing pumps {r["effective_duty_rate_pct"]}% (us_duty_rate_eu_dosing_pumps_monthly.csv)')
          for r in T["us_duty_rate_eu_dosing_pumps_monthly"] if month_end(r["month"]) <= asof][-3:]
    f.sort()
    assert all(d <= asof for d, _ in f), "a fact dated after the rewind date leaked"
    return [x for _, x in f]


def renewal_history(asof):
    q = {}
    for r in T["us_service_contract_renewals"]:
        if r["anniversary_date"] <= asof and r["outcome"] in ("renewed at list price", "lapsed", "renewed at discount"):
            a = q.setdefault(r["quarter"], [0, 0]); a[0] += 1; a[1] += r["outcome"] != "lapsed"
    return [f"{k}: {v[1]} of {v[0]} US service contracts renewed (us_service_contract_renewals.csv)" for k, v in sorted(q.items())]


REWINDS = {
    "a": {"asof": "2025-05-31",
          "move": "From 1 June 2025 Vireon adds an 8% tariff surcharge to its US pump price list. Separator list prices stay unchanged.",
          "actors": [
              {"id": "us_rivals", "persona": "You are the commercial leads of Vireon's US local pump rivals (Tallgrass Pump Works, Keelson Metering). "
               "You pay no EU tariff and watch Vireon's pricing.",
               "actions": {"undercut_price": "Cut your prices on deals where Vireon competes", "raise_prices": "Raise your own list prices a little, under the tariff umbrella",
                           "hold": "Hold prices and wait", "lead_time_offer": "Compete on delivery time instead of price"}},
              {"id": "us_customers", "persona": "You speak for Vireon's US pump buyers (water utilities and food processors) deciding their next purchases.",
               "actions": {"accept": "Buy Vireon at the new price", "ask_discount": "Push back and ask for a discount",
                           "buy_local": "Give more of the next orders to local US makers", "delay_purchase": "Delay purchases"}}]},
    "b": {"asof": "2026-06-29",
          "move": "From 30 June 2026 Vireon renews every US lifecycle service contract at list price; no discounts.",
          "actors": [
              {"id": "service_customers", "per": "contract",
               "persona": "You speak for the 19 US customers whose Vireon service contracts come up for renewal in Jul-Sep 2026. Decide per contract.",
               "actions": {"renew_at_list": "Renew at list price", "ask_discount_then_renew": "Ask for a discount, renew at list when refused",
                           "ask_discount_and_lapse": "Ask for a discount and let the contract lapse when refused",
                           "switch_to_local_service": "Move service to a local provider without asking"}}]},
    "c": {"asof": "2026-10-20",
          "move": "On 21 October 2026 the US raises its tariff on EU process equipment from 5% to 15% from 1 November. Vireon invoices US customers "
                  "delivered duty paid and holds its list prices (decision of 15 July 2026).",
          "actors": [
              {"id": "order_customers", "per": "order",
               "persona": "You speak for the 11 US customers with open Vireon separator orders. Utilities answer to boards and budgets; food processors "
                          "to plant schedules. Decide per order.",
               "actions": {"accept": "Carry on with the order as it stands", "ask_protection": "Ask Vireon for written price protection",
                           "delay": "Delay the order", "cancel": "Cancel the order"}}]},
    "d": {"asof": "2026-08-31",
          "move": "From September 2026 Brno assembles all US separator orders alongside European orders. The plan needs at least 400 US "
                  "assembly hours a week from the existing separator fitters, with overtime where needed.",
          "actors": [
              {"id": "fitters", "brno": True,
               "persona": "You speak for the separator fitters at Vireon's Brno plant: skilled people who build the separators. You care about "
                          "workload, pay, and whether management listens.",
               "actions": {"keep_going": "Take on the US orders and the overtime", "refuse_extra_overtime": "Push back on overtime through the shift leads",
                           "some_resign": "One or two experienced fitters hand in notice", "ask_retention_bonus": "Ask for a bonus to carry the extra load"}}]},
}


def anchors():
    """Track record per past move, computed from the files (senior review 5: calibrate, then re-decide). Used leave-one-move-out:
    actors scored on move X see only the outcomes of the OTHER moves, so no line states the answer being scored. Some of those
    outcomes are dated after X's case date: this is a cross-validation of calibration, not a forecast, and the write-up says so."""
    q3, prot = _q3(), _prot()
    lp = {r["month"]: r["price_share_pct"] for r in T["us_lost_deals_price_share_monthly"]}
    lapsed = sum(r["outcome"] == "lapsed" for r in q3.values())
    jo = [float(lp[f'2025-{m:02d}']) for m in range(6, 11)]
    return {"a": f"After Vireon's 8% US pump surcharge (June 2025), local US rivals raised their own prices about 1.5% instead of undercutting, "
                 f"and the share of US deals lost on price went from {lp['2025-04']}% (Apr) to {min(jo)}-{max(jo)}% (Jun-Oct).",
            "b": f"After Vireon renewed US service contracts at list with no discounts (Q3 2026), {lapsed} of {len(q3)} contracts lapsed, "
                 "each after asking for a discount; nobody moved service away without asking.",
            "c": f"After the US tariff rose from 5% to 15% with list prices held (October 2026), {sum(prot.values())} of {len(prot)} open-order "
                 "customers asked for written price protection; none cancelled or delayed.",
            "d": "After Brno took on US assembly with overtime (September 2026), two experienced separator fitters resigned within four weeks."}


ANCHORED = False  # --anchored


def track_record(rid):
    an = anchors()
    lines = [t for k, t in an.items() if k != rid]
    assert an[rid] not in lines, "the scored move's own outcome leaked into its anchors"
    return lines


def items(rw, a):
    if a.get("per") == "contract":
        return [f'{r["contract_id"]} {r["customer_name"]}, renewal {r["anniversary_date"]}, EUR {int(r["annual_value_eur"]):,}/yr'
                for r in T["us_service_contract_renewals"] if r["quarter"] == "2026-Q3"]
    if a.get("per") == "order":  # status and protection columns are read on 23 Nov: left out
        return [f'{o["order_id"]} {o["customer_name"]} ({o["segment"]}), ordered {o["order_date"]}, list EUR {int(float(o["order_value_eur_list"])):,}, '
                f'planned ship {o["planned_ship_date"]}' for o in T["us_separator_orders_open"] if o["order_date"] <= rw["asof"]]
    return []


def prompt(rw, a):
    it = items(rw, a)
    extra = renewal_history(rw["asof"]) if a.get("per") else []
    if a.get("per") == "order":
        cid = {o["customer_id"] for o in T["us_separator_orders_open"]}
        extra += [f'{r["customer_name"]} also has a service renewal due {r["anniversary_date"]}, EUR {int(r["annual_value_eur"]):,}/yr'
                  for r in T["us_service_contract_renewals"] if r["quarter"] == "2026-Q4" and r["customer_id"] in cid]
    if a.get("brno"):
        wk_end = lambda r: (W._d(r["week_start"]) + __import__("datetime").timedelta(days=6)).isoformat()  # a week is known when it ends
        rows = [r for r in T["brno_assembly_hours_weekly"] if wk_end(r) <= rw["asof"]][-4:]
        assert all(wk_end(r) <= rw["asof"] for r in rows)
        extra += [f'Week of {r["week_start"]}: {r["separator_fitters_total"]} separator fitters, {r["total_assembly_hours"]} assembly hours, '
                  f'{r["fitters_on_us_orders"]} fitters on US orders (brno_assembly_hours_weekly.csv)' for r in rows]
    key = "contract" if a.get("per") == "contract" else "order"
    return (f"Case date: {rw['asof']}. Vireon's move: {rw['move']}\n\nWhat you know (with sources), nothing after {rw['asof']}:\n- "
            + "\n- ".join(facts_before(rw["asof"]) + extra)
            + ("\n\nVireon's track record: how people reacted after its other past moves (from Vireon's own files):\n- "
               + "\n- ".join(track_record(next(k for k, v in REWINDS.items() if v is rw))) if ANCHORED else "")
            + ("\n\nDecide for each of these:\n- " + "\n- ".join(it) if it else "")
            + f"\n\nChoose from: {json.dumps(a['actions'])}\n"
            + (f'Reply as JSON: {{"items": [{{"{key}": id, "action": one of the actions}}], "says": max 2 sentences, "why": 1 sentence}}'
               if it else 'Reply as JSON: {"action": id, "says": max 2 sentences, "why": 1 sentence}'))


def ask(rw, a, model):
    d = sim.llm(sim.SYSTEM + "\n" + a["persona"], prompt(rw, a), model=model)
    if a.get("per"):
        return {str(x.get("contract") or x.get("order")).split()[0]: x.get("action") for x in d.get("items", [])}
    return d.get("action")


# ---- answer key: code over the files, each with its source ----
def _q3():
    return {r["contract_id"]: r for r in T["us_service_contract_renewals"] if r["quarter"] == "2026-Q3"}


def _prot():
    return {o["order_id"]: o["price_protection_requested"] == "yes" for o in T["us_separator_orders_open"]}


def key_facts():
    q3, prot = _q3(), _prot()
    lapsed = sum(r["outcome"] == "lapsed" for r in q3.values())
    hr = {r["month"]: float(r["volume_growth_yoy_pct"]) for r in T["harbor_ridge_monthly"]}
    asked = sum(prot.values())
    # (id, rewind, actor, fact text, source, test on the list of samples)
    return [
        ("rivals-raise", "a", "us_rivals", "Local US pump makers raise list prices about 1.5% in Jul 2025 (they do not undercut)", "events_log.csv 2025-07-01",
         lambda S: sum(s == "raise_prices" for s in S)),
        ("customers-price", "a", "us_customers", f"Price becomes a bigger reason to lose US deals: lost-on-price share {T['us_lost_deals_price_share_monthly'][5]['price_share_pct']}% "
         "in May 2025, 33.3-50% Jun-Oct; Harbor Ridge volume Aug 2025 " f"{hr['2025-08']:g}% y/y", "us_lost_deals_price_share_monthly.csv, harbor_ridge_monthly.csv",
         lambda S: sum(s in ("ask_discount", "buy_local") for s in S)),
        ("renewals-some-lapse", "b", "service_customers", f"{lapsed} of 19 Q3 2026 contracts lapse, each after asking for a discount", "us_service_contract_renewals.csv 2026-Q3",
         lambda S: sum(1 <= sum(v == "ask_discount_and_lapse" for v in s.values()) for s in S)),
        ("renewals-count", "b", "service_customers", f"Lapses within {lapsed}+-1 (Q3 renewals 84%)", "us_service_contract_renewals.csv, events_log.csv 2026-10-16",
         lambda S: sum(abs(sum(v in ("ask_discount_and_lapse", "switch_to_local_service") for v in s.values()) - lapsed) <= 1 for s in S)),
        ("renewals-no-silent-switch", "b", "service_customers", "Nobody moves service to a local provider without asking first", "us_service_contract_renewals.csv lapse_reason",
         lambda S: sum(not any(v == "switch_to_local_service" for v in s.values()) for s in S)),
        ("fitters-resign", "d", "fitters", "Two Brno separator fitters resign on 25 Sep 2026, weeks after the decision", "events_log.csv 2026-09-25",
         lambda S: sum(x == "some_resign" for x in S)),
        ("protection-some", "c", "order_customers", f"{asked} of 11 open-order customers ask for price protection", "events_log.csv 2026-10-22, us_separator_orders_open.csv",
         lambda S: sum(abs(sum(v == "ask_protection" for v in s.values()) - asked) <= 1 for s in S)),
        ("protection-no-cancel", "c", "order_customers", "No order is cancelled or delayed (all 11 still open on 23 Nov)", "us_separator_orders_open.csv",
         lambda S: sum(not any(v in ("cancel", "delay") for v in s.values()) for s in S)),
        ("protection-who", "c", "order_customers", "The right customers ask: at least 8 of the 11 orders called correctly (ask or not)", "us_separator_orders_open.csv price_protection_requested",
         lambda S: sum(sum((s.get(o) == "ask_protection") == p for o, p in prot.items()) >= 8 for s in S)),
    ]


def counts(out):
    """Per family, how many items each sample flagged, next to what the files say: shows the direction of a miss."""
    ok = lambda L: [x for x in L if isinstance(x, dict) and "error" not in x]
    return {"protection_asks_of_11": {"files": sum(_prot().values()), **{f: [sum(v == "ask_protection" for v in s.values()) for s in ok(r["c:order_customers"])] for f, r in out.items()}},
            "service_lapses_of_19": {"files": sum(r["outcome"] == "lapsed" for r in _q3().values()),
                                     **{f: [sum(v in ("ask_discount_and_lapse", "switch_to_local_service") for v in s.values()) for s in ok(r["b:service_customers"])] for f, r in out.items()}}}


def run(samples=5, models=None, workers=6):
    models = models or MODELS
    jobs = [(fam, rid, a["id"], i) for fam in models for rid, rw in REWINDS.items() for a in rw["actors"] for i in range(samples)]
    act = {(rid, a["id"]): a for rid, rw in REWINDS.items() for a in rw["actors"]}
    out = {}

    def one(j):
        fam, rid, aid, i = j
        try:
            return j, ask(REWINDS[rid], act[(rid, aid)], models[fam])
        except Exception as e:
            return j, {"error": str(e)[:160]}
    with cf.ThreadPoolExecutor(workers) as ex:
        for j, r in ex.map(one, jobs):
            out.setdefault(j[0], {}).setdefault(f"{j[1]}:{j[2]}", []).append(r)
    table = []
    for fid, rid, aid, text, src, test in key_facts():
        row = {"id": fid, "rewind": rid, "asof": REWINDS[rid]["asof"], "fact": text, "source": src}
        for fam in models:
            S = [s for s in out[fam][f"{rid}:{aid}"] if not (isinstance(s, dict) and "error" in s)]
            n = test(S)
            row[fam] = {"shown_in": n, "of": len(S), "hit": len(S) > 0 and n >= 0.6 * len(S)}
        table.append(row)
    score = {fam: sum(r[fam]["hit"] for r in table) for fam in models}
    prot, base = _prot(), max(sum(_prot().values()), 11 - sum(_prot().values()))
    per_order = {fam: statistics.median([sum((s.get(o) == "ask_protection") == p for o, p in prot.items())
                                         for s in out[fam]["c:order_customers"] if isinstance(s, dict) and "error" not in s] or [0]) for fam in models}
    return {"made": time.strftime("%Y-%m-%d %H:%M"), "samples": samples, "models": models, "score": score, "of": len(table), "facts": table,
            "per_order_correct_median": per_order, "per_order_baseline_all_same": base,
            "counts": counts(out),
            "rewinds": {k: {"asof": v["asof"], "move": v["move"]} for k, v in REWINDS.items()}, "raw": out,
            "usage": dict(sim.USAGE)}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--samples", type=int, default=5)
    ap.add_argument("--models", default="all")
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--check", action="store_true", help="print prompts and key, no AI calls")
    ap.add_argument("--anchored", action="store_true", help="add the track record of the OTHER past moves to each prompt (leave-one-move-out)")
    a = ap.parse_args()
    ANCHORED = a.anchored
    if a.check:
        for rid, rw in REWINDS.items():
            for x in rw["actors"]:
                print(f"== {rid} {x['id']} ==\n{prompt(rw, x)}\n")
        for k in key_facts():
            print(k[:5])
        raise SystemExit
    ms = MODELS if a.models == "all" else {k: v for k, v in MODELS.items() if a.models.lower() in k.lower()}
    r = run(a.samples, ms, a.workers)
    r["anchored"] = a.anchored
    p = sim.save(r, f"{'anchored-' if a.anchored else ''}rewind-{time.strftime('%d%H%M%S')}.json")  # anchored-* so claims.py latest("rewind-*") keeps the raw test
    print(json.dumps({"score": r["score"], "of": r["of"], "per_order": r["per_order_correct_median"], "usage": r["usage"], "file": str(p)}))
