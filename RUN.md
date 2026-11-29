# Vireon War Room: how to run the demo

**Presenter, in 30 seconds:** run `python atenos-strategy/warroom/server.py`, open http://localhost:8765, then in section 4 open the newest saved brief. If the network or key fails, replay a saved run instead (no AI calls); if the laptop fails, use `atenos-strategy/screenshots/` and `demo.mp4`.

Needs Python 3.11+ and nothing else (standard library only, no pip install).

- To play live, you need an OpenRouter key, set as the environment variable `OPENROUTER_API_KEY` or in a project-root `.env` file as `OPENROUTER_API_KEY=...`.
- Without a key, everything saved still works: replay any run, open any saved brief, and sections 5 and 6. Pressing Play shows a clear "No OpenRouter key" message; it does not fake a run.

One command, from the project root:

```
python atenos-strategy/warroom/server.py
```

Open http://localhost:8765

## What to click (live demo, about 3 minutes)
1. **Section 1** shows what Vireon's own data already says before any AI runs (6 cross-file findings, each with source files).
2. **Section 2**: pick a US tariff response and a spearhead choice. "Who answers for Vireon": `AI leadership` (automatic) or `Our team picks each round` (the room chooses between up to three AI-proposed responses after every round).
   **Section 2b** (optional, no AI): type the names of the people in the room and let each pick what they expect five actors to do. After the run or replay, a blind-spots card under the board compares their picks with this run and with every saved run under three model families.
3. Press **Play 3 rounds** (about 60-90 s, about USD 0.02 in AI calls). Watch outside actors (blue) and inside actors (amber) react, the world update (surprises, referee notes), the tripwires and the risk list on the right.
4. **Section 4**: tick 2-4 saved runs (one per move) and press **Compare selected runs** for the leadership brief (about 60 s): what you would have missed, how the effects compound, openings, beliefs to test before committing, alternatives side by side, decision points, contingencies, signals to watch.

5. **Section 5** shows whether each move holds up across seeds, tariff worlds (deal / no deal) and three AI model families (Claude Haiku, Gemini, DeepSeek). The card to act on is "Settling the price tie": it opens on the 20-seed regret table with the December incentive rewrite raced as two more rows (surcharge with protection plus the rewrite has the smallest worst regret), then the paired comparisons. Below it: the chain audit, the budget card (where the EUR 6M goes, and the switch test) and the customer-call card (pick how many of the seven customers would accept a surcharge; it shows the move). The earlier 5-seed tables and the 5-seed regret table stay above for the history.

6. **Section 6** shows where the ranking of moves flips, if one assumption cost were wrong. Rebuild it with `python atenos-strategy/warroom/flip.py` (no AI, a few seconds). It also splits the incentive-counterfactual gain into assumption and modelled lines. The brief uses it for its "Beliefs to test before committing" cards.
7. **Section 7, "Walk out with"** is the one page for the December review: the decision, the three numbers to fetch (who has each, what it changes) and the trust limits. `python atenos-strategy/warroom/claims.py` writes it to `runs/walkout.json` from the checked numbers; printing the page prints only this card. Close the demo on it.

Backup without network: pick a file under **Replay a saved run** and press **Replay** (a full 3-round run streams in about 20 s). Then, in section 4, pick the newest `synthesis-*.json` under "open a saved brief" and press **Open**. Sections 5 and 6 load from saved files with no AI calls.

Backup with no laptop demo at all: `atenos-strategy/screenshots/` holds one PNG per section (`section-1.png` to `section-7.png`) and the key cards (`blind-spots.png`, `brief.png`, `fifth-move.png`, `calibration.png`, `tripwires.png`, `metrics.png`), taken from a replay of `surcharge-sea-s7.json` with test predictions from Ana and Ben and the brief `synthesis-170122.json`. To retake them (no AI calls, needs the server running and Chrome): `node atenos-strategy/warroom/shots.mjs atenos-strategy/screenshots`. The same folder has `demo.mp4`, a captioned video of about 2 min 20 s (an animated story of the problem, a walkthrough of the app, then why it beats other approaches; no sound), a copy of `polish/demo-final.mp4`, made with Remotion in `polish/video/`. The older plain walkthrough can be remade (no AI calls, needs the server, Chrome and ffmpeg) with `node atenos-strategy/warroom/record.mjs <out.mp4>`.

