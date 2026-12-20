{
addEventListener('click',e=>{const a=e.target.closest('a[href]');if(a&&a.origin!==location.origin){a.target='_blank';a.rel='noopener'}},true);  // another site never opens inside the app
const face=f=>AV.person(f),pb=document.getElementById('pb'),chart=document.getElementById('chart'),works=!document.getElementById('fig');
if(!pb)document.body.classList.add('built');else{  // the architecture page has no figures to draw
document.body.classList.add(works?'works':'senses');
const tip=document.body.appendChild(document.createElement('div'));tip.id='who';tip.hidden=true;
document.addEventListener('pointerover',e=>{const b=e.target.closest('[data-face]');if(!b){tip.hidden=true;return}tip.innerHTML=`<b>${b.dataset.name}</b>${BIO[b.dataset.face]}`;tip.hidden=false;const a=b.getBoundingClientRect(),w=tip.getBoundingClientRect();tip.style.left=Math.max(6,Math.min(innerWidth-w.width-6,a.left+a.width/2-w.width/2))+'px';tip.style.top=(a.top<w.height+12?a.bottom+9:a.top-w.height-9)+'px'});
const picked=()=>document.querySelector('#ftab tr.sel')?.dataset.f;
const portrait=()=>{const f=picked();if(!f||pb.querySelector('.face')||works&&!pb.querySelector('.lk,h3'))return;const s=document.createElement('span');s.className='face';s.innerHTML=face(f);pb.prepend(s)};
new MutationObserver(portrait).observe(pb,{childList:true});
if(works){
 const NS='http://www.w3.org/2000/svg';
 const draw=()=>chart.querySelectorAll('g[data-row]').forEach(g=>{if(g.querySelector('.pf'))return;const l=g.querySelector('.rl'),s=document.createElementNS(NS,'svg');s.setAttribute('class','pf');s.setAttribute('x',0);s.setAttribute('y',+l.getAttribute('y')-14);s.setAttribute('width',30);s.setAttribute('height',30);s.setAttribute('viewBox','0 0 100 100');s.innerHTML=`<defs><clipPath id="pf"><rect width="100" height="100" rx="22"/></clipPath></defs><g clip-path="url(#pf)">${face(g.dataset.row)}</g>`;s.dataset.f=g.dataset.row;s.dataset.face=g.dataset.row;s.dataset.name=l.firstChild.textContent;s.style.cursor='pointer';g.append(s)});
 new MutationObserver(draw).observe(chart,{childList:true});draw();
}else{
 const sel=document.getElementById('fig'),box=document.createElement('div');box.id='faces';box.setAttribute('role','group');box.setAttribute('aria-label','Draw a figure’s horizon');
 document.querySelector('.ctl .wrap').prepend(box);
 const mark=()=>{const f=sel.value;box.classList.toggle('some',!!f);box.querySelectorAll('button').forEach(b=>b.setAttribute('aria-pressed',b.dataset.face===f))};
 // P11-A_02: the faces in time order, by the year the app's own roster gives each (birth, else horizon); ties by id
 const years=fetch('/view/roster').then(r=>r.ok?r.json():[]).then(r=>Object.fromEntries(r.map(f=>[f.figure_id,f.sort_year]))).catch(()=>({}));
 const byTime=Y=>(a,b)=>(Y[a.value]??Infinity)-(Y[b.value]??Infinity)||(a.value<b.value?-1:a.value>b.value?1:0);
 let filling=false;
 const fill=()=>{if(sel.options.length<2||box.children.length||filling)return;filling=true;years.then(Y=>{const n=sel.options.length-1;box.style.cssText=`--n:${n};--half:${Math.ceil(n/2)}`;box.innerHTML=[...sel.options].slice(1).sort(byTime(Y)).map(o=>`<button data-face="${o.value}" data-name="${o.text.replace(/ \(.*/,'')}" aria-label="${o.text}" aria-pressed="false">${face(o.value)}</button>`).join('')})};
 new MutationObserver(fill).observe(sel,{childList:true});fill();
 box.onclick=e=>{const b=e.target.closest('button');if(!b)return;sel.value=sel.value===b.dataset.face?'':b.dataset.face;sel.dispatchEvent(new Event('change',{bubbles:true}))};
 new MutationObserver(mark).observe(document.getElementById('ftab'),{subtree:true,attributes:true,attributeFilter:['class']});
}
}
}
