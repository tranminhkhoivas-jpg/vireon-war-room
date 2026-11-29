import React from "react";
import { AbsoluteFill, Composition, continueRender, delayRender, Easing, interpolate, OffthreadVideo, Sequence, spring, staticFile, useCurrentFrame, useVideoConfig } from "remotion";
import shots from "./shots.json";

// Story cut (RULES Polish phase, ~12:05): 2D code cartoon (problem) -> how it works -> kinetic numbers ->
// walkthrough PLACEHOLDER (until adesign posts site ready) -> cartoon close (why this beats other approaches) -> end card.
// Every fact and number is from atenos-strategy/HUB.md. Look: adesign's design/DIRECTION.md (timetable palette, Sofia Sans + Extra Condensed 800).
const PAPER = "#F5F6F2";
const YEL = "#FFD21F";
const OUT = "#1B45B4";
const INS = "#B45309";
const INK = "#14181F";
const MUTED = "#4F5963";
const ACC = OUT;
const RED = "#C8102E";
const GREEN = "#18794E";
const SKIN = "#f2d2b4";
const FONT = "Sofia Sans, system-ui, sans-serif";
const DISP = "Sofia Sans Extra Condensed, Sofia Sans, sans-serif";
const S = (sec: number) => Math.round(sec * 30);

// the site's fonts (design/fonts, OFL), held with delayRender until loaded
const storyFonts = delayRender("story fonts");
Promise.all([
  new FontFace("Sofia Sans", `url(${staticFile("sofia-sans-latin.woff2")})`, { weight: "100 900" }).load(),
  new FontFace("Sofia Sans Extra Condensed", `url(${staticFile("sofia-sans-extra-condensed-800-latin.woff2")})`, { weight: "800" }).load(),
]).then((fs) => { fs.forEach((f) => document.fonts.add(f)); continueRender(storyFonts); });

const pop = (f: number, fps: number, delay = 0) => spring({ frame: f - delay, fps, config: { damping: 13, mass: 0.7 } });
const fadeIn = (f: number, a: number, b: number) => interpolate(f, [a, b], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });

type Mood = "ok" | "shock" | "happy" | "smug";
// one cartoon person, drawn in SVG; bobs gently, pops in at `delay`
const Person: React.FC<{ x: number; y: number; c: string; mood?: Mood; s?: number; label?: string; delay?: number; hair?: string }> = ({ x, y, c, mood = "ok", s = 1, label, delay = 0, hair = INK }) => {
  const f = useCurrentFrame();
  const { fps } = useVideoConfig();
  const p = pop(f, fps, delay);
  const bob = Math.sin((f + delay * 3) / 10) * 3;
  const shake = mood === "shock" ? Math.sin(f * 1.7) * 2 : 0;
  const eye = mood === "shock" ? 9 : 5;
  const mouth =
    mood === "happy" ? <path d="M-14 -30 Q0 -14 14 -30" stroke={INK} strokeWidth={5} fill="none" strokeLinecap="round" />
    : mood === "shock" ? <ellipse cx={0} cy={-25} rx={8} ry={11} fill={INK} />
    : mood === "smug" ? <path d="M-12 -27 Q4 -20 14 -32" stroke={INK} strokeWidth={5} fill="none" strokeLinecap="round" />
    : <path d="M-11 -27 L11 -27" stroke={INK} strokeWidth={5} strokeLinecap="round" />;
  return (
    <div style={{ position: "absolute", left: x - 90 * s, top: y - 120 * s + bob, width: 180 * s, transform: `scale(${p}) translateX(${shake}px)`, transformOrigin: "50% 100%", textAlign: "center" }}>
      <svg width={180 * s} height={240 * s} viewBox="-90 -120 180 240">
        <rect x={-46} y={8} width={92} height={110} rx={38} fill={c} stroke={INK} strokeWidth={5} />
        <circle cx={0} cy={-40} r={44} fill={SKIN} stroke={INK} strokeWidth={5} />
        <path d="M-44 -48 Q-40 -92 0 -88 Q40 -92 44 -48 Q30 -70 0 -68 Q-30 -70 -44 -48Z" fill={hair} stroke={INK} strokeWidth={4} />
        <circle cx={-16} cy={-44} r={eye} fill={mood === "shock" ? "#fff" : INK} stroke={INK} strokeWidth={mood === "shock" ? 4 : 0} />
        <circle cx={16} cy={-44} r={eye} fill={mood === "shock" ? "#fff" : INK} stroke={INK} strokeWidth={mood === "shock" ? 4 : 0} />
        {mood === "shock" ? <><circle cx={-16} cy={-44} r={3} fill={INK} /><circle cx={16} cy={-44} r={3} fill={INK} /></> : null}
        {mouth}
      </svg>
      {label ? <div style={{ font: `700 28px ${FONT}`, color: INK, marginTop: -4, whiteSpace: "nowrap" }}>{label}</div> : null}
    </div>
  );
};