Judge package: `atenos-strategy/vireon-war-room.zip` is the whole `atenos-strategy/` folder (no `.env`, no `__pycache__`). Rebuild it after any change by zipping that folder again.

## Rebuild the ensemble (section 5)
```
python atenos-strategy/warroom/robust.py --seeds 5 --fixinc
```
About 40 runs, USD 0.7, 20-30 min; finished runs in `runs/ensemble/` are skipped. `--aggregate-only` rebuilds the summary without AI calls.

Cross-model check: `python atenos-strategy/warroom/robust.py --actor-model deepseek/deepseek-v4-flash --moves hold-sea,surcharge-sea,surcharge_protect-sea,us_assembly-split` (20 runs, about USD 0.24, about 10 min with 4 workers). It writes `runs/ensemble-<model>/` and `runs/xmodel-<model>-<time>.json`, which section 5 and the brief pick up.

Stress tests (opt-in, reported in WRITEUP, not in the UI):
- `python atenos-strategy/warroom/robust.py --holdout --seeds 5`: the 4 moves on fresh seeds 6-10 (20 runs, about USD 0.34), into `runs/ensemble-holdout/` and `runs/holdout-<time>.json`, which compares the GM ranking per tariff world with seeds 1-5 (`same_top`, `same_order`).
- `python atenos-strategy/warroom/robust.py --extra --fixinc --seeds 15 --moves hold-sea,surcharge_protect-sea,surcharge_protect-sea-fixinc [--actor-model <family>]`: seeds 6-20 of the three price candidates into sibling `-extra` folders, so the seed 1-5 folders the write-up cites stay unchanged. Then `python atenos-strategy/warroom/tie.py` (no AI, seconds) pairs the moves by seed per family and saves `runs/tie-<time>.json`, shown in section 5 as "Settling the price tie".
- `python atenos-strategy/warroom/seal.py` (no AI, seconds): writes `atenos-strategy/forecast_<date>.md`, the reactions all three model families expect after holding prices and after the surcharge with protection, each with the date it settles and its seeds under the other move, and prints the file's sha256 (the hash in HUB.md; `claims.py` fails if they differ).
- `python atenos-strategy/warroom/score_forecast.py --move hold [--outcomes outcomes.csv] [--as-of 2027-02-28]` (no AI, seconds): refuses unless the forecast still has the sha256 printed in HUB.md; without `--outcomes` it writes `forecast_outcomes_template.csv` (one row per line, H1.. for holding prices, S1.. for surcharge with protection); with it, prints how many settled lines came true, split into "this move only" (tests the advice) and "under both moves" (tests the world model), for the move Vireon actually took.
- `python atenos-strategy/warroom/robust.py --force sea_market:smooth_hiring:2 --seeds 5 --moves hold-sea --actor-model <family>` (and the opposite action, and `sales_org:comply_with_plan:2` / `sales_org:push_us_volume_discounts:2`): fixes one actor's action in one round, everything else plays freely; runs go to `runs/ensemble-force-<family>/`. The 40 runs we used cost about USD 1.13.
- `python atenos-strategy/warroom/chains.py` (no AI, under a minute): the chain audit. Tests every "actor A does x, actor B answers next round" pair in the saved runs, compares with shuffled data, and checks the links the forced runs cover; writes `runs/chains-<time>.json`, shown in section 5 of the war room.
- `python atenos-strategy/warroom/robust.py --budget --fixinc --seeds 20 [--actor-model <family>]`: the budget half of the decision, holding prices with the EUR 6M split or all in the US (and split with the rewrite), seeds 1-20; runs go to `runs/ensemble-budget[-<family>]/`. The 180 runs across three families cost about USD 4.3.
- `python atenos-strategy/warroom/budget.py` (no AI, seconds): pairs those runs by seed with all-SEA (hold-sea, and hold-sea-fixinc for the rewrite), counts what the actors did differently and the 12-month GM difference with and without the assumed EUR 250k cost of moving the budget mid-year; writes `runs/budget-<time>.json`. No return on the EUR 6M is modelled in either market.
- `python warroom/custtest.py`: the customer-call rule (how many of the seven other customers must accept a surcharge for the pick to change), from the saved runs, zero AI calls.
- `python atenos-strategy/warroom/robust.py --strengthened --seeds 5` (and again with `--actor-model google/gemini-3.8-flash` and `--actor-model deepseek/deepseek-v4-flash`): the fifth move (surcharge with protection, incentive plan fixed in December, temps and waiver filing committed up front) on seeds 1-5, into `runs/ensemble-strengthened[-<model>]/` and `runs/strengthened-<family>-<time>.json`, paired by seed with that family's menu moves (15 runs, about USD 0.40).
- `python atenos-strategy/warroom/robust.py --actor-model google/gemini-3.8-flash --fixinc --moves surcharge_protect-sea-fixinc --seeds 5` (and with `--actor-model deepseek/deepseek-v4-flash`) plays the walk-out move under another family into `runs/ensemble-fixinc-<family>/` and saves `runs/fixinc-<family>-*.json`; `python atenos-strategy/warroom/robust.py --fixinc --aggregate-only --moves surcharge_protect-sea-fixinc` writes the Claude Haiku file from the base runs (zero calls). The app's walk-out card reads these files.
- `python atenos-strategy/warroom/robust.py --employees --seeds 3`: adds the Brno fitters as a ninth actor (12 runs, about USD 0.22), into `runs/ensemble-employees/` and `runs/employees-<time>.json`.
- `python atenos-strategy/warroom/robust.py --shock rushholt_cancel --moves surcharge-sea`: Rushholt cancels in December on the same 5 seeds (about USD 0.09), into `runs/ensemble-shock/` and `runs/shock-<time>.json`.

