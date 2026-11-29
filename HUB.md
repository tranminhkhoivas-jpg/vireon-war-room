# Hub submission fields (Atenos challenge): ready to paste

The hub write-up is still empty. You fill it in and press Submit yourself; nothing here is posted automatically. The numbers below are checked against the saved runs by `warroom/claims.py`, like WRITEUP.md and DEMO.md.

**Project name:** Vireon War Room

**Tagline:** Play the move against the people who will answer it, before you commit.

**Description:**

*The problem.* Vireon must answer a 15% US tariff and place a EUR 6M growth budget in December. Each option draws answers from US rivals, customers, the distributor, regulators, the Brno plant, its own sales force and the Southeast Asia hiring market, and each answer changes the next.

*What we built.* A war room that plays each move against those people before Vireon commits: three rounds, up to 20 seeds per move, three AI model families. What it tells leadership, in decision order:

1. **Decide:** do not add the plain surcharge: it has the largest worst regret of the three price moves on 20 seeds per model family (EUR 679k). Hold prices or surcharge with protection for the four customers who asked; which is better depends on the model family.
2. **Fix:** the proposal survives; its hidden flaw is the incentive plan. Under the current plan the sales force discounts to book US volume in 52 of 60 runs with the surcharge (51 of 60 with prices held); after a December rewrite, in none. What that is worth rests on one number Vireon's finance team has: the cost of a round of discounting. We assumed EUR 150k; the rewrite pays if it costs more than about EUR 0 to 20k per round with the surcharge and EUR 20k to 120k with prices held, depending on the model family.
3. **Test before the meeting:** call the seven customers who did not ask for protection. If even one would accept a 10% surcharge as it stands, choose surcharge with protection plus the rewrite; if all seven push back, holding prices plus the rewrite.
4. **Budget:** splitting the EUR 6M beats all-SEA in 44 of 60 paired runs, but only because of our assumed cost of moving the money mid-year, and the runs give no return on the money itself. So get the real switch cost and put it in front of the December review.
5. **How far to trust it:** rewound to four moves Vireon really made, every model family expected 7-11 of 11 customers to ask for price protection; four did, so simulated pushback is likely overstated. And when we forced one side of each chain reaction the runs showed, none of the 6 observed links it covers held up, and one reversed.

What is different from a role-play: the team predicts first, the actors are checked against Vireon's real past moves, chain reactions are forced before we claim them, and three model families must agree.

*Behind step 2.* At our assumed EUR 150k per round it helps in 49 of 60 paired runs with the surcharge and 45 of 60 with prices held, and a move with the rewrite has the smallest worst regret in every one of 500 seed resamples.

So the December review has three numbers to fetch: the real cost of a round of discounting (step 2), what the seven customers say (step 3), and the real cost of moving the budget mid-year (step 4). The first number decides whether the rewrite is worth doing at all (near zero it is a toss-up with simply holding prices); the second decides which price move goes with it.

Our first headline, on 5 seeds, flipped at 20 seeds, so every number in steps 1 to 4 is from 20 seeds per model family; the trust checks in step 5 use 5 per move. The full history is in the write-up.

*How it works, and what is AI about it.* AI models play the actors over three rounds; plain code computes every euro, so no actor can invent a number. Each round follows the brief's loop (move, answers, world update, Vireon's response, surprise events), then an AI-written brief compares the alternatives. Every move is replayed on several seeds under three model families and scored by regret: how far it falls behind the best move in each case. The last screen puts the decision, the three numbers to fetch and the limits of the evidence on one printable card. Saved runs replay with no AI calls, and a check fails if any number drifts from the data.

*What's next.* Make the customer call (step 3), mix model families inside one game, and plug in live CRM and plant data. What the three model families expect after each move is sealed, line by line with dates, in `forecast_2026-11-28.md` (sha256 541014cfc4601cb36b6c569506562af8853a27992f5f333f94998e6a9936d297); `warroom/score_forecast.py` refuses an edited file and scores it against what really happens.

**Challenge picked:** Atenos - See the response before you move.

**Cover photo:** `atenos-strategy/screenshots/cover-viewport.png` (section 1, readable as a thumbnail; `walk-out.png` is the conclusion card if you prefer it, but its text is small at card size).

**Demo video:** `atenos-strategy/screenshots/demo.mp4` (about 2 min 20 s, captioned, with quiet music and sound effects; an animated story of the problem, a walkthrough of the app, then why it beats other approaches). Hosted link below.

**Slides:** `atenos-strategy/polish/slides.pdf` (10 slides, frames from the video).

**Public repo and hosted demo:** repo https://github.com/tranminhkhoivas-jpg/vireon-war-room; live demo (no key, Replay and saved briefs) https://tranminhkhoivas-jpg.github.io/vireon-war-room/demo/; video https://tranminhkhoivas-jpg.github.io/vireon-war-room/polish/demo-final.mp4; slides https://tranminhkhoivas-jpg.github.io/vireon-war-room/polish/slides.pdf.

**Code for the judges:** attach `atenos-strategy/vireon-war-room.zip` (about 48 MB: code, saved runs, case files, screenshots, video). Unzip, then `python atenos-strategy/warroom/server.py` and open http://localhost:8765. Needs only Python 3.11; replays, saved briefs and all checks work with no key. Tested from a fresh unzip: the claim check (`python atenos-strategy/warroom/claims.py`) passes.

**Full write-up:** `atenos-strategy/WRITEUP.md`. Attach or link it rather than pasting all of it, so the five lines above stay what a judge reads first.
