// Raw demo capture for the Remotion edit (no AI calls; replaces the screen recorder, which is down).
// Adapted from warroom/record.mjs: drives the War Room along DEMO.md's 90-second path (1440x810 CSS px at 4/3 = 1920x1080 frames, bigger text),
// grabs frames at 10 fps over CDP, encodes demo-raw.mp4 and writes shots.json (start second of each shot).
// Needs server.py on :8765, Chrome, ffmpeg. Run: node atenos-strategy/polish/capture.mjs
import { spawn, spawnSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
const DIR = import.meta.dirname;
const FR = path.join(process.env.TEMP, "apolish-frames");
fs.rmSync(FR, { recursive: true, force: true }); fs.mkdirSync(FR, { recursive: true });
const chrome = spawn("C:/Program Files/Google/Chrome/Application/chrome.exe",
  ["--headless=new", "--remote-debugging-port=9336", `--user-data-dir=${process.env.TEMP}/apolishrec`, "--hide-scrollbars", "about:blank"], { stdio: "ignore" });
const sleep = ms => new Promise(r => setTimeout(r, ms));
let list; for (let i = 0; i < 40; i++) { try { list = await (await fetch("http://127.0.0.1:9336/json")).json(); if (list.find(t => t.type === "page")) break; } catch {} await sleep(300); }
const ws = new WebSocket(list.find(t => t.type === "page").webSocketDebuggerUrl);
await new Promise(r => ws.onopen = r);
let id = 0; const pend = {};
ws.onmessage = m => { const d = JSON.parse(m.data); if (d.id && pend[d.id]) { pend[d.id](d); delete pend[d.id]; } };
const send = (method, params = {}) => new Promise(r => { const i = ++id; pend[i] = r; ws.send(JSON.stringify({ id: i, method, params })); });
const ev = async expr => (await send("Runtime.evaluate", { expression: expr, awaitPromise: true, returnByValue: true })).result?.result?.value;
await send("Emulation.setDeviceMetricsOverride", { width: 1440, height: 810, deviceScaleFactor: 4 / 3, mobile: false });
await send("Page.navigate", { url: "http://localhost:8765/" }); await sleep(4000);
await ev(`document.documentElement.style.scrollBehavior='auto'`);
const FPS = 10; let n = 0, rec = true; const shots = [];
const mark = name => shots.push({ name, at: +(n / FPS).toFixed(1) });
const cut = () => { shots[shots.length - 1].end = +(n / FPS).toFixed(1); }; // end of the usable part of the shot (before the scroll to the next one)
const grab = (async () => { while (rec) { const t0 = Date.now(); const r = await send("Page.captureScreenshot", { format: "jpeg", quality: 85 });
  fs.writeFileSync(path.join(FR, `f${String(n++).padStart(5, "0")}.jpg`), Buffer.from(r.result.data, "base64")); await sleep(Math.max(0, 1000 / FPS - (Date.now() - t0))); } })();
// smooth scroll to an element (eased, ~ms long), so the raw footage already moves like a camera
const to = async (sel, ms = 1200, off = 70) => { const y = await ev(`(()=>{const e=document.querySelector(${JSON.stringify(sel)});return e?e.getBoundingClientRect().top+scrollY-${off}:null})()`);
  if (y === null) return; const y0 = await ev(`scrollY`); const steps = Math.round(ms / 50);
  for (let i = 1; i <= steps; i++) { const t = i / steps, e = 1 - Math.pow(1 - t, 3); await ev(`window.scrollTo(0,${y0 + (y - y0) * e})`); await sleep(50); } };
const glide = async (px, ms) => { const steps = Math.round(ms / 50); for (let i = 0; i < steps; i++) { await ev(`window.scrollBy(0,${px / steps})`); await sleep(50); } };

mark("hero"); await sleep(4000); cut();
await to("#s1"); mark("data"); await sleep(3500); cut();
// predict first: the judges make one call, Harbor Ridge (DEMO.md)
await ev(`(async()=>{const s=document.getElementById('saved');const o=[...s.options].find(o=>o.value==='surcharge-sea-s7.json');s.value=o.value;s.dispatchEvent(new Event('change'));await new Promise(r=>setTimeout(r,900));const w=document.getElementById('who');w.value='Judges';w.dispatchEvent(new Event('input'));return 1})()`);
await to("#s2b"); mark("predict"); await sleep(1500);
await ev(`(()=>{const s=document.querySelectorAll('#predq select')[1];const o=[...s.options].find(o=>/effort/i.test(o.text))||s.options[1];s.value=o.value;s.dispatchEvent(new Event('change'));s.style.outline='4px solid #FFD21F';return o.text})()`);
await sleep(2500); cut();
// adesign's response chart (#chart1) inks one line per answer during Replay: hold on it until the run completes, then glide through the round cards
await to("#s3", 1000); mark("replay");
await ev(`document.getElementById('replay').click()`); await sleep(400);
await to("#chart1", 800, 120);
for (let i = 0; i < 240; i++) { await sleep(250); if (await ev(`/Run complete/i.test(document.getElementById('rounds').innerText)`)) break; }
await sleep(1500); cut();
mark("rounds"); await glide(1600, 5000); await sleep(600); cut();
await to("#blind", 1200); mark("blind"); await sleep(6000); cut();
await ev(`(async()=>{const s=document.getElementById('briefs');s.value='synthesis-170122.json';document.getElementById('openbrief').click();await new Promise(r=>setTimeout(r,1500));return 1})()`);
await to("#brief", 1400); mark("brief"); await sleep(3000); await glide(500, 2500); await sleep(800); cut();
await to("#tie", 1400); mark("race"); await sleep(5000); cut();
await to("#custtest", 1200); mark("custtest");
await ev(`(()=>{const s=document.getElementById('ctk');s.value='0';s.onchange()})()`); await sleep(2200);
await ev(`(()=>{const s=document.getElementById('ctk');s.value='1';s.onchange()})()`); await sleep(2500); cut();
await ev(`document.body.style.paddingBottom="300px"`);
await to("#walkh", 1600, 40); mark("walkout"); await sleep(7000); cut();
// the tool doubting itself: walk-out card "How far to trust this" (rewind: models expected 7-11 of 11, four did)
await to("#walk > h3:last-of-type", 1400, 330); mark("trust"); await sleep(6000); cut();
rec = false; await grab; ws.close(); chrome.kill();
const OUT = path.join(DIR, "demo-raw.mp4");
const r = spawnSync("ffmpeg", ["-y", "-loglevel", "error", "-framerate", String(FPS), "-i", path.join(FR, "f%05d.jpg"), "-c:v", "libx264", "-pix_fmt", "yuv420p", "-r", "30", "-crf", "20", OUT], { stdio: "inherit" });
fs.writeFileSync(path.join(DIR, "shots.json"), JSON.stringify({ fps: FPS, seconds: +(n / FPS).toFixed(1), shots }, null, 1));
console.log("frames", n, "seconds", (n / FPS).toFixed(1), "ffmpeg", r.status, OUT, JSON.stringify(shots));
