# Direction: the response chart (Vireon War Room website)

Designer: `adesign`, claude-fable-5-2 via Claude Code, Sun 29 Nov 2026. Skill: `impeccable` (new-work, replacement world). The question tool is blocked in the loop, so the direction was chosen unattended from the brief; product truth is in `design/PRODUCT.md`.

## The idea in one sentence
The move and every answer to it are drawn like a railway graphic timetable: three rounds across, the actors down, Vireon the thick line in the middle, and a line is inked the moment an actor answers.

## Why this world
A graphic timetable (Ibry's Paris-Lyon chart of 1885, printed by E.J. Marey; today's Swiss "Bildfahrplan") is the oldest picture of many parties moving against each other over time, and strategy people know it from Tufte. It refuses the two pages this category always ships: the dark "war room" command centre, and its opposite, the cream-paper serif essay. Mode: Operate (a working tool with seven steps), so the world lends only type, palette, density and one signature move; the layout, navigation and controls stay standard web ones.

Grounded list (ordered by resonance; the roll assigned number 6): 1 Kriegsspiel table, 2 board pack, 3 annotated chess score, 4 theatre prompt book, 5 ensemble weather chart, 6 graphic timetable, 7 pre-registered lab notebook. Seed: `seed:2e6e172a8004066a`.
Dealt challengers, all declined (they lose on audience identification and on product clarity). Raises kept from them:
- Labanotation score, the centre staff: Vireon is the axis of every round; outside answers sit on one side of it, inside answers on the other, and that symmetry never breaks.
- Boarding pass and gate board, change holds its colour: whatever changed or needs the eye (the current step, the next action, a chosen option, a fired tripwire) stays marked in yellow until the visitor has passed it.

## Palette (light; every text pair is WCAG AA)
| Role | Value | Used for |
|---|---|---|
| Cover yellow | `#FFD21F` | the hero (the timetable's cover), the current step, the one next action per section, chosen options |
| Paper | `#F5F6F2` | page ground |
| Sheet | `#FFFFFF` | tables, the chart, the walk-out card |
| Ink | `#14181F` | text, Vireon's line, heavy rules |
| Mute | `#4F5963` | secondary text |
| Rule | `#D3D8D2` | hairlines, chart grid |
| Outside line (blue) | `#1B45B4` | actors outside the company |
| Inside line (orange) | `#B45309` | actors inside the company |
| Alert red / amber / green | `#C8102E` / `#8A5A00` on `#FFF3B8` / `#18794E` | severity and tripwire states, always with a shape or a word as well |

## Type
- Display: **Sofia Sans Extra Condensed 800** (timetable headline; h1, section titles, round heads, big labels).
- Text and data: **Sofia Sans** 400 / 600 / 800, tabular figures in every table and metric.
- Both are embedded in the page as woff2 (the demo must work offline). Sources in `design/fonts/` (Google Fonts, OFL).
- No italics, no monospace costume (code names only).

## Shell and signature move
- First viewport: the yellow cover with the title on the left and the response chart on the right, then the route strip (seven steps as stations on a line, the current one filled yellow, step 7 the terminus).
- Signature move: the **response chart** (hero, and above the rounds in step 3). Before a run every line is a thin dashed "scheduled" line. During Play or Replay each answer inks its line in blue or orange and prints the action beside the actor; a surprise puts a yellow diamond on Vireon's line. It reads the same DOM the page already renders (a MutationObserver on `#rounds`), so no API or Play / Replay logic is touched.
- Motion: only the inking of a line (350 ms) and the existing entrance of an answer; both off under `prefers-reduced-motion`.
- Sections keep their order, ids and text. Step 3 keeps outside answers left and inside answers right of a black centre line.

## References (screenshots in this folder; ideas taken, nothing copied)
- `ref-1-graphic-timetable.png` (Wikipedia, "Time-distance diagram"): the form itself. Lines that leave and return, crossing over a ruled grid; time across, places down.
- `ref-2-pudding-yard-sale.png` (The Pudding, "yard sale"): one drawn object carries the whole first screen; the story starts with the thing, not with a headline about it.
- `ref-3-ft-visual-vocabulary.png` (Financial Times, Visual Vocabulary): flat colour fields, one chart per job, labels on the marks instead of a legend.
- `ref-4-swisstopo.png` (swisstopo): Swiss public-service clarity: white ground, one red, calm grotesque, generous rules.
- `ref-5-ft-book-award.png` (FT interactive): dense text made readable with rules and columns rather than boxes.

## Files
- `design/site.css`, `design/body.html`, `design/chart.js`: the source of the page's style, static markup and chart. `python atenos-strategy/design/apply.py` splices them (and the fonts) into `warroom/web/index.html`; the page's own script block is left as it is.
- `design/shoot.mjs`: screenshots at 1440, 1280 and 375 px after a Replay (no AI calls), console errors and overflow check.
- `design/site-1440.png`, `site-1280.png`, `site-375.png`: current first screens. `design/view/`: whole-page slices. `design/old/site-1440-before.png`: the dark page this replaces.