const Bubble: React.FC<{ x: number; y: number; w: number; text: string; delay: number; tail?: "left" | "right"; tone?: string }> = ({ x, y, w, text, delay, tail = "left", tone = "#fff" }) => {
  const f = useCurrentFrame();
  const { fps } = useVideoConfig();
  const p = pop(f, fps, delay);
  return (
    <div style={{ position: "absolute", left: x, top: y, width: w, transform: `scale(${p})`, transformOrigin: tail === "left" ? "0% 100%" : "100% 100%", background: tone, border: `4px solid ${INK}`, borderRadius: 22, padding: "16px 22px", font: `600 30px/1.25 ${FONT}`, color: INK, boxShadow: `6px 6px 0 ${INK}` }}>
      {text}
      <div style={{ position: "absolute", bottom: -22, left: tail === "left" ? 40 : "calc(50% - 16px)", width: 0, height: 0, borderLeft: "16px solid transparent", borderRight: "16px solid transparent", borderTop: `22px solid ${INK}` }} />
    </div>
  );
};

const Caption: React.FC<{ text: string; at?: number }> = ({ text, at = 0 }) => {
  const f = useCurrentFrame();
  const o = fadeIn(f, at, at + 8);
  return (
    <AbsoluteFill style={{ justifyContent: "flex-end" }}>
      <div style={{ opacity: o, background: INK, padding: "24px 160px 30px", display: "flex", justifyContent: "center" }}>
        <div style={{ maxWidth: 1500, color: PAPER, font: `600 38px/1.3 ${FONT}`, textAlign: "center", textWrap: "balance" } as React.CSSProperties}>{text}</div>
      </div>
    </AbsoluteFill>
  );
};

const Scene: React.FC<{ children: React.ReactNode; bg?: string }> = ({ children, bg = PAPER }) => {
  const f = useCurrentFrame();
  return <AbsoluteFill style={{ backgroundColor: bg, fontFamily: FONT, opacity: fadeIn(f, 0, 8) }}>{children}</AbsoluteFill>;
};

// ---------- 1. title ----------
const Title: React.FC = () => {
  const f = useCurrentFrame();
  const { fps } = useVideoConfig();
  const words = ["See", "the", "response", "before", "you", "move"];
  return (
    <Scene bg={YEL}>
      <AbsoluteFill style={{ justifyContent: "center", padding: "0 200px" }}>
        <div style={{ font: `800 36px ${FONT}`, color: INK, opacity: fadeIn(f, 0, 10) }}>Vireon War Room</div>
        <div style={{ font: `800 150px/1.02 ${DISP}`, color: INK, letterSpacing: "-0.03em", margin: "24px 0", maxWidth: 1300 }}>
          {words.map((w, i) => {
            const p = pop(f, fps, 6 + i * 4);
            return <React.Fragment key={w}><span style={{ display: "inline-block", marginRight: 28, transform: `translateY(${(1 - p) * 60}px)`, opacity: p, color: INK, borderBottom: w === "move" ? `12px solid ${INK}` : undefined }}>{w}</span>{w === "response" ? <br /> : null}</React.Fragment>;
          })}
        </div>
        <div style={{ font: `400 42px/1.35 ${FONT}`, color: INK, opacity: fadeIn(f, 40, 55) }}>Play the move against the people who will answer it, before you commit.</div>
        <div style={{ font: `600 30px ${FONT}`, color: INK, marginTop: 30, opacity: fadeIn(f, 55, 70) }}>Team milk · Atenos challenge</div>
      </AbsoluteFill>
    </Scene>
  );
};

