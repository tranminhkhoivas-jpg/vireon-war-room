// Backup demo recording for judges (no AI calls): needs server.py on :8765, Chrome and ffmpeg.
// Drives the War Room like the 3-minute demo (predict, replay surcharge-sea-s7, blind spots, brief, rewind, flips),
// grabs viewport frames at 5 fps over CDP and encodes them with ffmpeg.
// Run: node atenos-strategy/warroom/record.mjs atenos-strategy/screenshots/demo.mp4
import { spawn, spawnSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
const OUT = process.argv[2];
const FR = path.join(process.env.TEMP, "warroom-frames");
fs.rmSync(FR, { recursive: true, force: true }); fs.mkdirSync(FR, { recursive: true });
const chrome = spawn("C:/Program Files/Google/Chrome/Application/chrome.exe",
  ["--headless=new", "--remote-debugging-port=9334", `--user-data-dir=${process.env.TEMP}/recprof`, "--window-size=1440,900", "--hide-scrollbars", "about:blank"], { stdio: "ignore" });
const sleep = ms => new Promise(r => setTimeout(r, ms));
let list; for (let i = 0; i < 40; i++) { try { list = await (await fetch("http://127.0.0.1:9334/json")).json(); if (list.find(t => t.type === "page")) break; } catch {} await sleep(300); }
const ws = new WebSocket(list.find(t => t.type === "page").webSocketDebuggerUrl);
await new Promise(r => ws.onopen = r);
let id = 0; const pend = {};
ws.onmessage = m => { const d = JSON.parse(m.data); if (d.id && pend[d.id]) { pend[d.id](d); delete pend[d.id]; } };
const send = (method, params = {}) => new Promise(r => { const i = ++id; pend[i] = r; ws.send(JSON.stringify({ id: i, method, params })); });
const ev = async expr => (await send("Runtime.evaluate", { expression: expr, awaitPromise: true, returnByValue: true })).result?.result?.value;
await send("Emulation.setDeviceMetricsOverride", { width: 1440, height: 900, deviceScaleFactor: 1, mobile: false });
await send("Page.navigate", { url: "http://localhost:8765/" }); await sleep(4000);
// caption bar, so the video explains itself without sound
await ev(`(()=>{const c=document.createElement('div');c.id='cap';c.style.cssText='position:fixed;left:0;right:0;bottom:0;z-index:9999;padding:14px 28px;background:rgba(0,0,0,.85);color:#fff;font:600 22px system-ui;border-top:2px solid #a78bfa';document.body.appendChild(c);return 1})()`);
const cap = t => ev(`document.getElementById('cap').textContent=${JSON.stringify(t)}`);
let n = 0, rec = true;
const grab = (async () => { while (rec) { const t0 = Date.now(); const r = await send("Page.captureScreenshot", { format: "jpeg", quality: 80 });
  fs.writeFileSync(path.join(FR, `f${String(n++).padStart(5, "0")}.jpg`), Buffer.from(r.result.data, "base64")); await sleep(Math.max(0, 200 - (Date.now() - t0))); } })();
const to = sel => ev(`(()=>{const e=[...document.querySelectorAll('main > h2')].find(h=>h.textContent.startsWith(${JSON.stringify(sel)}))||document.querySelector(${JSON.stringify(sel)});if(!e)return 0;window.scrollTo({top:e.getBoundingClientRect().top+scrollY-70,behavior:'smooth'});return 1})()`);
const glide = async (px, ms) => { const steps = Math.round(ms / 100); for (let i = 0; i < steps; i++) { await ev(`window.scrollBy(0,${px / steps})`); await sleep(100); } };

await cap("1 · Before any AI runs, code reads Vireon's 31 case files: six findings, each with its sources."); await sleep(6000);
await to("2b"); await sleep(800);
await cap("2b · Predict first: each person in the room picks what five actors will do (test team: Ana, Ben).");
await ev(`(async()=>{const s=document.getElementById('saved');const o=[...s.options].find(o=>o.value.includes('surcharge-sea-s7'));s.value=o.value;s.dispatchEvent(new Event('change'));await new Promise(r=>setTimeout(r,800));const w=document.getElementById('who');w.value='Ana, Ben';w.dispatchEvent(new Event('input'));w.dispatchEvent(new Event('change'));await new Promise(r=>setTimeout(r,800));const sels=[...document.querySelectorAll('#predq select')];for(const [i,x] of sels.entries()){x.selectedIndex=1+((i+(i%2?1:0))%(x.options.length-1));x.dispatchEvent(new Event('change'));await new Promise(r=>setTimeout(r,250))}return 1})()`);
await sleep(1500);
await to("3"); await sleep(800);
await cap("3 · Replay the move: 10% surcharge, EUR 6M to Southeast Asia. Eight AI actors react; a code world model keeps every number.");
await ev(`document.getElementById('replay').click()`);
for (let i = 0; i < 80; i++) { await sleep(500); await ev(`(()=>{const r=document.getElementById('rounds');const b=r.getBoundingClientRect();if(b.bottom>innerHeight-80)window.scrollBy(0,Math.min(60,b.bottom-innerHeight+80));return 1})()`);
  if (await ev(`/Replay complete|Run complete/i.test(document.getElementById('rounds').innerText)`)) break; }
await sleep(1500);
await to("#blind"); await sleep(800);
await cap("Blind spots: what nobody in the room expected, but every AI model family shows.");
await sleep(3000); await glide(350, 3000); await sleep(1500);
await ev(`(async()=>{const s=document.getElementById('briefs');const o=[...s.options].find(o=>o.value.includes('synthesis-170122'));s.value=o.value;document.getElementById('openbrief').click();await new Promise(r=>setTimeout(r,2000));return 1})()`);
await to("#brief"); await sleep(800);
await cap("4 · The leadership brief: written by AI from the runs; code drops any 'highest' or 'best' the runs do not support.");
await sleep(2500); await glide(1400, 7000); await sleep(1000);
await to("#xmodel"); await sleep(800);
await cap("5 · Robust or one-off? Up to 20 seeds per move, 3 AI model families, and a rewind test against Vireon's own history.");
await sleep(2500); await glide(1600, 6000);
await ev(`(()=>{const h=[...document.querySelectorAll('h3')].find(h=>/rewind test/.test(h.textContent));if(h)window.scrollTo({top:h.getBoundingClientRect().top+scrollY-70});return 1})()`);
await cap("Rewind: every model expected 7-11 of 11 customers to demand protection in Oct 2026. Four did.");
await sleep(5000);
await ev(`(()=>{const h=[...document.querySelectorAll('h3')].find(h=>/^Calibrated/.test(h.textContent));if(h)window.scrollTo({top:h.getBoundingClientRect().top+scrollY-70});return 1})()`);
await cap("Shown Vireon's real history, two of three model families stop overreacting in the rewind. In the full game the plain surcharge is still the worst price move.");
await sleep(5000);
await ev(`(()=>{const h=[...document.querySelectorAll('h3')].find(h=>/Settling the price tie/.test(h.textContent));if(h)window.scrollTo({top:h.getBoundingClientRect().top+scrollY-70});return 1})()`);
await cap("The move we walk out with: rewrite the incentive plan in December. It stops the sales force discounting for US volume in every run; at our assumed EUR 150k per round of discounting it helps in 49 of 60 paired runs with the surcharge, 45 of 60 with prices held.");
await sleep(5000);
await to("#budget"); await sleep(800);
await cap("And the EUR 6M? Where it goes barely changes what the actors do. Our leadership moves it mid-year unless shown what moving costs (7 of 20 runs instead of 17 of 20). No return on the money is modelled.");
await sleep(5000);
await to("#custtest"); await sleep(800);
await ev(`(()=>{const s=document.getElementById('ctk');s.value='0';s.onchange()})()`);
await cap("The cheapest test: call the seven customers who did not ask for protection. If all seven push back, hold prices plus the rewrite...");
await sleep(3500);
await ev(`(()=>{const s=document.getElementById('ctk');s.value='1';s.onchange()})()`);
await cap("...if even one would accept a 10% surcharge as it stands, surcharge with protection plus the rewrite.");
await sleep(3500);
await to("6"); await sleep(800);
await cap("6 · What would have to be true? Where the ranking of moves flips if one assumption is wrong.");
await sleep(5000);
await ev(`document.body.style.paddingBottom="420px"`); // room under the card so it can scroll clear of the caption bar
await to("#walkh"); await sleep(800);
await cap("7 · Walk out with: the one page for the December review. The decision, three numbers to fetch and who has each, and how far to trust it.");
await sleep(8000);
await cap("See the response before you move.  ·  Vireon War Room, team milk");
await sleep(2500);
rec = false; await grab; ws.close(); chrome.kill();
const r = spawnSync("ffmpeg", ["-y", "-loglevel", "error", "-framerate", "5", "-i", path.join(FR, "f%05d.jpg"), "-c:v", "libx264", "-pix_fmt", "yuv420p", "-r", "25", "-crf", "26", OUT], { stdio: "inherit" });
console.log("frames", n, "seconds", (n / 5).toFixed(1), "ffmpeg", r.status, OUT);
