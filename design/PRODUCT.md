# Product

Vireon War Room: a strategic response simulation for a leadership team. Entry for the Atenos challenge "See the response before you move" at PromptHack 05. Written by the designer (`adesign`) from HUB.md, DEMO.md and the challenge brief; the question tool is blocked in the agent loop, so nothing here was confirmed in an interview (assumptions are marked).

## Platform
web

## Stack
One static file, `warroom/web/index.html`, served by `warroom/server.py` (Python standard library) at http://localhost:8765. No build step, no dependencies. Must work offline, so fonts are embedded.

## Users
- First: three or four Atenos judges (strategy consultants) in a library room, 5 to 10 minutes per team, watching a laptop or a projector in daylight while the presenter drives.
- Then: a leadership team of five to eight people with one or two meetings before a December budget review (the fictional Vireon).

## Product Purpose
Play a strategic move (tariff response, EUR 6M growth budget) against the people who will answer it, before the company commits. The team predicts first, AI actors answer over three rounds, code computes every number, and the same move is replayed on many seeds under three AI model families so one lucky run cannot pass as a finding.

## Positioning
Not a role-play. Four things make it different: the team predicts first; the actors are checked against Vireon's real past moves; chain reactions are forced before they are claimed; three model families must agree.

## Operating Context
A live demo (DEMO.md, 3 minutes): ask the judges one prediction, press Replay, read the blind-spots card, show the 20-seed evidence, end on the printable walk-out card. The page is a working tool with seven steps; it is also the thing the judges remember.

## Capabilities and Constraints
- Content is frozen: every number, claim, date and label value comes from saved runs or is checked by `warroom/claims.py`.
- The JavaScript that calls the API and the Play / Replay / brief logic must not change. Element ids are used by `warroom/shots.mjs` and `polish/capture.mjs`.
- Play spends AI credit; Replay and saved briefs are free.
- Must hold at 1440, 1280 and 375 px. The walk-out card prints alone.

## Brand Commitments
- Light. No dark theme, no purple or neon gradients, no glowing glass cards, no SaaS template (user, 29 Nov 2026).
- Must not look like the Viran entry: two different studios.
- Outside actors and inside actors keep two distinct colours.

## Evidence on Hand
Saved runs (20 seeds per model family), saved briefs, the rewind test, the chain audit, the walk-out card data (`runs/walkout.json`).

## Product Principles
- Honest about its limits: it says where the models disagree and where it is likely wrong.
- Numbers come from code, never from the AI.
- One next action per step.

## Accessibility & Inclusion
WCAG AA contrast, keyboard focus visible, `prefers-reduced-motion` respected, no information by colour alone.
