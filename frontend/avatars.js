// The deliberation view's pictures (Phase 10a): drawn by code as SVG, no image files.
// AV.person(figure_id) -> SVG, or null for an unknown id; AV.role("H"|"R"|"O"|"E"|"D") -> SVG.
// Likenesses, and the picture each figure "chose", are invented. Display only: no model sees them.
const AV=(()=>{
const K='#2b1d1a',S=`stroke="${K}" stroke-width="2.4" stroke-linejoin="round" stroke-linecap="round"`;
const P=(d,f,x='')=>`<path d="${d}" fill="${f}" ${S} ${x}/>`,E=(x,y,a,b,f,s=S)=>`<ellipse cx="${x}" cy="${y}" rx="${a}" ry="${b}" fill="${f}" ${s}/>`,L=(d,w=2.4,c=K)=>`<path d="${d}" fill="none" stroke="${c}" stroke-width="${w}" stroke-linecap="round" stroke-linejoin="round"/>`;
const curls=(a,f)=>a.map(([x,y,r])=>E(x,y,r,r,f)).join('')+a.map(([x,y,r])=>E(x,y,r-1.2,r-1.2,f,'')).join('');
const back={long:h=>P('M50 17C24 17 22 40 21 58C20 72 17 80 22 84L78 84C83 80 80 72 79 58C78 40 76 17 50 17Z',h),mane:h=>curls([[24,40,11],[22,54,10],[30,27,11],[42,20,11],[58,20,11],[70,27,11],[76,40,11],[78,54,10]],h),
 queue:h=>P('M70 60Q84 66 80 84L72 82Z',h),bun:h=>E(50,17,12,10,h)};
const front={short:h=>P('M28 47C24 22 38 18 51 18C66 18 76 25 72 47C70 38 67 34 62 32C52 36 40 35 35 31C31 35 30 40 28 47Z',h),
 swept:h=>P('M28 46C22 24 36 14 54 16C70 17 77 29 72 47C71 39 69 35 65 32C55 34 44 31 38 25C37 33 30 36 28 46Z',h),
 curly:h=>curls([[29,38,7],[33,28,8],[43,22,8],[54,21,8],[65,26,8],[71,37,7]],h),
 tufts:h=>P('M29 36C21 38 20 52 27 58C30 52 30 44 29 36Z',h)+P('M71 36C79 38 80 52 73 58C70 52 70 44 71 36Z',h),
 part:h=>P('M50 21C34 19 26 32 25 60C31 54 31 42 36 35C42 31 47 28 50 21C53 28 58 31 64 35C69 42 69 54 75 60C74 32 66 19 50 21Z',h),
 recede:h=>P('M28 48C23 30 31 21 41 21C36 27 33 34 32 40C31 43 29 45 28 48Z',h)+P('M72 48C77 30 69 21 59 21C64 27 67 34 68 40C69 43 71 45 72 48Z',h),
 wig:h=>P('M27 44C22 18 40 13 50 13C60 13 78 18 73 44C68 33 60 30 50 30C40 30 32 33 27 44Z',h)+[44,53].map(y=>`<rect x="17" y="${y}" width="14" height="8" rx="4" fill="${h}" ${S}/><rect x="69" y="${y}" width="14" height="8" rx="4" fill="${h}" ${S}/>`).join(''),
 ring:h=>curls([[31,33,5.5],[37,27,5.5],[45,24,5.5],[55,24,5.5],[63,27,5.5],[69,33,5.500],[28,42,5],[72,42,5]],h)};
const beard={short:h=>P('M29 50C29 72 39 79 50 79C61 79 71 72 71 50C68 57 63 58 59 57L41 57C37 58 32 57 29 50Z',h),
 full:h=>P('M28 48C24 72 34 91 50 91C66 91 76 72 72 48C69 57 64 58 59 57L41 57C36 58 31 57 28 48Z',h),
 huge:h=>P('M27 47C17 70 28 98 50 98C72 98 83 70 73 47C70 57 64 58 59 57L41 57C36 58 30 57 27 47Z',h),
 thin:h=>P('M42 66C43 80 47 93 50 98C53 93 57 80 58 66C54 70 46 70 42 66Z',h),goat:h=>P('M44 67C44 75 48 79 50 79C52 79 56 75 56 67C53 69 47 69 44 67Z',h),
 chops:h=>P('M28 42C27 56 30 66 38 70C38 62 35 56 33 46Z',h)+P('M72 42C73 56 70 66 62 70C62 62 65 56 67 46Z',h)};
const tache={thin:h=>L('M41 60Q46 56 50 58.500Q54 56 59 60',3.200,h),full:h=>P('M38 62C41 55 47 55 50 57C53 55 59 55 62 62C57 64 53 62 50 61C47 62 43 64 38 62Z',h),
 walrus:h=>P('M31 67C33 54 45 52 50 56C55 52 67 54 69 67C63 73 55 70 50 67C45 70 37 73 31 67Z',h),droop:h=>P('M50 57C43 55 38 60 35 74C41 70 45 63 50 62C55 63 59 70 65 74C62 60 57 55 50 57Z',h)};
const wear={robe:c=>P('M10 104C12 84 28 78 40 76L50 88L60 76C72 78 88 84 90 104Z',c)+L('M40 76L58 104M60 76L50 88'),
 toga:c=>P('M10 104C12 84 28 78 40 76Q50 84 60 76C72 78 88 84 90 104Z','#f3ece0')+P('M60 76C74 78 88 84 90 104L34 104C50 98 60 88 60 76Z',c),
 coat:c=>P('M10 104C12 84 28 78 39 76L50 86L61 76C72 78 88 84 90 104Z',c)+P('M41 75L50 88L59 75L61 104L39 104Z','#f7f2e9')+P('M50 84L41 80L41 91ZM50 84L59 80L59 91Z',K),
 cravat:c=>P('M10 104C12 84 28 78 39 76L50 86L61 76C72 78 88 84 90 104Z',c)+P('M40 75Q50 81 60 75L58 86Q62 96 55 102L45 102Q38 96 42 86Z','#fbf8f1')+L('M44 87Q50 90 56 87'),
 ruff:c=>P('M10 104C12 88 28 82 50 82C72 82 88 88 90 104Z',c)+curls([[28,80,6],[36,84,6],[45,86,6],[55,86,6],[64,84,6],[72,80,6]],'#fbf8f1'),
 band:c=>P('M10 104C12 84 28 78 40 76L60 76C72 78 88 84 90 104Z',c)+P('M36 76L50 82L64 76L66 88L50 92L34 88Z','#fbf8f1'),
 dress:(c)=>P('M34 79Q50 98 66 79L60 74L40 74Z','#f2cfae','stroke="none"')+P('M14 104C16 86 30 82 36 80Q50 96 64 80C70 82 84 86 86 104Z',c)+L('M36 80Q50 96 64 80',4,'#fbf8f1')};
const hat={cap:c=>P('M28 33C28 12 72 12 72 33C58 28 42 28 28 33Z',c)+P('M44 18L46 8L54 8L56 18Z',c),
 mob:c=>P('M24 40C18 18 36 8 50 8C64 8 82 18 76 40C70 34 66 30 50 30C34 30 30 34 24 40Z','#fbf8f1')+L('M27 33Q50 20 73 33',3.500,c),
 turban:c=>P('M25 36C20 14 40 9 52 10C70 11 80 22 75 37C62 28 40 27 25 36Z',c)+L('M30 28Q48 16 70 20M34 20Q52 16 74 30'),
 knot:c=>E(50,12,7,7,c)+L('M41 17L59 11',3.500,'#c8963e'),fillet:c=>L('M29 34Q50 24 71 34',4.500,c),
 laurel:()=>[[30,33,-60],[34,26,-45],[41,21,-25],[70,33,60],[66,26,45],[59,21,25]].map(([x,y,r])=>`<ellipse cx="${x}" cy="${y}" rx="7" ry="3.400" transform="rotate(${r} ${x} ${y})" fill="#7f9a3a" ${S}/>`).join(''),
 soft:c=>P('M26 31C24 14 76 12 76 29C62 25 40 26 26 31Z',c)};
const A='#f2cfae',B='#e3b38a',C2='#d9a273',D='#8a5a3c',W='#f1eee8',G='#b9b3ab';
const F={
marcus_aurelius:{s:B,h:'#6b4528',f:'curly',b:'short',m:'full',w:'toga',c:'#8e2f3c',t:'laurel'},
plato:{s:B,h:W,f:'short',b:'full',m:'full',w:'toga',c:'#4e7fa8',t:['fillet','#c8963e']},
frederick_douglass:{s:D,h:'#cfcac2',k:'mane',f:'swept',b:'short',m:'full',w:'coat',c:'#2f3a4d'},
charles_darwin:{s:A,h:W,f:'tufts',b:'huge',m:'droop',w:'coat',c:'#3d3a36',e:1},
sun_tzu:{s:B,h:K,f:'short',b:'goat',m:'droop',w:'robe',c:'#a8392f',t:['knot',K]},
william_shakespeare:{s:A,h:'#6b4022',k:'long',f:'recede',b:'goat',m:'thin',w:'ruff',c:'#33302e'},
carl_jung:{s:A,h:W,f:'recede',m:'full',g:1,w:'coat',c:'#6d5a45'},
aristotle:{s:C2,h:'#7a4d2b',f:'short',b:'short',m:'full',w:'toga',c:'#5c8a5a'},
karl_marx:{s:B,h:G,k:'mane',f:'swept',b:'huge',m:['full','#4a4440'],w:'coat',c:'#2e2b2a'},
mary_wollstonecraft:{s:A,h:'#8a5530',k:'long',f:'part',x:1,w:'dress',c:'#4f6f8f',t:['soft','#e9dfd0']},
jane_austen:{s:A,h:'#6b4022',f:'ring',x:1,w:'dress',c:'#7fa3b5',t:['mob','#6f9bb0']},
david_hume:{s:A,h:A,n:1,w:'cravat',c:'#a8452f',t:['turban','#d07a4a']},
john_stuart_mill:{s:A,h:'#8d7a66',f:'tufts',b:'chops',w:'coat',c:'#2f3440'},
adam_smith:{s:A,h:W,f:'wig',w:'cravat',c:'#8a6a4a',n:1},
rene_descartes:{s:A,h:K,k:'long',f:'part',b:'goat',m:'thin',w:'band',c:'#2b2a2c'},
john_locke:{s:A,h:'#d8d2c8',k:'long',f:'recede',w:'cravat',c:'#7a4a35',z:1},
confucius:{s:B,h:W,f:'recede',b:'thin',m:'droop',w:'robe',c:'#3f7a78',t:['cap','#2f3b4a']},
saint_paul:{s:C2,h:'#4a3020',f:'tufts',b:'full',m:'full',w:'toga',c:'#b0563a'},
immanuel_kant:{s:A,h:W,k:'queue',f:'wig',w:'cravat',c:'#5d6b3f',z:1},
friedrich_nietzsche:{s:A,h:'#4a2f20',f:'swept',m:'walrus',e:1,w:'coat',c:'#3b3f55'},
niccolo_machiavelli:{s:A,h:K,f:'short',w:'band',c:'#a02f35',q:1},
thomas_hobbes:{s:A,h:W,k:'long',f:'recede',b:'goat',m:'thin',w:'band',c:'#2d2b30'},
benjamin_franklin:{s:A,h:'#c9c1b6',k:'long',f:'recede',g:1,w:'cravat',c:'#7b5136',n:1},
william_james:{s:A,h:'#7d6a58',f:'recede',b:'short',m:'full',w:'coat',c:'#4e5f4c',e:1},
florence_nightingale:{s:A,h:'#5a3a26',k:'long',f:'part',x:1,w:'dress',c:'#1e1c22',t:['soft','#fbf8f1']},
emma_goldman:{s:A,h:'#3a2a22',k:'long',f:'curly',g:1,x:1,w:'dress',c:'#3a3f4a'},
maria_montessori:{s:A,h:'#cfcac2',k:'bun',f:'part',x:1,w:'dress',c:'#2c2a33',n:1},
murasaki_shikibu:{s:'#f8f1e8',h:'#141012',k:'long',f:'part',w:'robe',c:'#6b3d8a'}};

const call=(t,v,d)=>!v?'':Array.isArray(v)?t[v[0]](v[1]):t[v](d);
const svg=i=>`<svg class="av" viewBox="0 0 100 100" aria-hidden="true">${i}</svg>`;
const R=(c,x=0,y=0,w=100,hh=100)=>`<rect x="${x}" y="${y}" width="${w}" height="${hh}" fill="${c}"/>`,G_=(t,i)=>`<g transform="${t}">${i}</g>`,C=(x,y,r,f)=>E(x,y,r,r,f,''),D_=(d,f)=>`<path d="${d}" fill="${f}"/>`;
// Expression and features: e eyes, n nose, o mouth, w wrinkles, r brows
const EYE={dot:(x)=>E(x,47,2.500,3.200,K,'')+C(x+.9,45.900,.9,'#fff'),narrow:x=>L(`M${x-4} 46.500Q${x} 43.500 ${x+4} 46.500`,2)+E(x,47.300,2.200,2,K,''),wide:x=>E(x,47,4.400,4.600,'#fff')+E(x+.6,47.300,2.200,2.600,K,''),happy:x=>L(`M${x-4} 48Q${x} 43 ${x+4} 48`,2.600),tired:x=>E(x,47.500,2.500,2.800,K,'')+L(`M${x-4.500} 45L${x+4.500} 45`,2)+L(`M${x-3.500} 52.500Q${x} 54.500 ${x+3.500} 52.500`,1.300,'#9a6a52'),side:x=>E(x,47,4.600,3.800,'#fff')+E(x+2.200,47,2.200,2.800,K,'')};
const NOSE={small:'M50 48Q53.500 54 49.500 55',long:'M50 44Q55.500 56 48.500 58',hook:'M50 43Q58 50 53 57Q50 59 48 56.500',broad:'M46 55Q45 58.500 50 59Q55 58.500 54 55',round:'M47 56Q50 60 54 56.500Q55.500 53 52.500 52'};
const MOUTH={calm:'M45 64Q50 67 55 64',smirk:'M44 64.500Q52 67 57.500 60.500',grin:'M42 62Q50 72 58 62Z',firm:'M44.500 65L55.500 65',down:'M44.500 66.500Q50 63 55.500 66.500',small:'M47.500 64.500Q50 66 52.500 64.500'};
const BROW={flat:'M36.500 41L46 41M54 41L63.500 41',arch:'M37 41Q41 37.500 46 40M54 40Q59 37.500 63 41',angry:'M36 38.500L46 42.500M54 42.500L64 38.500',worry:'M36.500 41.500L46 38M54 38L63.500 41.500',one:'M37 42Q41 40 46 41.500M54 38Q59 33.500 64 38'};
function face(o){const rx=o.n?24.500:o.z?19:21.500,[e='dot',n='small',m='calm',r='arch',w=0]=(o.x2||'dot small calm arch').split(' '),h=o.h,pale=[A,W,G,'#cfcac2','#d8d2c8','#c9c1b6'].includes(h);
 return E(50-rx,50,4,6,o.s)+E(50+rx,50,4,6,o.s)+P(`M${50-rx} 44C${50-rx} 20 ${50+rx} 20 ${50+rx} 44C${50+rx} 62 ${o.n?67:62} 74 50 74C${o.n?33:38} 74 ${50-rx} 62 ${50-rx} 44Z`,o.s)
 +E(37,57,4.500,2.800,'#e0705a44','')+E(63,57,4.500,2.800,'#e0705a44','')+EYE[e](42)+EYE[e](58)+(o.x?L('M38.500 44.500L36 42.500M61.500 44.500L64 42.500',2):'')+L(NOSE[n],2)
 +(+w?L('M42 33Q50 31 58 33M44 37Q50 35.500 56 37',1.300,'#9a6a52')+L('M34.500 50L32.500 52M65.500 50L67.500 52',1.300,'#9a6a52'):'')
 +(m=='grin'?P(MOUTH.grin,'#fff'):'')+L(BROW[r],o.b||o.m?3.600:2.800,pale?'#857c73':h)+`<!--m-->${m=='grin'?'':L(MOUTH[m],2.400,['short','full','huge'].includes(o.b)?'#8c3b34':K)}`}
const fig=(id,x={})=>{const o={...F[id],...x},h=o.h;return call(back,o.k,h)+`<rect x="42" y="66" width="16" height="17" fill="${o.s}" ${S}/>`+call(wear,o.w,o.c)+call(beard,o.b,h).replace(/^/,face(o).split('<!--m-->')[0])+(face(o).split('<!--m-->')[1]||'')+call(tache,o.m,h)+call(front,o.f,h)+call(hat,o.t)+(o.g?E(42,47.500,6.500,6.500,'#ffffff30')+E(58,47.500,6.500,6.500,'#ffffff30')+L('M48.500 47Q50 45.500 51.500 47',2):'')};
// Recolour by arithmetic on the hex codes, so no SVG filters: monochrome and two-tone pictures
const lum=x=>{const n=parseInt(x.slice(1,7),16);return((n>>16)*.3+((n>>8)&255)*.59+(n&255)*.11)/255},mix=(a,b,t)=>'#'+[1,3,5].map(i=>Math.round(parseInt(a.substr(i,2),16)*(1-t)+parseInt(b.substr(i,2),16)*t).toString(16).padStart(2,'0')).join('');
const duo=(s,a,b,f=t=>t)=>s.replace(/#fff(?![0-9a-f])/g,'#ffffff').replace(/#[0-9a-f]{6}/g,x=>mix(a,b,f(lum(x))));
const X=(id,v)=>{F[id].x2=v};
X('frederick_douglass','dot broad firm angry 1');X('charles_darwin','tired round calm worry 1');X('william_shakespeare','narrow long smirk one');X('aristotle','dot long firm flat');X('karl_marx','dot broad firm angry 1');X('mary_wollstonecraft','dot long firm flat');X('david_hume','happy round grin arch');X('john_stuart_mill','tired long small worry 1');X('rene_descartes','side hook calm one');X('confucius','happy small calm arch 1');X('friedrich_nietzsche','wide long firm angry 1');X('niccolo_machiavelli','side hook smirk one');X('benjamin_franklin','happy round grin arch 1');X('william_james','narrow long calm one');X('marcus_aurelius','tired hook calm worry');
X('maria_montessori','happy round calm arch 1');X('florence_nightingale','dot small calm flat');X('emma_goldman','dot round firm flat 1');X('murasaki_shikibu','narrow small small arch');
Object.assign(F.niccolo_machiavelli,{f:'recede',z:1,q:0});Object.assign(F.aristotle,{h:'#5b4636',f:'swept',b:'short'});
const arm=c=>P('M36 88Q18 76 -8 54L-8 110H34Z',c)+L('M20 96Q10 88 2 84',1.800);
const PIC={
// coin: emperors put their own heads on the money
marcus_aurelius:()=>R('#2a2321')+C(50,50,45,'#8a5a2b')+C(50,50,41,'#c58a45')+G_('translate(13 14) scale(.74)',duo(fig('marcus_aurelius'),'#5a3514','#e9b873'))+Array.from({length:36},(_,i)=>C(50+43*Math.cos(i*.1745),50+43*Math.sin(i*.1745),1.100,'#f0cf94')).join(''),
// the cave
plato:()=>R('#1c1512')+D_('M30 100C22 60 36 26 58 22C82 20 92 56 90 100Z','#f6b73c')+D_('M40 100C34 66 44 38 60 34C78 34 84 62 82 100Z','#ffe08a')+D_('M54 100L55 74Q50 66 56 62Q54 54 60 53Q66 54 64 62Q70 66 65 74L67 100Z','#1c1512')+D_('M0 100L0 74Q18 66 34 84L38 100Z','#3a2a22'),
// studio photograph, never smiling
frederick_douglass:()=>duo(R('#8d8d8d')+D_('M0 0L60 0L24 100L0 100Z','#a9a9a9')+G_('translate(0 4)',fig('frederick_douglass')),'#120d09','#f4ead8',t=>Math.pow(t,1.35))+`<path fill-rule="evenodd" fill="#f4ead8" d="M0 0H100V100H0ZM50 4C22 4 8 26 8 50C8 76 24 97 50 97C76 97 92 76 92 50C92 26 78 4 50 4Z"/>`,
// selfie in the field, finch included
charles_darwin:()=>R('#8fd0ea')+D_('M0 62Q30 46 60 58T100 52V100H0Z','#6da34d')+G_('rotate(-9 50 60) translate(4 8) scale(1.02)',fig('charles_darwin'))+arm('#3d3a36')+G_('translate(50 12)',L('M11 20V26M15 20V25',1.800)+P('M2 16Q4 4 14 5Q22 6 22 12L30 17L20 20Q8 24 2 16Z','#c98a3d')+C(17,10,1.600,K)+P('M21.500 9L28 11L22 13Z','#f2c14b')),
// gives nothing away
sun_tzu:()=>R('#e9e2d4')+G_('translate(0 6)',duo(fig('sun_tzu'),'#14110f','#14110f'))+`<rect x="74" y="72" width="17" height="17" rx="2" fill="#c0291f"/>`+L('M77.500 75.500H87.500V85.500H77.500V79H84V82H81',1.500,'#f6ead8'),
// on stage
william_shakespeare:()=>R('#3a0d2e')+D_('M50 -10L92 100L8 100Z','#ffd86b')+G_('translate(4 10) scale(.92)',fig('william_shakespeare',{c:'#7a2bb5'}))+P('M0 0H30Q24 50 8 78L0 78Z','#d2203a')+P('M100 0H70Q76 50 92 78L100 78Z','#d2203a')+P('M0 0H100V10Q87 20 75 10Q62 20 50 10Q38 20 25 10Q12 20 0 10Z','#f03a4f'),
// a mandala
carl_jung:()=>R('#15295c')+C(50,50,44,'#e8b23a')+C(50,50,39,'#b3273b')+[0,45,90,135,180,225,270,315].map(a=>G_(`rotate(${a} 50 50)`,D_('M50 50Q38 30 50 13Q62 30 50 50Z',a%90?'#2f8f8a':'#f3d36b')+C(50,23,3,a%90?'#f3d36b':'#b3273b'))).join('')+C(50,50,12,'#15295c')+C(50,50,7,'#f6ead0'),
// company headshot
aristotle:()=>R('#c9d1d8')+D_('M100 0V100H40Q96 60 60 0Z','#b3bec8')+G_('translate(-9 -4) scale(1.18)',fig('aristotle')),
// poster
karl_marx:()=>R('#d8201f')+[0,30,60,90,120,150,180,210,240,270,300,330].map(a=>G_(`rotate(${a} 50 50)`,D_('M50 50L42 -30L58 -30Z','#f2452f'))).join('')+G_('translate(0 3)',duo(fig('karl_marx'),'#1b0d0c','#ffe9c9',t=>t>.55?1:0)),
// oil portrait, framed
mary_wollstonecraft:()=>R('#8a6420')+R('#d9ab4a',3,3,94,94)+R('#7a551a',10,10,80,80)+R('#3d4a3a',12,12,76,76)+`<svg x="12" y="12" width="76" height="76" viewBox="6 4 88 88">${D_('M0 0H60Q20 40 30 100H0Z','#52614b')}${fig('mary_wollstonecraft')}</svg>`+[[6.500,6.500],[93.500,6.500],[6.500,93.500],[93.500,93.500]].map(a=>C(a[0],a[1],4,'#f3d28a')).join(''),
// cut-paper silhouette
jane_austen:()=>R('#e7c9c4')+E(50,50,40,46,'#fbf6ec','')+L('M50 4A40 46 0 0 1 50 96A40 46 0 0 1 50 4',1.600,'#2b2320')+D_('M30 88Q34 76 42 73L41 64Q30 60 29 46Q22 42 27 30Q34 16 50 18Q64 20 64 32L65 38L70 47Q71 49 67 50L67 53L68 55L66 57L67 60Q66 65 57 64L56 72Q68 76 71 88Q50 98 30 88Z','#231c1a')+D_('M28 34Q18 34 20 26Q26 24 30 28Z','#231c1a'),
// dinner selfie
david_hume:()=>R('#5c2d1c')+C(16,18,9,'#ffcf66')+C(84,24,7,'#ffcf66')+C(60,10,5,'#e89a3c')+G_('rotate(8 50 60) translate(-6 2) scale(1.13)',fig('david_hume'))+P('M76 58H94Q95 74 85 76Q75 74 76 58Z','#fff4e6')+D_('M77.500 65H92.500Q92 73 85 74.500Q78 73 77.500 65Z','#8e1f34')+L('M85 76V92M78 93H92',2.600),
// at the office
john_stuart_mill:()=>R('#5a3a24')+[0,34,68].map((y,r)=>R('#3a2416',0,y+29,100,5)+Array.from({length:12},(_,i)=>R(['#8e2f3c','#2f5d62','#c08a3a','#44506e','#7a6a4a'][(i*3+r)%5],i*8.600+1,y+5+(i*7+r*5)%9,6.800,24-(i*7+r*5)%9)).join('')).join('')+G_('translate(0 6)',fig('john_stuart_mill')),
// one pin
adam_smith:()=>R('#f4c9b8')+G_('rotate(38 50 50)',R('#7d8790',48.600,24,2.800,58)+D_('M48.600 82H51.400L50 92Z','#7d8790')+R('#b6c0c8',48.600,24,1,58)+C(50,21,7.500,'#e0413a')+C(47.500,18.500,2,'#ffb3a8')),
// on his own axes
rene_descartes:()=>R('#f5f8ff')+Array.from({length:9},(_,i)=>L(`M${(i+1)*10} 0V100M0 ${(i+1)*10}H100`,.6,'#b9cdf0')).join('')+G_('translate(8 12) scale(.86)',duo(fig('rene_descartes'),'#1d3f94','#f5f8ff'))+L('M10 0V100M0 90H100',1.800,'#d8343a')+L('M7 6L10 1L13 6M94 87L99 90L94 93',1.800,'#d8343a'),
// white paper, void of all characters
john_locke:()=>R('#9db8c4')+G_('rotate(-5 50 50)',R('#6f8c99',27,17,52,70)+R('#fffdf7',24,13,52,70)),
// ink on paper
confucius:()=>R('#efe4cc')+D_('M0 70Q22 40 38 62T72 48T100 66V100H0Z','#d8ccb3')+D_('M0 84Q30 64 56 80T100 78V100H0Z','#c4b79d')+G_('translate(0 3)',duo(fig('confucius'),'#231f1c','#f3ead6',t=>t*.95))+`<rect x="82" y="8" width="11" height="17" rx="1.500" fill="#b92b20"/>`+L('M84.500 11H90.500V22H84.500V14.500H88V18.500',1.300,'#f3ead6'),
// he wrote letters
saint_paul:()=>R('#1f6f73')+G_('rotate(-7 50 50)',P('M14 28H86V76H14Z','#f3e2bd')+P('M14 28L50 56L86 28Z','#e6cd9b')+C(50,56,10,'#b3202c')+C(50,56,6.500,'#d3404a')),
// the starry heavens above
immanuel_kant:()=>R('#0c1440')+D_('M0 70Q40 20 100 0V30Q50 46 0 100Z','#25307a')+[[12,14,1.500],[24,34,1],[34,10,2],[46,26,1.200],[58,12,1.500],[70,30,2.200],[84,14,1.400],[90,40,1.200],[16,54,1.600],[38,46,1.500],[62,50,1],[78,58,1.700],[52,64,1.100],[28,68,1],[92,66,1]].map(s=>C(s[0],s[1],s[2],'#fff3c4')).join('')+E(50,94,64,22,'#4b4aa5','')+E(50,97,48,18,'#8a6fc0','')+D_('M0 92Q50 80 100 90V100H0Z','#05081f')+D_('M47 87L47.500 78Q46 74 49 73Q48 69 51 68.500Q54 69 53 73Q56 74 54.500 78L55 87Z','#05081f')+L('M56 76L58 87',1.200,'#05081f'),
// far too close to the camera
friedrich_nietzsche:()=>R('#e2662f')+G_('rotate(-6 50 50) translate(-63 -61) scale(2.2)',fig('friedrich_nietzsche')),
// half in shadow
niccolo_machiavelli:()=>R('#241a22')+G_('translate(-4 0) scale(1.08)',fig('niccolo_machiavelli'))+`<path d="M0 0H50Q46 30 50 50T50 100H0Z" fill="#120b14" opacity=".72"/>`,
// the Leviathan
thomas_hobbes:()=>R('#f2b441')+C(72,26,13,'#e4572e')+D_('M18 66Q14 22 46 22Q74 24 70 52L84 46Q80 60 66 62Q52 62 54 46Q52 38 44 42Q38 48 44 70Z','#123c4a')+C(60,36,3.400,'#f2b441')+D_('M24 34L12 28L22 44L10 46L20 56Z','#123c4a')+D_('M0 66Q12 58 25 66T50 66T75 66T100 66V100H0Z','#1d6f82')+D_('M0 80Q12 72 25 80T50 80T75 80T100 80V100H0Z','#14505f'),
// holiday snap, bad weather
benjamin_franklin:()=>R('#3b4a78')+C(20,12,16,'#222c50')+C(44,6,17,'#2a3560')+C(74,10,18,'#222c50')+D_('M84 20L70 44H80L72 66L94 36H83L91 20Z','#ffe14d')+G_('rotate(-8 50 60) translate(-4 8)',fig('benjamin_franklin'))+arm('#7b5136')+G_('translate(8 24) rotate(-18)',P('M8 0L16 10L8 24L0 10Z','#e8413a')+L('M8 24Q14 32 8 40',1.500)),
// pencil and wash: he trained as a painter
william_james:()=>R('#f7f1e4')+D_('M8 22Q40 2 88 16Q98 50 86 84Q50 98 14 84Q2 50 8 22Z','#cfe0cf')+D_('M22 30Q60 14 82 40Q84 70 60 84Q24 80 22 30Z','#f3d6a8')+G_('translate(0 5)',fig('william_james').replace(/fill="#[0-9a-f]{6}"/g,'fill="none"').replaceAll(K,'#4a4a55').replaceAll('stroke-width="2.4"','stroke-width="1.5"'))+L('M14 88L26 78M20 92L34 80M28 94L42 82M66 94L78 82M74 94L86 84',1.200,'#4a4a55'),
// on the thousand-lire note
maria_montessori:()=>R('#dfe9d3')+Array.from({length:7},(_,i)=>E(50,50,47-i*2.2,47-i*2.2,'none',`stroke="#7fa07a" stroke-width=".6"`)).join('')+Array.from({length:24},(_,i)=>G_(`rotate(${i*15} 50 50)`,E(50,10,3,9,'none',`stroke="#9cb894" stroke-width=".6"`))).join('')+E(50,50,33,33,'#e9f0df','')+`<svg x="17" y="17" width="66" height="66" viewBox="0 0 100 100"><clipPath id="mm"><circle cx="50" cy="50" r="50"/></clipPath><g clip-path="url(#mm)">${duo(R('#e9f0df')+G_('translate(-14 -6) scale(1.28)',fig('maria_montessori')),'#173222','#eef3e6',t=>Math.pow(t,1.3))}${Array.from({length:30},(_,i)=>L(`M0 ${i*3.4}H100`,.35,'#e9f0df')).join('')}</g></svg>`+E(50,50,33,33,'none',`stroke="#2f5a3a" stroke-width="1.6"`),
// the lady with the lamp: the Turkish lantern on her night rounds at Scutari
florence_nightingale:()=>R('#16162a')+[[64,80],[80,76],[92,73]].map(([x,y],i)=>R('#24223a',x,y,14-i*3,4-i*.8)).join('')+[46,36,27,20].map((r,i)=>C(26,64,r,['#201f34','#2e2738','#463532','#6a4a30'][i])).join('')+G_('translate(14 4) scale(.9)',fig('florence_nightingale'))+`<path d="M60 0H100V100H60Q74 60 60 0Z" fill="#0c0b18" opacity=".55"/>`+P('M44 84Q34 82 28 74L32 70Q38 76 46 78Z','#1e1c22')+E(29,71,2.600,2.200,A)+L('M28 58V68',1.600,'#3a2a1c')+E(28,56,3,3,'none',`stroke="#3a2a1c" stroke-width="1.600"`)+P('M21 70H35L33 67H23Z','#5a4a3a')+`<rect x="20" y="70" width="16" height="26" rx="5" fill="#ffe08a" ${S}/>`+[75,80,85,90].map(y=>L(`M20.500 ${y}H35.500`,1,'#d9a54a')).join('')+P('M21 96H35L33 99H23Z','#5a4a3a')+E(28,83,3.500,6,'#fff4c8',''),
// arrested again: the police photograph
emma_goldman:()=>duo(R('#b8b4ac')+Array.from({length:9},(_,i)=>L(`M0 ${8+i*10}H100`,.8,'#e8e4dc')+L(`M0 ${8+i*10}H7`,1.6,'#2b2b2b')).join('')+G_('translate(0 4)',fig('emma_goldman',{c:'#55524e'})),'#141210','#f2eee6')+`<rect x="30" y="80" width="40" height="17" rx="1" fill="#141210"/>`+L('M35 86H52M35 91H62',1.600,'#f2eee6'),
// eyes lowered to her page
murasaki_shikibu:()=>R('#e6d3a4')+E(14,22,18,4,'#f3e3b6','')+E(80,12,16,3.500,'#f3e3b6','')+E(8,70,16,9,'#b9b48a','')+E(20,74,10,6,'#a8a676','')+R('#5b3a6a',93,0,7,70)+L('M93 0V70',1.200,'#2b1d1a')
+G_('rotate(-12 48 44)',P('M32 40C28 62 32 78 40 82H62C70 78 72 60 67 38Z','#1d1719')+D_('M31.500 34Q21 62 6 104H31Q30 72 34.500 46Z','#1d1719cc')+D_('M67.500 33Q79 60 98 104H74Q70 72 65.500 46Z','#1d1719cc')+Array.from({length:12},(_,i)=>L(`M${31.5+i*.25} ${34+i*1.2}Q${24-i*.4+(i%3)} ${64+i} ${6+i*2.1} 104`,.5+(i%4)*.35,'#0f0b0c')).join('')+Array.from({length:12},(_,i)=>L(`M${67.5-i*.2} ${33+i*1.2}Q${78+i*.3-(i%3)} ${62+i} ${98-i*2.1} 104`,.5+(i%4)*.35,'#0f0b0c')).join(''))
+P('M42 60L58 58L60 84L42 86Z','#f8f1e8')
+P('M-2 100Q4 80 28 76Q42 72 50 80Q66 72 84 78Q100 84 102 100Z','#6b3d8a')+[[14,92],[80,92],[90,82],[30,84]].map(([x,y])=>C(x,y,3.600,'#8a5cb0')+C(x,y,1.500,'#c9a95a')).join('')
+L('M40 74L54 100L72 74',7,'#e7d3a8')+L('M38 76L54 104L74 75',2.600,'#c0392f')+L('M45 76L54 94L64 76',2.200,'#b89ac8')
+G_('rotate(-12 48 44)',P('M46 17C34 19 30 33 32 46C34 60 42 68 52 68C62 67 68 58 67 44C66 30 58 16 46 17Z','#f8f1e8')
+L('M36 44Q39.500 46.200 43 44.500',1.500)+L('M50 43.500Q54 46.200 58 43.800',1.500)+E(39,35.500,2.600,1,'#4a3a3a','')+E(53.500,35,3,1,'#4a3a3a','')+L('M44.500 49Q42.500 54 45.500 55.500',1.300,'#9a6a52')+E(46,61,2.400,1.200,'#c0392f','')+E(37,53,3.400,1.800,'#e0705a33','')+E(59,52,3.400,1.800,'#e0705a33','')
+P('M45.200 14.500C36 15.500 30 25 31 40C33.500 31 38 25.500 44.400 22.500Z','#1d1719',`stroke="#141012" stroke-width="1"`)+P('M47.200 14.500C58 14.500 68.500 23 68 40C64.500 31 58 24.500 47.800 22.500Z','#1d1719',`stroke="#141012" stroke-width="1"`)+L('M46.100 15.600Q45.600 19 45.200 23.500',1.200,'#f8f1e8'))
};
const person=id=>PIC[id]?svg(PIC[id]()):null;
const stone=(x,y,w,t,c)=>P(`M${x} ${y}L${x+1.500} ${y-t}L${x+w-1} ${y-t-1}L${x+w} ${y}Z`,c);
const role={
H:R('#f3c9bd')+L('M30 46V50C30 63 39 70 50 70C61 70 70 63 70 50V46',3.600)+L('M50 70V84M36 85H64',4.500)+`<rect x="37" y="12" width="26" height="48" rx="13" fill="#b9c2c9" ${S}/>`+`<path d="M37 40H63V47Q63 60 50 60Q37 60 37 47Z" fill="#c0392f" ${S}/>`+L('M43 22H57M42 28.500H58M42 35H58',2,'#6f7b84')+L('M50 14V40',1.600,'#6f7b84'),
E:R('#dfe6d2')+L('M14 86Q34 78 50 86T88 82',2.600,'#2b3a67')+P('M84 10C58 12 38 30 32 60L38 66C64 60 82 40 84 10Z','#fbf8f1')+L('M84 10C64 28 46 48 24 84',2.200)+L('M70 24L72 38M58 36L62 50M47 49L50 60M66 27L54 26M54 39L43 40',1.600,'#a79f92')+P('M30 70L34 73L22 87Z','#2b3a67'),
D:R('#f2dda6')+L('M60 60L82 82',11,K)+L('M60 60L82 82',6,'#8a4a2e')+E(43,43,25,25,'#b8862f')+E(43,43,19.500,19.500,'#d8eef0')+L('M32 40Q34 31 43 29.500',3.200,'#fff'),
R:R('#141d4a')+[[14,16,1.600],[30,10,1.200],[46,20,1],[88,44,1.500],[12,44,1.200],[92,12,1.300]].map(s=>C(s[0],s[1],s[2],'#fff3c4')).join('')+D_('M76 8L78.500 15.500L86 18L78.500 20.500L76 28L73.500 20.500L66 18L73.500 15.500Z','#ffe08a')+L('M48 60L34 92M48 60L48 92M48 60L64 92',6)+L('M48 60L34 92M48 60L48 92M48 60L64 92',2.600,'#b07a45')+G_('rotate(-30 48 54)',`<rect x="14" y="48" width="20" height="13" fill="#8a5a2b" ${S}/><rect x="32" y="45.500" width="24" height="18" fill="#c8963e" ${S}/><rect x="54" y="42.500" width="28" height="24" rx="2" fill="#e8bd5f" ${S}/><rect x="9" y="50" width="6" height="9" rx="2" fill="#5a3a1c" ${S}/>`),
O:R('#4b2f6b')+D_('M0 0H100V58H0Z','#7a4a86')+D_('M0 34Q50 14 100 34V62H0Z','#e0856a')+C(50,52,15,'#ffe3a1')+E(50,78,48,20,'#55703f')+E(50,79,32,10,'#6d8a4e','')+stone(29,64,8,16,'#8e8798')+stone(46,62,8,16,'#8e8798')+stone(63,64,8,16,'#8e8798')+P('M27 49L73 46L73.500 41L27 43Z','#a39cab')+stone(10,78,11,31,'#b5aebb')+stone(79,78,11,31,'#b5aebb')+stone(22,91,13,33,'#cfc9d2')+stone(65,91,13,33,'#cfc9d2')+P('M18 59L38 58L38 51L18.500 52Z','#e0dbe2')+P('M62 58L82 59L81.500 52L62 51Z','#e0dbe2')};
return {person,role:r=>svg(role[r]),ids:Object.keys(F)}})();