// ---------- 2. cartoon open: the board signs a slide, then the world answers ----------
const BOARD: { x: number; c: string; hair: string }[] = [
  { x: 330, c: "#2d3440", hair: "#3a2a1e" },
  { x: 560, c: "#4F5963", hair: "#9c6b3c" },
  { x: 790, c: "#6c7a70", hair: INK },
];
const Boardroom: React.FC<{ mood: Mood; crack: number; stamp: number; dim?: number }> = ({ mood, crack, stamp, dim = 0 }) => (
  <>
    {/* wall slide */}
    <div style={{ position: "absolute", left: 230, top: 70, width: 720, height: 400, background: "#fff", border: `5px solid ${INK}`, borderRadius: 12, boxShadow: `8px 8px 0 ${INK}`, padding: "34px 40px", transform: `rotate(${crack * -3}deg)`, opacity: 1 - dim * 0.4 }}>
      <div style={{ font: `700 26px ${FONT}`, color: MUTED }}>December plan</div>
      <div style={{ font: `800 58px/1.15 ${DISP}`, color: INK, marginTop: 14, textWrap: "balance" } as React.CSSProperties}>Answer the 15% US tariff.<br />Put the EUR 6M growth<br />budget to work.</div>
      <div style={{ display: "flex", gap: 12, marginTop: 16, height: 56, alignItems: "flex-end" }}>
        {[24, 38, 56].map((h, i) => <div key={i} style={{ width: 50, height: h, background: i === 2 ? YEL : "#D3D8D2", border: `3px solid ${INK}` }} />)}
      </div>
      <div style={{ position: "absolute", right: 36, bottom: 40, transform: `rotate(-14deg) scale(${stamp})`, border: `6px solid ${GREEN}`, color: GREEN, font: `800 60px ${DISP}`, padding: "6px 18px", borderRadius: 10 }}>APPROVED</div>
      <svg style={{ position: "absolute", inset: 0 }} width={720} height={400}>
        <polyline points="610,0 590,110 640,190 600,290 630,400" fill="none" stroke={RED} strokeWidth={7} strokeDasharray={600} strokeDashoffset={600 * (1 - crack)} />
        <polyline points="640,190 680,230 720,215" fill="none" stroke={RED} strokeWidth={6} strokeDasharray={300} strokeDashoffset={300 * (1 - crack)} />
      </svg>
    </div>
    {/* table */}
    <div style={{ position: "absolute", left: 180, top: 760, width: 820, height: 60, background: "#8b6a4f", border: `5px solid ${INK}`, borderRadius: 14 }} />
    {BOARD.map((b, i) => <Person key={i} x={b.x + 30} y={650} c={b.c} hair={b.hair} mood={mood} delay={i * 4} />)}
  </>
);

