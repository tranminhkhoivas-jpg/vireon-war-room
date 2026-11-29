// Designer's visual loop (no AI calls): needs server.py on :8765 and Chrome. Adapted from warroom/shots.mjs.
// Replays surcharge-sea-s7 with test predictions, opens the newest saved brief, then saves per width:
//   design/site-<w>.png (first screen), and view slices design/view/<w>-<n>.png (whole page, half scale).
// Also prints console errors and every element wider than the viewport.
// Run: node atenos-strategy/design/shoot.mjs [widths, default 1440,1280,375] [--idle]   (--idle: no replay, the page as it loads)
import { spawn } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
const DIR = import.meta.dirname, VIEW = path.join(DIR, "view");
fs.mkdirSync(VIEW, { recursive: true });
const widths = (process.argv[2] && !process.argv[2].startsWith("--") ? process.argv[2] : "1440,1280,375").split(",").map(Number);
const idle = process.argv.includes("--idle");
const chrome = spawn("C:/Program Files/Google/Chrome/Application/chrome.exe",
  ["--headless=new", "--remote-debugging-port=9341", `--user-data-dir=${process.env.TEMP}/adesignshot`, "--hide-scrollbars", "about:blank"], { stdio: "ignore" });
const sleep = ms => new Promise(r => setTimeout(r, ms));
let list; for (let i = 0; i < 40; i++) { try { list = await (await fetch("http://127.0.0.1:9341/json")).json(); if (list.find(t => t.type === "page")) break; } catch {} await sleep(300); }
const ws = new WebSocket(list.find(t => t.type === "page").webSocketDebuggerUrl);
await new Promise(r => ws.onopen = r);
let id = 0; const pend = {}; const errs = [];
ws.onmessage = m => { const d = JSON.parse(m.data); if (d.id && pend[d.id]) { pend[d.id](d); delete pend[d.id]; }
  if (d.method === "Runtime.exceptionThrown") errs.push(d.params.exceptionDetails.exception?.description || d.params.exceptionDetails.text);
  if (d.method === "Runtime.consoleAPICalled" && d.params.type === "error") errs.push(d.params.args.map(a => a.value ?? a.description).join(" ")); };
const send = (method, params = {}) => new Promise(r => { const i = ++id; pend[i] = r; ws.send(JSON.stringify({ id: i, method, params })); });
const ev = async expr => (await send("Runtime.evaluate", { expression: expr, awaitPromise: true, returnByValue: true })).result?.result?.value;
await send("Runtime.enable");
for (const w of widths) {
  const h = w < 500 ? 812 : 900;
  await send("Emulation.setDeviceMetricsOverride", { width: w, height: h, deviceScaleFactor: 1, mobile: w < 500 });
  await send("Page.navigate", { url: "http://localhost:8765/" }); await sleep(4500);
  if (!idle) {
    await ev(`(async()=>{const s=document.getElementById('saved');const o=[...s.options].find(o=>o.value.includes('surcharge-sea-s7'));s.value=o.value;s.dispatchEvent(new Event('change'));await new Promise(r=>setTimeout(r,800));const w=document.getElementById('who');w.value='Ana, Ben';w.dispatchEvent(new Event('input'));w.dispatchEvent(new Event('change'));await new Promise(r=>setTimeout(r,800));const sels=[...document.querySelectorAll('#predq select')];sels.forEach((x,i)=>{x.selectedIndex=1+((i+(i%2?1:0))%(x.options.length-1));x.dispatchEvent(new Event('change'))});document.getElementById('replay').click()})()`);
    for (let i = 0; i < 90; i++) { await sleep(1000); if (await ev(`/Replay complete|Run complete/i.test(document.getElementById('rounds').innerText)`)) break; }
    await sleep(1200);
    await ev(`(async()=>{const s=document.getElementById('briefs');if(!s.options.length)return;s.selectedIndex=0;document.getElementById('openbrief').click();await new Promise(r=>setTimeout(r,2500))})()`);
  }
  await ev(`window.scrollTo(0,0)`); await sleep(400);
  const fold = await send("Page.captureScreenshot", { format: "png" });
  fs.writeFileSync(path.join(DIR, `site-${w}${idle ? "-idle" : ""}.png`), Buffer.from(fold.result.data, "base64"));
  const H = await ev(`document.documentElement.scrollHeight`);
  const step = w < 500 ? 2400 : 2200, scale = w < 500 ? 1 : 0.5;
  for (const f of fs.readdirSync(VIEW)) if (f.startsWith(`${w}-`)) fs.rmSync(path.join(VIEW, f));
  for (let y = 0, n = 0; y < H; y += step, n++) {
    const r = await send("Page.captureScreenshot", { format: "png", captureBeyondViewport: true, clip: { x: 0, y, width: w, height: Math.min(step, H - y), scale } });
    fs.writeFileSync(path.join(VIEW, `${w}-${String(n).padStart(2, "0")}.png`), Buffer.from(r.result.data, "base64"));
  }
  const over = await ev(`(()=>{const W=document.documentElement.clientWidth;const o=[];document.querySelectorAll('body *').forEach(e=>{const b=e.getBoundingClientRect();if(b.width&&b.right>W+1){let p=e.parentElement,clip=false;while(p&&p!==document.body){const s=getComputedStyle(p);if(/auto|scroll|hidden/.test(s.overflowX)){clip=true;break}p=p.parentElement}if(!clip)o.push(e.tagName+'#'+e.id+'.'+String(e.className).slice(0,30)+' right='+Math.round(b.right))}});return 'docW='+document.documentElement.scrollWidth+' viewW='+W+' over='+o.slice(0,8).join(' | ')})()`);
  console.log(w, "height", H, over);
}
console.log("console errors:", errs.length ? errs : "none");
ws.close(); chrome.kill();
