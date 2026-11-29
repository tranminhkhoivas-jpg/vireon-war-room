// Backup screenshots of the War Room for judges (no AI calls): needs server.py running on :8765 and Chrome.
// Replays surcharge-sea-s7 with test predictions (Ana, Ben), opens synthesis-170122, saves one PNG per section plus key cards.
// Run: node atenos-strategy/warroom/shots.mjs atenos-strategy/screenshots
import { spawn } from "node:child_process";
import fs from "node:fs";
const OUT = process.argv[2];
const chrome = spawn("C:/Program Files/Google/Chrome/Application/chrome.exe",
  ["--headless=new", "--remote-debugging-port=9333", `--user-data-dir=${process.env.TEMP}/shotprof`, "--window-size=1440,900", "about:blank"], { stdio: "ignore" });
const sleep = ms => new Promise(r => setTimeout(r, ms));
let list; for (let i = 0; i < 40; i++) { try { list = await (await fetch("http://127.0.0.1:9333/json")).json(); if (list.find(t => t.type === "page")) break; } catch {} await sleep(300); }
const ws = new WebSocket(list.find(t => t.type === "page").webSocketDebuggerUrl);
await new Promise(r => ws.onopen = r);
let id = 0; const pend = {};
ws.onmessage = m => { const d = JSON.parse(m.data); if (d.id && pend[d.id]) { pend[d.id](d); delete pend[d.id]; } };
const send = (method, params = {}) => new Promise(r => { const i = ++id; pend[i] = r; ws.send(JSON.stringify({ id: i, method, params })); });
const ev = async expr => (await send("Runtime.evaluate", { expression: expr, awaitPromise: true, returnByValue: true })).result?.result?.value;
await send("Emulation.setDeviceMetricsOverride", { width: 1440, height: 900, deviceScaleFactor: 1, mobile: false });
await send("Page.navigate", { url: "http://localhost:8765/" }); await sleep(4000);
// replay the demo run, fast
console.log(await ev(`(async()=>{const s=document.getElementById('saved');const o=[...s.options].find(o=>o.value.includes('surcharge-sea-s7'));s.value=o.value;s.dispatchEvent(new Event('change'));await new Promise(r=>setTimeout(r,800));const w=document.getElementById('who');w.value='Ana, Ben';w.dispatchEvent(new Event('input'));w.dispatchEvent(new Event('change'));await new Promise(r=>setTimeout(r,800));const sels=[...document.querySelectorAll('#predq select')];sels.forEach((x,i)=>{x.selectedIndex=1+((i+(i%2?1:0))%(x.options.length-1));x.dispatchEvent(new Event('change'))});return 'picked '+sels.length})()`));
console.log(await ev(`(()=>{const s=document.getElementById('saved');const o=[...s.options].find(o=>o.value.includes('surcharge-sea-s7'));if(!o)return 'no run';s.value=o.value;s.dispatchEvent(new Event('change'));document.getElementById('replay').click();return 'replay '+o.value})()`));
for (let i = 0; i < 60; i++) { await sleep(1000); if (await ev(`/Replay complete|Run complete/i.test(document.getElementById('rounds').innerText)`)) break; }
await sleep(1500);
console.log(await ev(`(async()=>{const s=document.getElementById('briefs');const o=[...s.options].find(o=>o.value.includes('synthesis-170122'));if(!o)return 'no brief';s.value=o.value;document.getElementById('openbrief').click();await new Promise(r=>setTimeout(r,2500));return 'brief ok'})()`));
await ev(`document.querySelectorAll('details').forEach(d=>d.open=true)`); // detail tables are folded on the page since the polish pass
const shot = async (name, sel) => {
  const r = await ev(`(()=>{const e=document.querySelector(${JSON.stringify(sel)});if(!e)return null;const b=e.getBoundingClientRect();return {x:b.left+scrollX,y:b.top+scrollY,w:b.width,h:b.height}})()`);
  if (!r) { console.log("missing", sel); return; }
  const res = await send("Page.captureScreenshot", { format: "png", captureBeyondViewport: true, clip: { x: r.x, y: r.y, width: r.w, height: Math.min(r.h, 4000), scale: 1 } });
  fs.writeFileSync(`${OUT}/${name}.png`, Buffer.from(res.result.data, "base64")); console.log("saved", name, Math.round(r.h));
};
const R = await ev(`(()=>{const hs=[...document.querySelectorAll('main > h2')];return hs.map((h,i)=>{const y=h.getBoundingClientRect().top+scrollY-28;const end=i+1<hs.length?hs[i+1].getBoundingClientRect().top+scrollY-28:document.querySelector('main').getBoundingClientRect().bottom+scrollY;return {t:h.textContent.slice(0,3).trim(),y,h:end-y}})})()`);
console.log(JSON.stringify(R));
for (const r of R) { const res = await send("Page.captureScreenshot", { format: "png", captureBeyondViewport: true, clip: { x: 0, y: r.y, width: 1440, height: Math.min(r.h, 5000), scale: 1 } });
  const nm = "section-" + r.t.replace(/[^0-9a-z]/gi, ""); fs.writeFileSync(`${OUT}/${nm}.png`, Buffer.from(res.result.data, "base64")); console.log("saved", nm, Math.round(r.h)); }