const WORLD: { x: number; y: number; c: string; label: string; say: string; bx: number; by: number; tail: "left" | "right" }[] = [
  { x: 1260, y: 300, c: OUT, label: "US distributor", say: "We steer deals to local brands.", bx: 1070, by: 40, tail: "right" },
  { x: 1680, y: 300, c: "#3d66d1", label: "Customers", say: "Protect our price, or we go.", bx: 1490, by: 40, tail: "right" },
  { x: 1260, y: 712, c: "#12337f", label: "US rivals", say: "Their price went up. Ours did not.", bx: 1070, by: 452, tail: "right" },
  { x: 1680, y: 712, c: INS, label: "Own sales force", say: "Discount to book the volume.", bx: 1490, by: 452, tail: "right" },
];
const OpenCartoon: React.FC = () => {
  const f = useCurrentFrame();
  const { fps } = useVideoConfig();
  const stamp = pop(f, fps, S(2));
  const crack = interpolate(f, [S(16), S(17.2)], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
  const mood: Mood = f < S(6.5) ? "smug" : f < S(15.5) ? "ok" : "shock";
  return (
    <Scene>
      <Boardroom mood={mood} crack={crack} stamp={stamp} />
      <Sequence from={S(6.5)} layout="none">
        {WORLD.map((w, i) => <Person key={w.label} x={w.x} y={w.y} c={w.c} label={w.label} s={0.9} delay={i * 18} mood={f > S(15.5) ? "smug" : "ok"} />)}
        {WORLD.map((w, i) => <Bubble key={w.say} x={w.bx} y={w.by} w={380} text={w.say} delay={10 + i * 18} tail={w.tail} />)}
      </Sequence>
      <Sequence from={0} durationInFrames={S(6.5)} layout="none"><Caption text="December. Vireon must answer a 15% US tariff and place a EUR 6M growth budget." /></Sequence>
      <Sequence from={S(6.5)} durationInFrames={S(9.5)} layout="none"><Caption text="Each option draws answers from rivals, customers, the distributor and its own sales force. Each answer changes the next." /></Sequence>
      <Sequence from={S(16)} layout="none"><Caption text="The slide said yes. It never showed who answers the move." /></Sequence>
    </Scene>
  );
};

// ---------- 3. how it works: animated diagram ----------
const Box: React.FC<{ x: number; y: number; w: number; title: string; sub: string; delay: number; c: string }> = ({ x, y, w, title, sub, delay, c }) => {
  const f = useCurrentFrame();
  const { fps } = useVideoConfig();
  const p = pop(f, fps, delay);
  return (
    <div style={{ position: "absolute", left: x, top: y, width: w, transform: `scale(${p})`, background: "#fff", border: `5px solid ${INK}`, borderRadius: 18, boxShadow: `7px 7px 0 ${c}`, padding: "20px 24px" }}>
      <div style={{ font: `800 34px/1.1 ${FONT}`, color: INK }}>{title}</div>
      <div style={{ font: `500 25px/1.3 ${FONT}`, color: MUTED, marginTop: 8, textWrap: "balance" } as React.CSSProperties}>{sub}</div>
    </div>
  );
};
const Arrow: React.FC<{ d: string; at: number }> = ({ d, at }) => {
  const f = useCurrentFrame();
  const k = interpolate(f, [at, at + 14], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
  return <path d={d} fill="none" stroke={INK} strokeWidth={6} strokeLinecap="round" strokeDasharray={900} strokeDashoffset={900 * (1 - k)} markerEnd={k > 0.95 ? "url(#hd)" : undefined} />;
};
const HowItWorks: React.FC = () => {
  const f = useCurrentFrame();
  const spin = interpolate(f, [S(8), S(14)], [0, 720], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
  return (
    <Scene>
      <div style={{ position: "absolute", left: 120, top: 60, font: `800 68px ${DISP}`, color: INK }}>How the war room works</div>
      <svg style={{ position: "absolute", inset: 0 }} width={1920} height={1080}>
        <defs><marker id="hd" markerWidth="10" markerHeight="10" refX="6" refY="5" orient="auto"><path d="M0,0 L10,5 L0,10Z" fill={INK} /></marker></defs>
        <Arrow d="M470 330 L600 330" at={S(1.5)} />
        <Arrow d="M1010 330 L1140 330" at={S(3.5)} />
        <Arrow d="M1340 450 L1340 560" at={S(5.5)} />
        <Arrow d="M1140 680 L1010 680" at={S(7)} />
        <Arrow d="M600 680 Q300 680 300 460" at={S(8.5)} />
      </svg>
      <Box x={120} y={230} w={350} title="Vireon's move" sub="price, budget, what leadership picks" delay={S(0.5)} c={YEL} />
      <Box x={600} y={230} w={410} title="8 AI actors answer" sub="distributor, customers, rivals, regulators, Brno plant, sales force" delay={S(2)} c={OUT} />
      <Box x={1140} y={230} w={400} title="Code world model" sub="computes every euro, so no actor can invent a number" delay={S(4)} c={GREEN} />
      <Box x={1140} y={580} w={400} title="Referee + tripwires" sub="blocks what the data forbids, flags the first signal" delay={S(6)} c={RED} />
      <Box x={600} y={580} w={410} title="World update, surprise" sub="then Vireon responds" delay={S(7.5)} c={INS} />
      <div style={{ position: "absolute", left: 735, top: 430, width: 140, height: 140, display: "flex", alignItems: "center", justifyContent: "center", opacity: fadeIn(f, S(8.5), S(9.5)) }}>
        <svg width={140} height={140} viewBox="-120 -120 240 240" style={{ position: "absolute", transform: `rotate(${spin}deg)` }}>
          <circle r={95} fill={YEL} stroke={INK} strokeWidth={10} strokeDasharray="60 22" />
        </svg>
        <div style={{ font: `800 40px/1 ${FONT}`, color: INK, textAlign: "center", position: "relative" }}>3<br /><span style={{ font: `700 22px ${FONT}` }}>rounds</span></div>
      </div>
      <Caption text="AI models play the actors over three rounds; plain code computes every euro." />
    </Scene>
  );
};


// ---------- 3b. the response chart (the site's signature: a graphic timetable of the answers) ----------
const ROUNDS = ["Round 1 · Dec 2026", "Round 2 · Jan-Feb 2027", "Round 3 · Mar-Apr 2027"];
const ACTORS: { n: string; out: boolean }[] = [
  { n: "Harbor Ridge", out: true }, { n: "The 4 customers", out: true }, { n: "The other 7 customers", out: true },
  { n: "US local rivals", out: true }, { n: "US regulators", out: true }, { n: "Southeast Asia", out: true },
  { n: "Brno plant", out: false }, { n: "Vireon sales organisation", out: false },
];
const VY = 560; // Vireon's line
const rowY = (i: number) => (i < 6 ? 150 + i * 62 : 680 + (i - 6) * 62);
const RX = (r: number) => 470 + r * 460;
const ResponseChart: React.FC = () => {
  const f = useCurrentFrame();
  const { fps } = useVideoConfig();
  const vline = interpolate(f, [0, 20], [0, 1], { extrapolateRight: "clamp" });
  return (
    <Scene>
      <div style={{ position: "absolute", left: 120, top: 40, font: `800 66px ${DISP}`, color: INK }}>Every answer inks its line</div>
      {ROUNDS.map((r, i) => <div key={r} style={{ position: "absolute", left: RX(i), top: 112, font: `800 30px ${DISP}`, color: MUTED, opacity: fadeIn(f, 10 + i * 6, 20 + i * 6) }}>{r}</div>)}
      {ACTORS.map((a, i) => <div key={a.n} style={{ position: "absolute", left: 120, top: rowY(i) - 18, width: 340, font: `700 26px ${FONT}`, color: a.out ? OUT : INS, opacity: fadeIn(f, 6 + i * 2, 16 + i * 2) }}>{a.n}</div>)}
      <div style={{ position: "absolute", left: 120, top: VY - 26, font: `800 40px ${DISP}`, color: INK }}>Vireon</div>
      <svg style={{ position: "absolute", inset: 0 }} width={1920} height={1080}>
        {ACTORS.map((a, i) => <line key={a.n} x1={450} x2={1840} y1={rowY(i)} y2={rowY(i)} stroke="#D3D8D2" strokeWidth={2} />)}
        {ROUNDS.map((r, k) => ACTORS.map((a, i) => {
          const at = S(1.2 + k * 2.4) + i * 4;
          const ink = interpolate(f, [at, at + 10], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
          const x0 = RX(k) + 20, x1 = RX(k) + 230, x2 = RX(k) + 440, y = rowY(i);
          const d = `M${x0} ${VY} L${x1} ${y} L${x2} ${VY}`;
          return (
            <g key={`${k}-${i}`}>
              <path d={d} fill="none" stroke={MUTED} strokeWidth={2} strokeDasharray="6 8" opacity={0.45} />
              <path d={d} fill="none" stroke={a.out ? OUT : INS} strokeWidth={4} strokeDasharray={1200} strokeDashoffset={1200 * (1 - ink)} strokeLinejoin="round" />
              <circle cx={x1} cy={y} r={8 * ink} fill={a.out ? OUT : INS} />
            </g>
          );
        }))}
        <line x1={450} x2={450 + 1390 * vline} y1={VY} y2={VY} stroke={INK} strokeWidth={12} strokeLinecap="round" />
        {(() => { const p = pop(f, fps, S(4.6)); const x = RX(1) + 230; return <rect x={x - 22} y={VY - 22} width={44} height={44} transform={`rotate(45 ${x} ${VY}) scale(1)`} fill={YEL} stroke={INK} strokeWidth={4} opacity={p} />; })()}
      </svg>
      <div style={{ position: "absolute", left: RX(1) + 260, top: VY - 64, font: `800 28px ${FONT}`, color: INK, background: YEL, padding: "2px 10px", opacity: fadeIn(f, S(4.8), S(5.2)) }}>surprise event</div>
      <Caption text="Three rounds, December to April. Each actor picks from a fixed action menu and must cite data; seeded surprises hit along the way." />
    </Scene>
  );
};

// ---------- 4. kinetic numbers ----------
const Count: React.FC<{ to: number; at: number; dur?: number }> = ({ to, at, dur = 20 }) => {
  const f = useCurrentFrame();
  return <>{Math.round(interpolate(f, [at, at + dur], [0, to], { extrapolateLeft: "clamp", extrapolateRight: "clamp" }))}</>;
};
const Stat: React.FC<{ at: number; big: React.ReactNode; label: string; c?: string }> = ({ at, big, label, c = INK }) => {
  const f = useCurrentFrame();
  const { fps } = useVideoConfig();
  const p = pop(f, fps, at);
  return (
    <div style={{ opacity: p, transform: `translateY(${(1 - p) * 40}px)`, flex: 1 }}>
      <div style={{ font: `800 130px/1 ${DISP}`, color: c, letterSpacing: "-0.03em", fontVariantNumeric: "tabular-nums" }}>{big}</div>
      <div style={{ font: `500 32px/1.3 ${FONT}`, color: INK, marginTop: 16, maxWidth: 480 }}>{label}</div>
    </div>
  );
};
const Numbers: React.FC = () => {
  const f = useCurrentFrame();
  const strike = interpolate(f, [S(6), S(6.6)], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
  return (
    <Scene>
      <div style={{ position: "absolute", left: 140, top: 90, font: `800 68px ${DISP}`, color: INK }}>Not one lucky run: 20 seeds, three AI model families</div>
      <div style={{ position: "absolute", left: 140, right: 140, top: 300, display: "flex", gap: 70 }}>
        <Stat at={S(1)} c={RED} big={<>EUR <Count to={679} at={S(1)} />k</>} label="worst regret of the plain surcharge: the largest of the three price moves" />
        <Stat at={S(4)} big={<span style={{ position: "relative" }}><Count to={52} at={S(4)} /> of 60<span style={{ position: "absolute", left: 0, top: "50%", height: 10, width: `${strike * 100}%`, background: RED }} /></span>} label={f < S(6.6) ? "runs where the sales force discounts to book US volume" : "after a December rewrite of the incentive plan: in none"} />
        <Stat at={S(8)} c={ACC} big={<><Count to={4} at={S(8)} dur={10} /> of 11</>} label="customers who really asked for protection; every model family expected 7-11" />
      </div>
      <Sequence from={0} durationInFrames={S(8)} layout="none"><Caption text="Drop the plain surcharge. Fix the incentive plan: that is the hidden flaw." /></Sequence>
      <Sequence from={S(8)} layout="none"><Caption text="And it checks itself: rewound to Vireon's real past moves, simulated pushback is likely overstated." /></Sequence>
    </Scene>
  );
};

// ---------- 5. walkthrough placeholder (replace with the recording after adesign-ready-all-site.md) ----------
// walkthrough of adesign's ready page: polish/demo-raw.mp4 (captured by polish/capture.mjs, shot times in shots.json). Captions: DEMO.md / HUB.md wording.
const WALK: { name: string; out: number; cap: string; origin: string; z?: number }[] = [
  { name: "hero", out: 3, cap: "The War Room: see the response before you move.", origin: "30% 40%" },
  { name: "predict", out: 4.5, cap: "Predict first. One call before we press Play: Harbor Ridge, our US distributor.", origin: "50% 55%" },
  { name: "replay", out: 10, cap: "Replay a saved run: each answer inks its line. Outside the company in blue, inside in orange.", origin: "50% 35%" },
  { name: "rounds", out: 5, cap: "Eight actors, each citing data and the first signal we would see.", origin: "50% 50%" },
  { name: "blind", out: 5.5, cap: "Nobody in the room expected what every AI model family shows.", origin: "40% 30%" },
  { name: "brief", out: 4.5, cap: "The AI brief names what this room missed.", origin: "40% 40%" },
  { name: "race", out: 5.5, cap: "Drop the plain surcharge: the largest worst regret of the three price moves (EUR 679k).", origin: "0% 30%", z: 1.3 },
  { name: "walkout", out: 6.5, cap: "This is the page you take into the December review.", origin: "50% 30%" },
  { name: "trust", out: 6, cap: "When we rewound to October 2026, every model expected 7 or more of the 11 customers to demand protection. Four did. So it is a belief to test, not a fact.", origin: "0% 70%" },
];
const RAW = Object.fromEntries((shots.shots as { name: string; at: number; end: number }[]).map((x) => [x.name, x]));
const WALK_SEC = WALK.reduce((a, w) => a + w.out, 0);
const WalkClip: React.FC<{ w: (typeof WALK)[number] }> = ({ w }) => {
  const f = useCurrentFrame();
  const { fps } = useVideoConfig();
  const r = RAW[w.name];
  const z = w.z ? interpolate(f, [0, 1.2 * fps, w.out * fps], [1, w.z, w.z + 0.02], { extrapolateRight: "clamp", easing: Easing.inOut(Easing.cubic) }) : interpolate(f, [0, w.out * fps], [1, 1.06], { extrapolateRight: "clamp" });
  return (
    <AbsoluteFill style={{ backgroundColor: PAPER, opacity: fadeIn(f, 0, 6) }}>
      <AbsoluteFill style={{ transform: `scale(${z})`, transformOrigin: w.origin }}>
        <OffthreadVideo src={staticFile("demo-raw.mp4")} trimBefore={Math.round(r.at * fps)} playbackRate={Math.max(0.25, (r.end - r.at) / w.out)} muted />
      </AbsoluteFill>
      <Caption text={w.cap} />
    </AbsoluteFill>
  );
};
const Walkthrough: React.FC = () => {
  let from = 0;
  return (
    <AbsoluteFill>
      {WALK.map((w) => { const d = S(w.out); const el = <Sequence key={w.name} name={w.name} from={from} durationInFrames={d} premountFor={30}><WalkClip w={w} /></Sequence>; from += d; return el; })}
    </AbsoluteFill>
  );
};

// ---------- 6. cartoon close: why this beats the usual ways ----------
const OTHERS = [
  { t: "A strategy slide", s: "shows the plan, not who answers it" },
  { t: "One chatbot what-if", s: "one voice, and it can make up the numbers" },
  { t: "A workshop", s: "the room guesses; nobody checks the guess" },
];
const WINS = ["The team predicts first", "Plain code computes every euro", "Actors checked against Vireon's real past moves", "Three model families must agree"];
const CloseCartoon: React.FC = () => {
  const f = useCurrentFrame();
  const { fps } = useVideoConfig();
  const phase2 = f >= S(9);
  return (
    <Scene>
      <div style={{ position: "absolute", left: 140, top: 70, font: `800 68px ${DISP}`, color: INK }}>{phase2 ? "What the war room does instead" : "The usual ways to test a move"}</div>
      {!phase2 ? (
        <div style={{ position: "absolute", left: 140, right: 140, top: 230, display: "flex", gap: 50 }}>
          {OTHERS.map((o, i) => {
            const p = pop(f, fps, S(0.5 + i * 1.8));
            const x = pop(f, fps, S(1.4 + i * 1.8));
            return (
              <div key={o.t} style={{ flex: 1, transform: `scale(${p})`, background: "#fff", border: `5px solid ${INK}`, borderRadius: 20, padding: 34, position: "relative", height: 330 }}>
                <div style={{ font: `800 42px/1.1 ${FONT}`, color: INK }}>{o.t}</div>
                <div style={{ font: `500 32px/1.3 ${FONT}`, color: MUTED, marginTop: 18 }}>{o.s}</div>
                <div style={{ position: "absolute", right: 24, bottom: 10, font: `800 150px/1 ${DISP}`, color: RED, transform: `scale(${x})` }}>×</div>
              </div>
            );
          })}
        </div>
      ) : (
        <div style={{ position: "absolute", left: 140, top: 220, width: 900 }}>
          {WINS.map((w, i) => {
            const p = pop(f, fps, S(9.6 + i * 1.3));
            return (
              <div key={w} style={{ display: "flex", alignItems: "center", gap: 26, margin: "0 0 34px", opacity: p, transform: `translateX(${(1 - p) * -60}px)` }}>
                <div style={{ width: 66, height: 66, flexShrink: 0, borderRadius: 33, background: GREEN, border: `5px solid ${INK}`, color: "#fff", font: `800 40px/56px ${FONT}`, textAlign: "center" }}>✓</div>
                <div style={{ font: `700 44px/1.15 ${FONT}`, color: INK, whiteSpace: "nowrap" }}>{w}</div>
              </div>
            );
          })}
        </div>
      )}
      {/* the same board, now ahead of the answers */}
      {phase2 ? (
        <>
          {BOARD.map((b, i) => <Person key={i} x={1180 + i * 200} y={700} c={b.c} hair={b.hair} mood={f > S(13) ? "happy" : "ok"} s={0.9} delay={S(9) + i * 4} />)}
          <div style={{ position: "absolute", left: 1230, top: 290, width: 500, transform: `rotate(-4deg) scale(${pop(f, fps, S(14))})`, background: "#fff", border: `5px solid ${INK}`, boxShadow: `8px 8px 0 ${YEL}`, borderRadius: 12, padding: "22px 26px" }}>
            <div style={{ font: `800 38px ${DISP}`, color: INK }}>Walk out with one page</div>
            <div style={{ font: `500 24px/1.4 ${FONT}`, color: INK, marginTop: 8 }}>Decide · Fix · Test · Budget<br />+ the limits of the evidence</div>
          </div>
        </>
      ) : null}
      <Sequence from={0} durationInFrames={S(9)} layout="none"><Caption text="A slide, a chatbot or a workshop: nobody plays the move against the people who answer it." /></Sequence>
      <Sequence from={S(9)} layout="none"><Caption text="What is different from a role-play: predict first, check the actors against real history, three model families must agree." /></Sequence>
    </Scene>
  );
};

// ---------- 7. end card ----------
const EndCard: React.FC = () => {
  const f = useCurrentFrame();
  return (
    <Scene bg={YEL}>
      <AbsoluteFill style={{ justifyContent: "center", padding: "0 180px" }}>
        <div style={{ font: `800 34px ${FONT}`, color: INK, opacity: fadeIn(f, 0, 10) }}>Vireon War Room</div>
        <div style={{ font: `800 105px/1.06 ${DISP}`, color: INK, letterSpacing: "-0.025em", margin: "22px 0 26px", maxWidth: 1400, textWrap: "balance", opacity: fadeIn(f, 6, 18) } as React.CSSProperties}>Rewrite the incentives in December, with either price move,</div>
        <div style={{ font: `500 40px/1.35 ${FONT}`, color: INK, maxWidth: 1400, opacity: fadeIn(f, 20, 32) }}>unless a round of discounting turns out to cost next to nothing. Then call the seven customers before picking the price.</div>
        <div style={{ font: `500 30px ${FONT}`, color: INK, marginTop: 34, opacity: fadeIn(f, 34, 46) }}>Live demo: python atenos-strategy/warroom/server.py · saved runs replay with no AI calls · Team milk</div>
      </AbsoluteFill>
    </Scene>
  );
};

const PARTS: [React.FC, number][] = [[Title, 4], [OpenCartoon, 21], [HowItWorks, 15], [ResponseChart, 10], [Numbers, 14], [Walkthrough, WALK_SEC], [CloseCartoon, 19], [EndCard, 6]];
const TOTAL = PARTS.reduce((a, [, d]) => a + S(d), 0);

export const Story: React.FC = () => {
  let from = 0;
  return (
    <AbsoluteFill style={{ backgroundColor: PAPER }}>
      {PARTS.map(([C, d], i) => {
        const el = <Sequence key={i} from={from} durationInFrames={S(d)} premountFor={30}><C /></Sequence>;
        from += S(d);
        return el;
      })}
    </AbsoluteFill>
  );
};

export const StoryComposition = () => <Composition id="Story" component={Story} durationInFrames={TOTAL} fps={30} width={1920} height={1080} />;
