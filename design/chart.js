/* Response chart (design/DIRECTION.md): display only. It reads what the page already rendered in #rounds
   (MutationObserver) and the actor list the page loaded (ACT); it never calls the API and changes no run logic. */
(()=>{
const NS='http://www.w3.org/2000/svg',boxes=[...document.querySelectorAll('.rchart')];
const short=n=>n.split(' (')[0].split(/ who | and /)[0];
const state=()=>{ // rows and answers, from the DOM of the current run
  const rounds=[...document.querySelectorAll('#rounds .round')].map(r=>({label:(r.querySelector('.hd b')||{}).textContent||'',done:!!r.querySelector('.world'),sur:r.querySelectorAll('.world li b').length,
    ans:[...r.querySelectorAll('.actor')].map(a=>({name:(a.querySelector('.nm')||{}).textContent||'',act:(a.querySelector('.chip')||{}).textContent||'',side:a.classList.contains('inside')?'inside':'outside'}))}));
  let rows=Object.values(typeof ACT==='object'?ACT:{}).map(a=>({name:a.name,side:a.side}));
  rounds.forEach(r=>r.ans.forEach(a=>{if(!rows.find(x=>x.name===a.name))rows.push({name:a.name,side:a.side})}));
  if(rounds.length&&rounds[0].done)rows=rows.filter(x=>rounds.some(r=>r.ans.some(a=>a.name===x.name))); // an actor that is not part of this run leaves the sheet
  return {rounds,rows}};
const E=(t,a,txt)=>{const e=document.createElementNS(NS,t);for(const k in a)e.setAttribute(k,a[k]);if(txt!==undefined)e.textContent=txt;return e};
let seen=new Set();
function draw(){const {rounds,rows}=state();
  if(!rounds.length)seen=new Set();
  boxes.forEach(box=>{const mini=box.classList.contains('mini'),W=mini?560:1320,G=mini?218:300,RH=mini?27:30,top=mini?50:38,n=3,cw=(W-G-10)/n;
    const out=rows.filter(r=>r.side==='outside'),inn=rows.filter(r=>r.side!=='outside'),yV=top+out.length*RH+RH*.7,H=yV+RH*.7+inn.length*RH+10;
    const y=r=>{const i=out.indexOf(r);return i>-1?top+i*RH+RH/2:yV+RH*.7+inn.indexOf(r)*RH+RH/2};
    const svg=E('svg',{viewBox:`0 0 ${W} ${H}`});
    [...out,...inn].forEach(r=>{svg.append(E('line',{class:'grid',x1:G,x2:W-10,y1:y(r),y2:y(r)}));
      svg.append(E('text',{class:'rl'+(rounds.length?'':' idle'),x:G-14,y:y(r)+4,'text-anchor':'end'},short(r.name)))});
    for(let c=0;c<=n;c++)svg.append(E('line',{class:'col',x1:G+c*cw,x2:G+c*cw,y1:top-8,y2:H-6}));
    for(let c=0;c<n;c++){const [h,d]=((rounds[c]&&rounds[c].label)||('Round '+(c+1))).split(' · '),t=E('text',{x:G+c*cw+8,y:18});t.append(E('tspan',{class:'ch'},h));if(d)t.append(E('tspan',mini?{class:'cd',x:G+c*cw+8,dy:15}:{class:'cd',dx:10},d));svg.append(t)}
    const lines=E('g'),marks=E('g'),labels=E('g');
    for(let c=0;c<n;c++){const x0=G+c*cw,xa=x0+cw*.3,xb=x0+cw*.42,x1=x0+cw,R=rounds[c];
      [...out,...inn].forEach(r=>{const a=R&&R.ans.find(q=>q.name===r.name),d=`M${x0} ${yV}L${xa} ${y(r)}L${xb} ${y(r)}L${x1} ${yV}`,key=c+':'+r.name;
        if(!a){if(!R||!R.done){lines.append(E('path',{class:'sch',d}));marks.append(E('circle',{class:'stop sch',cx:xa,cy:y(r),r:3}))}return}
        const p=E('path',{class:'ans '+r.side,d,pathLength:1});if(seen.has(key))p.style.animation='none';seen.add(key);lines.append(p);
        marks.append(E('circle',{class:'stop '+r.side,cx:xa,cy:y(r),r:3.5}));
        labels.append(E('text',{class:'act '+r.side,x:xb+7,y:y(r)+4},a.act.replace(/_/g,' ')))});
      if(R&&R.done)marks.append(R.sur?E('path',{class:'sur',d:`M${x1} ${yV-8}l8 8l-8 8l-8-8z`}):E('circle',{class:'tick',cx:x1,cy:yV,r:4.5}))}
    marks.append(E('circle',{class:'dep',cx:G,cy:yV,r:mini?6:7})); // where the move leaves
    svg.append(lines,E('line',{class:'vir',x1:G-8,x2:W-10,y1:yV,y2:yV}),E('text',{class:'vl',x:G-14,y:yV+4.5,'text-anchor':'end'},'Vireon'),marks,labels);
    box.replaceChildren(svg)});
  const st=document.getElementById('chartstate');
  if(st)st.textContent=rounds.length?'Now showing: '+rounds.length+' of 3 rounds of the run in step 3. A yellow diamond marks a surprise.':'Dashed lines are not played yet.'}
let t;const later=()=>{clearTimeout(t);t=setTimeout(draw,60)};
new MutationObserver(later).observe(document.getElementById('rounds'),{childList:true,subtree:true});
draw();setTimeout(draw,1500);setTimeout(draw,4000); // the actor list arrives with the first API answer
})();
/* Phone tables: each cell of the brief and of the prediction table carries its column heading (data-th), so the
   stylesheet can stack a row and still say what each cell is. Display only; reads the header row the page rendered. */
(()=>{const lab=()=>document.querySelectorAll('#brief table,#predq table').forEach(t=>{const h=[...t.querySelectorAll('th')].map(x=>x.textContent.trim());
  t.querySelectorAll('td').forEach(d=>{const v=h[d.cellIndex]||'';if(d.dataset.th!==v)d.dataset.th=v})});
['brief','predq'].forEach(i=>new MutationObserver(lab).observe(document.getElementById(i),{childList:true,subtree:true}));lab()})();
