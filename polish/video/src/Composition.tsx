import React from "react";
import {
  AbsoluteFill,
  Composition,
  continueRender,
  delayRender,
  Easing,
  interpolate,
  OffthreadVideo,
  Sequence,
  staticFile,
  useCurrentFrame,
  useVideoConfig,
} from "remotion";
import shots from "./shots.json";

// Edit of polish/demo-raw.mp4 (captured by polish/capture.mjs). Captions use DEMO.md wording only.
const BG = "#0d1014";
const ACC = "#c9a7ff";
const FONT = "Archivo, system-ui, sans-serif";

const fontHandle = delayRender("font");
new FontFace("Archivo", `url(${staticFile("archivo.woff2")})`, { weight: "400 800" })
  .load()
  .then((f) => { document.fonts.add(f); continueRender(fontHandle); });

// out = seconds this shot lasts in the final video; zoom origin points at the card that matters; z = punch-in for dense tables (default slow 1.07 drift)
const PLAN: Record<string, { out: number; cap: string; origin: string; z?: number }> = {
  hero: { out: 3.5, cap: "Vireon must answer a 15% US tariff and place EUR 6M of growth budget in December.", origin: "30% 40%" },
  data: { out: 3.5, cap: "Code found two things before any AI ran.", origin: "40% 50%" },
  predict: { out: 4.5, cap: "Predict first. One call before we press Play: Harbor Ridge, our US distributor.", origin: "50% 55%" },
  replay: { out: 13, cap: "Eight actors, outside in blue, inside in amber, each citing data and the first signal we would see.", origin: "50% 50%" },
  blind: { out: 6, cap: "Nobody in the room expected what every AI model family shows.", origin: "40% 12%" },
  brief: { out: 5, cap: "The AI brief names what this room missed.", origin: "40% 40%" },
  race: { out: 6, cap: "Drop the plain surcharge: the largest worst regret of the three price moves (EUR 679k).", origin: "0% 30%", z: 1.35 },
  custtest: { out: 5.5, cap: "Call the seven customers who did not ask for protection. One yes: surcharge with protection. Seven noes: hold.", origin: "0% 12%", z: 1.25 },
  walkout: { out: 7, cap: "This is the page you take into the December review.", origin: "50% 30%" },
  trust: { out: 6.5, cap: "When we rewound to October 2026, every model expected 7 or more of the 11 customers to demand protection. Four did. So it is a belief to test, not a fact.", origin: "0% 45%", z: 1.4 },
};
const TITLE = 3.5;
const END = 4.5;

// at/end = usable part of each shot in the raw file (capture.mjs cuts before the scroll to the next shot)
type Shot = { name: string; at: number; end: number };
const segs = (shots.shots as Shot[]).filter((s) => PLAN[s.name]).map((s) => ({ ...s, raw: s.end - s.at, ...PLAN[s.name] }));
const totalSec = TITLE + segs.reduce((a, s) => a + s.out, 0) + END;

const Caption: React.FC<{ text: string }> = ({ text }) => {
  const f = useCurrentFrame();
  const o = interpolate(f, [0, 8], [0, 1], { extrapolateRight: "clamp" });
  return (
    <AbsoluteFill style={{ justifyContent: "flex-end" }}>
      <div style={{ opacity: o, background: "#0d1014f0", borderTop: "1px solid #c9a7ff55", padding: "24px 160px 30px", display: "flex", justifyContent: "center" }}>
        <div style={{ maxWidth: 1500, color: "#e8eaee", font: `600 38px/1.3 ${FONT}`, textAlign: "center", textWrap: "balance" } as React.CSSProperties}>{text}</div>
      </div>
    </AbsoluteFill>
  );
};

const Clip: React.FC<{ s: (typeof segs)[number] }> = ({ s }) => {
  const f = useCurrentFrame();
  const { fps } = useVideoConfig();
  const z = s.z ? interpolate(f, [0, 1.2 * fps, s.out * fps], [1, s.z, s.z + 0.02], { extrapolateRight: "clamp", easing: Easing.inOut(Easing.cubic) }) : interpolate(f, [0, s.out * fps], [1, 1.07], { extrapolateRight: "clamp" });
  const fade = interpolate(f, [0, 6], [0, 1], { extrapolateRight: "clamp" });
  return (
    <AbsoluteFill style={{ backgroundColor: BG, opacity: fade }}>
      <AbsoluteFill style={{ transform: `scale(${z})`, transformOrigin: s.origin }}>
        <OffthreadVideo src={staticFile("demo-raw.mp4")} trimBefore={Math.round(s.at * fps)} playbackRate={Math.max(0.25, s.raw / s.out)} muted />
      </AbsoluteFill>
      <Caption text={s.cap} />
    </AbsoluteFill>
  );
};

const Card: React.FC<{ big: string; small: string; foot?: string }> = ({ big, small, foot }) => {
  const f = useCurrentFrame();
  const o = interpolate(f, [0, 12], [0, 1], { extrapolateRight: "clamp" });
  return (
    <AbsoluteFill style={{ backgroundColor: BG, justifyContent: "center", padding: "0 180px", fontFamily: FONT }}>
      <div style={{ opacity: o, transform: `translateY(${(1 - o) * 16}px)` }}>
        <div style={{ font: `700 34px ${FONT}`, color: "#9ba4b1" }}>Vireon <span style={{ color: ACC }}>War Room</span></div>
        <div style={{ font: `700 96px/1.05 ${FONT}`, color: "#e8eaee", letterSpacing: "-0.025em", margin: "22px 0 26px", maxWidth: 1250, textWrap: "balance" } as React.CSSProperties}>{big}</div>
        <div style={{ font: `400 40px/1.35 ${FONT}`, color: "#e8eaee", maxWidth: 1400 }}>{small}</div>
        {foot ? <div style={{ font: `400 30px ${FONT}`, color: "#9ba4b1", marginTop: 34 }}>{foot}</div> : null}
      </div>
    </AbsoluteFill>
  );
};

export const Demo: React.FC = () => {
  const { fps } = useVideoConfig();
  let from = TITLE * fps;
  return (
    <AbsoluteFill style={{ backgroundColor: BG }}>
      <Sequence durationInFrames={TITLE * fps} premountFor={fps}>
        <Card big="See the response before you move" small="Play the move against the people who will answer it, before you commit." foot="Team milk · Atenos challenge" />
      </Sequence>
      {segs.map((s) => {
        const d = Math.round(s.out * fps);
        const el = (
          <Sequence key={s.name} name={s.name} from={from} durationInFrames={d} premountFor={fps}>
            <Clip s={s} />
          </Sequence>
        );
        from += d;
        return el;
      })}
      <Sequence from={from} durationInFrames={END * fps} premountFor={fps}>
        <Card big="Rewrite the incentives in December, with either price move," small="unless a round of discounting turns out to cost next to nothing. Three numbers to fetch before the review: what discounting costs, what the seven customers say, what moving the budget costs." foot="Live demo: python atenos-strategy/warroom/server.py · saved runs replay with no AI calls" />
      </Sequence>
    </AbsoluteFill>
  );
};

export const MyComposition = () => (
  <Composition id="Demo" component={Demo} durationInFrames={Math.round(totalSec * 30)} fps={30} width={1920} height={1080} />
);
