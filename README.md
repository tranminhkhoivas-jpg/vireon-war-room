# Atenos — See the response before you move (€1,000)

**Question:** How might AI help a leadership team find out how others, outside and inside the company, will respond to a strategic move, before they commit to it?

## Problem
- Leadership team of 5–8, few weeks, partial info, 1–2 meetings to decide a big move (enter market, change prices, answer tariff).
- Strategies fail because world answered in way nobody played through. Snapshots exist; back-and-forth (move → reaction → response → surprise) rarely rehearsed.
- Aim: not predict future, but expose weaknesses, interactions, opportunities otherwise invisible.
- Responses compound. Outside: competitors, legislation, customers. Inside: employees, sales teams (incentives), operations. (Examples, not a checklist.)

## Framework: Strategic Response Simulation
1. Choose a move → 2. Actors react → 3. Update the world → 4. Company responds → 5. Next round (second-order effects, surprise events); repeat 2–5 → 6. Compare alternatives and how to strengthen each.
Outputs: plans, contingencies, decision points, risks, signals to watch. Inside of each step is up to us.

## Judging
No judges' notes published on hub; the #atenos Discord channel is empty and Atenos has no public page (checked Sat 28 Nov). Judging: 5-10 min per team in the Library, pitch then demo then questions.

## Case: Vireon (fictional)
Industrial pumping/dosing equipment + separators, customers water utilities / food processors, ~€520M revenue, 11 countries. Case "today" = 2026-11-23. Bring-your-own-company also allowed.
- `Vireon-case-background.pdf` (+ `.txt`): markets, spearhead market proposal (€6M, Southeast Asia vs US), US tariff brief, current decisions.
- `Vireon-mock-data/vireon-data/`: 31 CSVs + README (decisions, assumptions, instruments/tripwires, events log, tariffs, US pipeline, Harbor Ridge distributor, margins, headcount, incentive plan 2027, prediction-market tariff probability…). Only real data: ECB FX rate.
- Key numbers from README: 10-pt tariff rise costs 13 pts margin (separator margin 31% → 18% at 5%→15% duty); 11 open US separator orders €6.2M, 4 customers ask price protection; Harbor Ridge 23% commission.

## Our entry: Vireon War Room
- `WRITEUP.md`: what we built and what it found (starts with a one-minute summary).
- `RUN.md`: how to run it (Python 3.11+, no packages; works offline without an API key using saved runs).
- `DEMO.md`: the judging format, the 3-minute pitch and demo script, and prepared answers to likely questions.
- `HUB.md`: the hub submission fields (name, tagline, short description, cover, video), ready to paste; its numbers are checked like the rest.
- `forecast_2026-11-28.md`: the sealed forecast: what all three model families expect to happen after each candidate move, with a settle date per line, so the war game can be checked against what really happens. Its sha256 is in HUB.md.
- `forecast_outcomes_template.csv`: blank outcome sheet for the sealed forecast, filled in as lines settle and scored by `warroom/score_forecast.py`
- `screenshots/`: backup for judging: one PNG per app section, the blind-spots card, the brief, the fifth-move card (`fifth-move.png`), the walk-out card (`walk-out.png`), and `demo.mp4` (about 2 min 20 s, captioned story and walkthrough); `cover-viewport.png` is the cover photo.
- `warroom/`: the code. `server.py` is the UI on http://localhost:8765; `sim.py` the actors, referee, company response and brief; `world.py` the code world model and data scan; `robust.py` the seed ensembles, cross-model runs, fresh-seed holdout and the fifth move; `flip.py` the decision-flip finder and regret; `predict.py` the predict-first questions; `rewind.py` the backtest against Vireon's own past moves; `tie.py` the 20-seed price tie and regret; `budget.py` where the EUR 6M goes; `custtest.py` the customer-call rule; `claims.py` re-checks every headline number in WRITEUP and DEMO against the saved runs; `shots.mjs` and `record.mjs` remake the screenshots and video. All logged runs are in `warroom/runs/`.

## Files here
- `Atenos-challenge-brief.pdf` (+ `.txt`)
- `Vireon-case-background.pdf` (+ `.txt`)
- `Vireon-mock-data/` (unzipped)

Demo room Sunday: **Library**.