## Rewind test (does it match what already happened?)
```
python atenos-strategy/warroom/rewind.py --samples 5
python atenos-strategy/warroom/rewind.py --samples 5 --anchored   # each prompt also lists the real outcomes of the OTHER past moves; saves runs/anchored-rewind-<time>.json
python atenos-strategy/warroom/robust.py --anchored --actor-model google/gemini-3.8-flash --seeds 5   # customers see the track record in the main runs (also deepseek/deepseek-v4-flash); summary runs/anchored-<family>-<time>.json
```
Replays four moves Vireon really made (Jun 2025 pump surcharge, Jun 2026 service at list, Aug 2026 Brno assembles US orders, Oct 2026 tariff rise) with actors that see only facts dated before each move, under all three model families, and scores them against 9 facts from the case files (78 calls, about USD 0.09, 2-3 min). `--check` prints the prompts and the answer key with no AI calls. Writes `runs/rewind-<time>.json`, shown in section 5.

## Check the write-up against the runs
```
python atenos-strategy/warroom/claims.py
```
No AI calls, a few seconds. It recomputes 117 headline phrases in WRITEUP.md, DEMO.md and HUB.md from the saved runs (GM table, cross-model medians, cancellations, regret, counterfactual, flip thresholds, the Brno fitters batch, the forced shock, the rewind test) and checks that each one appears. It also re-runs the brief's superlative check on the newest saved brief. Then it checks that every EUR amount in each file is either recomputed in a phrase of that same file or a listed case fact, so a stale number fails too. It does the same for every "x of y" count (for example "13 of 15"): each must sit inside a recomputed phrase or be a listed case fact. Exit 0 means the prose matches the data.

## CLI
```
python atenos-strategy/warroom/sim.py --tariff surcharge --spearhead sea --seed 7
```
`--tariff`: hold | surcharge | surcharge_protect | us_assembly; `--spearhead`: sea | us | split; `--pct` surcharge percent. Runs are saved in `atenos-strategy/warroom/runs/`.