for (const [nm, sel] of [["blind-spots", "#blind"], ["brief", "#brief"], ["tripwires", "#tw"], ["metrics", "#metrics"]]) {
  const r = await ev(`(()=>{const e=document.querySelector('${sel}');if(!e||!e.innerText.trim())return null;const b=e.getBoundingClientRect();return {x:b.left+scrollX-8,y:b.top+scrollY-8,w:b.width+16,h:b.height+16}})()`);
  if (!r) { console.log("empty", sel); continue; }
  const res = await send("Page.captureScreenshot", { format: "png", captureBeyondViewport: true, clip: { x: r.x, y: r.y, width: r.w, height: Math.min(r.h, 5000), scale: 1 } });
  fs.writeFileSync(`${OUT}/${nm}.png`, Buffer.from(res.result.data, "base64")); console.log("saved", nm, Math.round(r.h)); }
{ // fifth-move card: from its h3 to the last paragraph of the card (section 5 itself is cut at 5000 px)
  const r = await ev(`(()=>{const h=[...document.querySelectorAll('#xmodel h3')].find(x=>x.textContent.startsWith('Seeds 1 to 5: surcharge, protect the four'));if(!h)return null;let e=h,last=h;for(let i=0;i<4&&e.nextElementSibling;i++){e=e.nextElementSibling;last=e}const a=h.getBoundingClientRect(),b=last.getBoundingClientRect();return {x:a.left+scrollX-8,y:a.top+scrollY-8,w:Math.max(a.width,b.width)+16,h:b.bottom-a.top+16}})()`);
  if (r) { const res = await send("Page.captureScreenshot", { format: "png", captureBeyondViewport: true, clip: { x: r.x, y: r.y, width: r.w, height: r.h, scale: 1 } });
    fs.writeFileSync(`${OUT}/fifth-move.png`, Buffer.from(res.result.data, "base64")); console.log("saved fifth-move", Math.round(r.h)); } else console.log("missing fifth-move"); }
{ // calibration card: from its h3 to the element before the next h3
  const r = await ev(`(()=>{const h=[...document.querySelectorAll('#xmodel h3')].find(x=>x.textContent.startsWith('Calibrated'));if(!h)return null;let e=h,last=h;while(e.nextElementSibling&&e.nextElementSibling.tagName!=='H3'){e=e.nextElementSibling;last=e}const a=h.getBoundingClientRect(),b=last.getBoundingClientRect();return {x:a.left+scrollX-8,y:a.top+scrollY-8,w:Math.max(a.width,b.width)+16,h:b.bottom-a.top+16}})()`);
  if (r) { const res = await send("Page.captureScreenshot", { format: "png", captureBeyondViewport: true, clip: { x: r.x, y: r.y, width: r.w, height: r.h, scale: 1 } });
    fs.writeFileSync(`${OUT}/calibration.png`, Buffer.from(res.result.data, "base64")); console.log("saved calibration", Math.round(r.h)); } else console.log("missing calibration"); }
{ // budget card (budget.py): the whole #budget element
  const r = await ev(`(()=>{const e=document.querySelector('#budget .card');if(!e)return null;const a=e.getBoundingClientRect();return {x:a.left+scrollX-8,y:a.top+scrollY-8,w:a.width+16,h:a.height+16}})()`);
  if (r) { const res = await send("Page.captureScreenshot", { format: "png", captureBeyondViewport: true, clip: { x: r.x, y: r.y, width: r.w, height: r.h, scale: 1 } });
    fs.writeFileSync(`${OUT}/budget.png`, Buffer.from(res.result.data, "base64")); console.log("saved budget", Math.round(r.h)); } else console.log("missing budget"); }
{ // customer-call card (custtest.py)
  const r = await ev(`(()=>{const e=document.querySelector('#custtest .card');if(!e)return null;const a=e.getBoundingClientRect();return {x:a.left+scrollX-8,y:a.top+scrollY-8,w:a.width+16,h:a.height+16}})()`);
  if (r) { const res = await send("Page.captureScreenshot", { format: "png", captureBeyondViewport: true, clip: { x: r.x, y: r.y, width: r.w, height: r.h, scale: 1 } });
    fs.writeFileSync(`${OUT}/custtest.png`, Buffer.from(res.result.data, "base64")); console.log("saved custtest", Math.round(r.h)); } else console.log("missing custtest"); }
{ // walk-out card (section 7, runs/walkout.json written by claims.py)
  const r = await ev(`(()=>{const h=document.getElementById('walkh'),w=document.getElementById('walk');if(!h||!w)return null;const a=h.getBoundingClientRect(),b=w.getBoundingClientRect();return {x:Math.min(a.left,b.left)+scrollX-8,y:a.top+scrollY-8,w:Math.max(a.width,b.width)+16,h:b.bottom-a.top+16}})()`);
  if (r) { const res = await send("Page.captureScreenshot", { format: "png", captureBeyondViewport: true, clip: { x: r.x, y: r.y, width: r.w, height: r.h, scale: 1 } });
    fs.writeFileSync(`${OUT}/walk-out.png`, Buffer.from(res.result.data, "base64")); console.log("saved walk-out", Math.round(r.h)); } else console.log("missing walk-out"); }
const top = await send("Page.captureScreenshot", { format: "png" }); fs.writeFileSync(`${OUT}/cover-viewport.png`, Buffer.from(top.result.data, "base64"));
ws.close(); chrome.kill();
