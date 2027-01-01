const cz=(s,p)=>{if(!s.z)return s.voice+p/s.text.length*s.d;const m=[...s.text.matchAll(/[^.?!]+[.?!]+/g)];let i=m.findIndex(x=>p<x.index+x[0].length);if(i<0)i=m.length-1;const b=m[i].index+(m[i][0].length-m[i][0].trimStart().length),e=m[i].index+m[i][0].length,f=Math.max(0,(p-b)/(e-b));return s.voice+lerp(s.z[i][0],s.z[i][1],f)};
const c0=(s,p)=>s.voice+p/s.text.length*s.d;
const V6={wonen:['#fff4c7','<path fill="B" d="M8 23L24 9l16 14v17H8z"/><path stroke="K" d="M4 24L24 7l20 17" fill="none" stroke-width="4" stroke-linecap="round" stroke-linejoin="round"/><rect fill="Y" x="19.5" y="27" width="9" height="13"/>'],
onderwijs:['#e4eafc','<path fill="Y" d="M24 14C18 9 11 9 6 11v26c5-2 12-2 18 3z"/><path fill="B" d="M24 14c6-5 13-5 18-3v26c-5-2-12-2-18 3z"/>'],
zorg:['#fbe3e3','<path fill="R" d="M24 41C10 31 5 24 7 16c2-7 12-9 17-1 5-8 15-6 17 1 2 8-3 15-17 25z"/><path stroke="W" d="M24 19v12M18 25h12" stroke-width="4" stroke-linecap="round"/>'],
klimaat:['#e4eafc','<circle fill="Y" cx="30" cy="18" r="11"/><path fill="B" d="M14 40a9 9 0 0 1-1-17.9A11 11 0 0 1 33.5 25 7.6 7.6 0 0 1 34 40z"/><path fill="R" d="M25 27l-5 8h5l-2 7 7-10h-5l2-5z"/>'],
verkeer:['#fff4c7','<rect fill="B" x="9" y="7" width="30" height="29" rx="5"/><rect fill="W" x="13" y="11" width="22" height="11" rx="2"/><circle fill="Y" cx="15" cy="29" r="2.5"/><circle fill="Y" cx="33" cy="29" r="2.5"/><circle fill="K" cx="16" cy="38" r="4"/><circle fill="K" cx="32" cy="38" r="4"/>'],
natuur:['#fff4c7','<path fill="B" d="M10 38C10 20 22 10 40 8c-2 18-12 30-30 30z"/><path stroke="Y" d="M12 36L30 18" fill="none" stroke-width="3.5" stroke-linecap="round"/>'],
digitaal:['#e4eafc','<path stroke="K" d="M16 21v-5a8 8 0 0 1 16 0v5" fill="none" stroke-width="4"/><rect fill="B" x="10" y="20" width="28" height="21" rx="4"/><circle fill="Y" cx="24" cy="29" r="3.5"/><rect fill="Y" x="22.5" y="30" width="3" height="6" rx="1.5"/>'],
economie:['#fbe3e3','<rect fill="B" x="7" y="27" width="9" height="13" rx="2"/><rect fill="Y" x="19.5" y="19" width="9" height="21" rx="2"/><rect fill="R" x="32" y="10" width="9" height="30" rx="2"/>'],
anders:['#e4eafc','<path fill="Y" d="M15 7H33A9 9 0 0 1 42 16V25A9 9 0 0 1 33 34H23L13 42V34A9 9 0 0 1 6 25V16A9 9 0 0 1 15 7Z"/><path stroke="K" d="M24 13.5v14M17 20.5h14" stroke-width="4" stroke-linecap="round"/>']};
const CK={B:C.b,Y:C.y,R:C.r,K:C.k,W:'#fff'};
const thema=(n,x,y,s)=>`<g transform="translate(${x} ${y}) scale(${s}) translate(-24 -24)">${V6[n][1].replace(/"([BYRKW])"/g,(m,c)=>`"${CK[c]}"`)}</g>`;
const tegel=(n,x,y,w)=>R(x-w/2,y-w/2,w,w,w*.2,'#fff')+R(x-w*.36,y-w*.36,w*.72,w*.72,w*.16,V6[n][0])+thema(n,x,y,w*.0125);
const at=(t,a,x,y,i)=>scale(x,y,back(seg(t,a,a+.45)),i),op=(o,i)=>o<=.01?'':`<g opacity="${o}">${i}</g>`,mv=(x,y,i)=>`<g transform="translate(${x} ${y})">${i}</g>`;
const br=(t,a=0)=>Math.sin(t*2.6+a)*1.3,blk=(t,a=0)=>((t+a)%3.1)<.12;
const hopp=(t,a)=>{const p=(t-a)/.42;return p>0&&p<1?-Math.sin(p*Math.PI)*15:0};
const praat=(t,on,k=0)=>on>.5?.25+.75*Math.abs(Math.sin(t*10+k)):0;
function huis(x,y,s,wak){return mv(x,y,`<g transform="scale(${s})">`+R(-190,-520,380,520,26,'#fff')+'<path d="M-220 -500L0 -610L220 -500Z" fill="#e5322d" stroke="#e5322d" stroke-width="16" stroke-linejoin="round"/>'+R(-115,-450,230,190,18,C.y)+(wak||`<path d="M0-450v190M-115-355h230" stroke="${C.k}" stroke-width="8"/>`)+R(-115,-450,230,190,18,'none','stroke="#14203a" stroke-width="9"')+R(-40,-170,90,170,12,C.b)+`<circle cx="32" cy="-85" r="6" fill="${C.y}"/></g>`)}
function bol(x,y,r,t){let m='';for(let i=0;i<4;i++){const a=((t*.25+i/4)%1)*Math.PI,rx=Math.abs(Math.cos(a))*r;m+=`<ellipse cx="${x}" cy="${y}" rx="${rx}" ry="${r}" fill="none" stroke="#fff" stroke-width="${r*.045}" opacity=".85"/>`}
 return `<circle cx="${x}" cy="${y}" r="${r}" fill="${C.b}"/>`+m+`<path d="M${x-r} ${y}h${2*r}M${x-r*.86} ${y-r*.5}h${r*1.72}M${x-r*.86} ${y+r*.5}h${r*1.72}" stroke="#fff" stroke-width="${r*.045}" opacity=".85"/>`}
const spreek=(x,y,s=1)=>mv(x,y,`<g transform="scale(${s})">`+R(-62,-170,124,26,10,'#8b95ae')+'<path d="M-48-146H48L36 0H-36Z" fill="#a9b2c8"/>'+R(-52,-10,104,14,7,'#8b95ae')+'<path d="M10-170q0-34-16-46" stroke="#5d6784" stroke-width="6" fill="none" stroke-linecap="round"/><circle cx="-8" cy="-219" r="8" fill="#5d6784"/></g>');
const GR={c:'#8b95ae',e:'#fff'},GD={c:'#5d6784',e:'#fff'},LB={c:'#8fa6f0',e:C.k};
function bub(x,y,w,h,sw,col,side,inner=''){return ring(x,y,w,h,sw,col,1,side)+inner}
const strepen=(x,y,c=G,n=2)=>bar(x-58,y-18,116,c,12)+bar(x-58,y+6,n>1?76:0,c,12);
const txt=(x,y,s,c,z=76)=>`<text x="${x}" y="${y}" text-anchor="middle" font-size="${z}" font-weight="800" fill="${c}">${s}</text>`;
const staaf=(x,y,p=1)=>[[-34,24,C.b],[-9,42,C.y],[16,60,C.k]].map(([d,h,c],i)=>{const q=back(cl(p*2-i*.3));return R(x+d,y+27-h*q,17,h*q,4,c)}).join('');
// slot: ballonnen worden het logo
function slot(t,a){if(t<a)return'';const link=S(t,a+.45,a+1.05),m=S(t,a+1.2,a+1.95),y=165,w=lerp(236,220,m),h=lerp(116,121,m),s=lerp(22,41,m),cy=lerp(y,268,m)-Math.sin(link*Math.PI)*10,off=lerp(lerp(163,88,link),82.5,m),tl=1-S(t,a+1.05,a+1.35),B=back(seg(t,a,a+.4));
 const l=ring(640-off,cy,w,h,s,C.b,tl,-1),r=ring(640+off,cy,w,h,s,C.r,tl,1);let g=scale(640-off-80,cy+90,B,l)+scale(640+off+80,cy+90,B,r);
 if(link>.02&&off<w/2+s/2)g+=`<clipPath id="sl"><rect x="${640+off-w/2-s/2-2}" y="${cy-h/2-s}" width="${w+s-2*off+4}" height="${h/2+s}"/></clipPath><g clip-path="url(#sl)">${ring(640-off,cy,w,h,s,C.b,0,-1)}</g>`;
 const pop=1+.05*Math.sin(seg(t,a+1,a+1.35)*Math.PI),wm=S(t,a+1.9,a+2.3);
 return `<g transform="translate(640 ${cy}) rotate(${-20*m}) scale(${pop}) translate(-640 ${-cy})">${g}</g>`+op(wm,`<text x="640" y="${505+(1-wm)*18}" text-anchor="middle" font-size="84" letter-spacing="-2.5" fill="${C.k}"><tspan font-weight="300">Wiki</tspan><tspan font-weight="700">politics</tspan></text>`)}
const zak=(t,a)=>S(t,a+1.1,a+1.9)*560;
const FV=['k','b','r','y'];
const kleur=[{c:C.y,e:C.k},{c:C.r,e:'#fff'},{c:C.b,e:'#fff'},{c:C.k,e:'#fff'},{c:'#8fa6f0',e:C.k},{c:'#f58a86',e:C.k},{c:'#ffe88a',e:C.k}];
const mens=(i,x,y,s,o={})=>fig(FV[(i*7+i%3)%4],{x,y,s,f:kleur[(i*3+1)%7],...o});
function gebouw(x,y,s,vlag){let o='';for(let i=0;i<5;i++)o+=R(-150+i*66,-150,36,130,6,'#fff');return mv(x,y,`<g transform="scale(${s})">`+R(-190,-24,380,26,6,C.b)+R(-170,-170,340,24,6,C.b)+o+`<path d="M-190-176L0-262L190-176Z" fill="${C.b}" stroke="${C.b}" stroke-width="10" stroke-linejoin="round"/><circle cx="0" cy="-206" r="16" fill="${C.y}"/><path d="M0-262v-110" stroke="${C.k}" stroke-width="8" stroke-linecap="round"/><g transform="translate(0 ${lerp(60,0,vlag)})">`+op(vlag,`<path d="M4-372h74l-20 24 20 24H4z" fill="${C.r}"/>`)+'</g></g>')}
function lamp(x,y,s,t){let o='';if(t!=null)for(let i=0;i<7;i++){const a=(-180+i*30)*Math.PI/180,r1=32,r2=41+Math.sin(t*6+i*2)*3;o+=`<path d="M${Math.cos(a)*r1} ${-6+Math.sin(a)*r1}L${Math.cos(a)*r2} ${-6+Math.sin(a)*r2}" stroke="${C.y}" stroke-width="6" stroke-linecap="round"/>`}
 return `<g transform="translate(${x} ${y}) scale(${s})">${o}<path d="M-10 20C-10 11-22 8-22-6A22 22 0 1 1 22-6C22 8 10 11 10 20Z" fill="${C.y}" stroke="${C.k}" stroke-width="4" stroke-linejoin="round"/><path d="M-5 19V6L-9-3q4.500 6 9 0q4.500 6 9 0L5 6V19" fill="none" stroke="${C.k}" stroke-width="2.800" stroke-linecap="round" stroke-linejoin="round"/><path d="M-14-11a13 13 0 0 1 8-8" fill="none" stroke="#fff" stroke-width="4" stroke-linecap="round"/><rect x="-11" y="22" width="22" height="7" rx="3" fill="#8b95ae"/><rect x="-11" y="30.500" width="22" height="7" rx="3" fill="#5d6784"/><path d="M-6 39H6L3 44H-3Z" fill="${C.k}"/></g>`}
const tx0=(t,l,h)=>{const p=S(t,l+.1,h);return lerp(640,796,p)+Math.sin(p*9)*60*(1-p)};
const FILM={
home:[
(t,D,c)=>{const w=walker(t,.1,1.3,-120,270),a=c('Bij jou in de straat')-.1,b=c('ergens anders')-.1,pt=S(t,a-.2,a+.15),l=c('iets dat beter')-.1;
 let o=at(t,a,620,600,huis(620,612,.62))+at(t,b,990,600,bol(990,440,150,t));
 o+=op(1-S(t,a-.3,a),at(t,l,270,230,lamp(270,196,1.9,t)));
 return o+fig('y',{...w,bob:br(t),blink:blk(t),look:pt,talk:praat(t,t>.7&&t<D-.5?1:0),r:[lerp(17,34,pt),lerp(45,-22+4*Math.sin(t*4),pt)]})},
(t,D,c)=>{const p=c('En partijen')-.15,uit=S(t,p,p+.4),r0=c('ruzie');const ang=S(t,.6,.9)*(1-uit);let o='';
 const bs=[1.5,2.1,2.7,3.3].map(x=>x+r0-2.1),bump=bs.reduce((m,b)=>Math.max(m,t>=b?Math.exp(-(t-b)*7):0),0),y=165;
 if(uit<1){let gap=34;bs.forEach(b=>{const d=Math.abs(t-b);if(d<.3)gap=Math.min(gap,34*(1-Math.pow(1-d/.3,2)))});const A=back(seg(t,.7,1.1)),bx=640-129-gap,rx=640+129+gap,j=bump*5*Math.sin(t*60);
  o+=scale(bx-80,y+90,A,bub(bx,y+j,236-10*bump,116+10*bump,22,C.b,-1,txt(bx,y+27+j,'!',C.b)))+scale(rx+80,y+90,A,bub(rx,y-j,236-10*bump,116+10*bump,22,C.r,1,txt(rx,y+27-j,'!',C.r)));
  if(bump>.15&&A>.9)[-1,1].forEach(v=>[-28,0,28].forEach(a=>{const q=a*Math.PI/180,r1=84+20*(1-bump),r2=r1+24*bump;o+=`<path d="M${640+Math.sin(q)*r1} ${y-v*Math.cos(q)*r1}L${640+Math.sin(q)*r2} ${y-v*Math.cos(q)*r2}" stroke="${C.k}" stroke-width="6" stroke-linecap="round"/>`}));
  o+=fig('k',{x:172,dash:1,mouth:lerp(1,-.4,ang),look:1,bob:br(t)});
  o+=fig('b',{x:430,look:1,brow:ang>.3?1:0,talk:praat(t,ang),lean:5*ang-13*bump,bob:br(t,2),r:[lerp(17,34,ang),lerp(45,-6+8*Math.sin(t*9),ang)]})+fig('r',{x:850,look:-1,brow:ang>.3?1:0,talk:praat(t,ang,1.4),lean:-5*ang+13*bump,bob:br(t,1),l:[lerp(-17,-34,ang),lerp(45,-6+8*Math.sin(t*9+1),ang)]});
  o=mv(0,uit*500,o)}
 if(t>p+.2){const q=out(seg(t,p+.25,p+.9)),d=t-p-1,du=d>0?Math.abs(Math.sin(d*3.6)):0,lx=lerp(-200,520,q)-26*du,rx=lerp(1480,760,q)+26*du,hit=d>0&&du<.25?1:0;
  o+=fig('b',{f:GD,x:lx-120,look:1,brow:1,talk:praat(t,1),lean:3+6*(1-du),r:[36,2]})+fig('y',{f:GR,x:rx+120,look:-1,brow:1,talk:praat(t,1,2),lean:-3-6*(1-du),l:[-36,2]})+spreek(lx,614,1.25)+spreek(rx,614,1.25);
  const st=c('stemmen')-.8;for(let i=0;i<7;i++){const a=st-.2+i*.13,k=seg(t,a,a+1.6);if(k>0)o+=`<g transform="translate(${420+i*74+Math.sin(t*3+i)*16} ${lerp(-60,250+(i%3)*50,out(k))}) rotate(${Math.sin(t*2.4+i*2)*16})">`+R(-24,-30,48,60,6,'#fff','stroke="#14203a" stroke-width="5"')+`<path d="M-11 0l8 9 15-18" fill="none" stroke="${C.b}" stroke-width="7" stroke-linecap="round" stroke-linejoin="round"/></g>`}}
 return o},
(t,D,c)=>{const z=.15,pr=c('laat ze rustig')-.1,w=c('Op Wikipolitics')-.1,f=c('Met feiten')-.1,g=c('goede vragen')-.1,l=c('door naar')-.1;
 const fr=S(t,w,w+.5);let o=op(fr,mv(0,(1-fr)*30,R(28,24,1224,640,34,'#b9c6f2')+R(28,14,1224,640,34,'#fff')+R(44,78,1192,560,24,'#e4eafc')+logo(86,47,.62)+[0,1,2].map(i=>bar(1030+i*66,42,48)).join('')));
 const X=[172,430,850,1108],ks=['k','b','r','y'],up=S(t,l,l+.4),ear=S(t,l,l+.4),q=S(t,g,g+.4)*(1-S(t,l,l+.3)),fa=S(t,f,f+.4);
 ks.forEach((k,i)=>{const wk=walker(t,z+i*.12,z+1.1+i*.12,i<2?-160-i*60:1440+i*60,X[i]);const pk=t>pr&&t<w?praat(t,Math.sin(t*2.2+i*1.9)>.2?1:0,i):0;
  o+=fig(k,{...wk,bob:br(t,i),blink:blk(t,i*.4),dash:k=='k',look:i<2?1:-1,talk:pk,up:i==1||i==2?up*.6:0,
   ...(k=='k'?{tilt:7*ear,r:[lerp(17,8,ear),lerp(45,-46,ear),-1],rFront:ear>.05}:k=='b'?{r:[lerp(17,30,fa),lerp(45,6,fa),-1],lens:fa>.4}:k=='r'?{query:q>.5,tilt:-6*q,r:[lerp(17,5,q),lerp(45,-38,q),-1],rFront:q>.05}:{})})});
 if(t>pr&&t<w+.2)[[172,215],[430,215],[850,195],[1108,205]].forEach(([x,y],i)=>{const a=back(seg(t,pr+i*.22,pr+.4+i*.22))*(1-S(t,w-.1,w+.2));o+=scale(x,y+40,a,bub(x+(i<2?14:-14),y-20,120,64,12,[C.k,C.b,C.r,C.y][i],i<2?-1:1,[0,1,2].map(j=>`<circle cx="${x+(i<2?14:-14)-22+j*22}" cy="${y-20+Math.sin(t*6+j)*3}" r="6" fill="${C.k}"/>`).join('')))});
 const lk=S(t,l+.5,l+1.2),y=178,off=lerp(163,88,lk),ic=1-S(t,l+.2,l+.5),W=236,H=112;
 const B1=back(seg(t,f,f+.4)),B2=back(seg(t,g,g+.4));
 o+=scale(640-off-80,y+90,B1,ring(640-off,y,W,H,22,C.b,1,-1)+op(ic,staaf(640-off,y,seg(t,f+.2,f+.8))))+scale(640+off+80,y+90,B2,ring(640+off,y,W,H,22,C.r,1,1)+op(ic,txt(640+off,y+27,'?',C.r)));
 if(lk>.02&&off<129)o+=`<clipPath id="h3"><rect x="${640+off-131}" y="${y-80}" width="${262-2*off}" height="80"/></clipPath><g clip-path="url(#h3)">${ring(640-off,y,W,H,22,C.b,0,-1)}</g>`;
 return o},
(t,D,c)=>{const q=0;let o='';const ns=['wonen','onderwijs','zorg','klimaat','verkeer','natuur','digitaal','anders'],tap=D-.85;
  ns.forEach((n,i)=>{const x=480+(i%4)*200,y=170+Math.floor(i/4)*200,sel=i==3?Math.sin(seg(t,tap,tap+.3)*Math.PI)*.12:0;o+=at(t,.1+i*.08,x,y,scale(x,y,1-sel,(i==3&&t>tap+.1?R(x-92,y-92,184,184,38,C.y):'')+tegel(n,x,y,166)))});
  const w=walker(t,0,.8,-140,190),pt=S(t,tap-.6,tap-.1);return o+fig('y',{...w,bob:br(t),blink:blk(t),look:1,up:.6,talk:praat(t,t>.4&&t<D-.6?1:0),r:[lerp(17,34,pt),lerp(45,-34,pt)]})
  +op(S(t,tap-.4,tap-.1),cursor(lerp(1180,1092,S(t,tap-.4,tap)),lerp(300,184,S(t,tap-.4,tap))))},
(t,D,c)=>{const g=c('Geen probleem')-.1,q=c('Stel gewoon')-.05,h=c('Dat helpt')-.1,n=walker(t,.1,1.1,1420,1180),sh=S(t,g,g+.6);let o='';
 const nx=lerp(1180,640,S(t,g+.2,g+1)),wa=S(t,g+.2,g+.35)*(1-S(t,g+.8,g+1)),onz=1-S(t,g,g+.4),vr=S(t,q,q+.3),nod=S(t,h,h+.2);
 [['k',172,150],['b',400,392],['r',650,905],['y',900,1125]].forEach(([k,x0,x1],i)=>{const x=lerp(x0,x1,sh),wn=sh*(1-vr);o+=fig(k,{x,walk:x/17,wa:Math.sin(sh*Math.PI),dir:1,bob:br(t,i)+hopp(t,h+.15+i*.1),dash:k=='k',blink:blk(t,i*.5),look:t<g+.8?1:(x1<640?1:-1),...(k=='y'?{l:[lerp(-17,-30,wn),lerp(45,-34,wn)]}:{})});
  o+=at(t,h+.1+i*.12,x,280,lamp(x,k=='r'?232:252,1.05,t))});
 o+=op(onz*S(t,1.1,1.4),[0,1,2].map(i=>`<circle cx="${1146+i*34}" cy="${300+Math.sin(t*5+i)*4}" r="8" fill="${C.k}"/>`).join(''));
 o+=fig('y',{f:LB,...(t<g+.2?n:{x:nx,walk:nx/17,wa,dir:-1}),s:1.72,bob:br(t,3)+hopp(t,q+.05)*1.3,look:-1+vr,mouth:lerp(1,-.3,onz),query:onz>.5,talk:t>q&&t<h?praat(t,1):0,...(onz>.05?{r:[lerp(17,6,onz),lerp(45,-30,onz),-1],rFront:true}:{l:[lerp(-17,-26,vr),lerp(45,-46+4*Math.sin(t*9),vr)]})});
 const qb=back(seg(t,q+.05,q+.45));return o+scale(652,300,qb,bub(730,178,200,116,22,'#8fa6f0',-1,txt(730,207,'?',C.k,80)))},
(t,D,c,e)=>{const s=c('en het samen eens')-.1,p=c('hoe groter')-.2,v=c('iets mee doet')-.3,a=e+.05;let m='',vk='';const P=[];for(let r=0;r<3;r++)for(let i=0;i<7;i++)P.push([90+i*98+(r%2)*48,470+r*72,.62+r*.13,r*7+i]);
  P.forEach(([x,y,s0,i])=>{const b=.1+((i*11)%21)*.1,k=seg(t,b,b+.5),ja=s+.1+((i*8)%21)*.085;if(k>0)m+=fig(FV[(i*7+i%3)%4],{x,y:y+lerp(260,0,back(k)),s:s0,f:kleur[(i*3+1)%7],look:S(t,p,p+.4),bob:br(t*1.4,i)+hopp(t,ja),talk:praat(t,t<s&&Math.sin(t*2+i*2)>.3?1:0,i),dash:i%5==2});
   const r=15*s0/.75,hy=y-(196+(i%2)*4)*s0;if(t>ja)m+=at(t,ja,x,hy,`<circle cx="${x}" cy="${hy}" r="${r}" fill="#1f9d57" stroke="#fff" stroke-width="4"/><path d="M${x-r*.42} ${hy}l${r*.32} ${r*.36} ${r*.6}-${r*.66}" stroke="#fff" stroke-width="4" fill="none" stroke-linecap="round" stroke-linejoin="round"/>`)});
  return mv(0,zak(t,a),at(t,p,1020,600,gebouw(1020,612,1.05,S(t,v,v+.5)))+m)+slot(t,a)}
],
over:[
(t,D,c)=>{const d=c('Dus waarom')-.1,w=S(t,d,d+.4);let o=mv(0,0,fig('b',{f:GD,x:900,look:-1,talk:praat(t,t<d+.6?1:0),l:[-34,-8+8*Math.sin(t*7)*(1-w)],bob:br(t)}))+spreek(790,614,1.35);
 const y=walker(t,.1,1.2,-140,470);
 [['b',60,.15],['r',215,.3],['k',330,.0]].slice(0,2).forEach(([k,x,q],i)=>{const v=walker(t,d+.5+q,d+1.7+q,-160-i*40,[110,290][i]);o+=fig(k,{...v,look:1,bob:br(t,i)})});
 return o+fig('y',{...y,look:lerp(1,-1,w*(1-S(t,d+1.6,d+1.9))),bob:br(t,1),blink:blk(t),talk:praat(t,t>d&&t<D-.5?1:0),l:[lerp(-17,-32,w),lerp(45,-30+14*Math.sin(t*8),w)]})},
(t,D,c)=>{const b=c('in een burgerberaad')-.3,a=c('geeft dan')-.1,l=c('Maar meestal')-.1,h=c('ingeloot');let ach='',vo='';
 const N=8,hoog=[161,161,161,156,156,156,184,184],kl=[0,2,1,0,5,3,4,1],P=[...Array(N).keys()].map(i=>{const q=(i+.5)/N*2*Math.PI,sn=Math.sin(q);return{x:640+Math.cos(q)*430*(sn>0?1.14:.95),y:450+Math.sign(sn)*(50+110*Math.abs(sn)),sn}}),SP=[5,2,7,3,1,4,0,6],t0=1.75,du=1.2,nu=Math.floor((t-t0)/du),wie=t>=t0&&t<l-.1?(t>a-.5?[4,7,5][nu%3]:SP[nu%8]):-1;let bel='';
 for(let i=0;i<N;i++){const {x,y,sn}=P[i],s=.95+(y-300)*.0016,k=back(seg(t,.15+i*.13,.6+i*.13)),win=i==6;if(k<=0)continue;
  const ach2=i==1||i==2,ik=wie==i||!!(window.POSTER&&POSTER.includes(i)),bij=t<l?S(t,1.3,1.7):1-S(t,l,l+.3),vs=wie>=0?P[wie]:{x:640,y:380},bl=t>l?(tx0(t,l,h)-x)/300:(vs.x-x)/240,kijk=ik||wie<0&&t<l?(640-x)/300:bl;
  const g=window.POSTER&&ik?1:ik?S(t,t0+nu*du,t0+nu*du+.25)*(1-S(t,t0+nu*du+du-.25,t0+nu*du+du)):0,bi=x<640?1:-1,A=[lerp(17,32,g)*bi,lerp(45,-10+9*Math.sin(t*9),g)],knik=!ik&&wie>=0?Math.sin(t*6+i*1.7)*2.2:0;
  const f=fig(FV[(i*7+i%3)%4],{x,y:y+hopp(t,h+.1)*(win?2.2:0)*2,s:s*Math.max(.05,k),f:kleur[kl[i]],back:ach2,look:cl(kijk,i>5?-.9:-1.9,i>5?.9:1.9),bob:br(t,i),blink:blk(t,i*.37),talk:ik?praat(t,1,i):0,dash:i%4==3,up:t>l?.7:(sn>0?.7:(vs.y>y+40?-.6:0)),tilt:(ach2?(t>l?S(t,l,l+.3)*6*bi:cl((vs.x-x)/90,-7,7)):0)+knik,...(win&&t>h?{l:[-20,-46],r:[20,-46]}:bi>0?{r:A}:{l:A})});
  if(ik){const sd=-bi,zij=i==0||i==3,w=104,hh=54,cx=x-sd*(zij?104:w*.44),cy=y-hoog[i]*s+(zij?6:-50);bel+=scale(x,cy+45,g,R(cx-w/2,cy-hh/2,w,hh,hh/2,'#fff'));bel+=scale(x,cy+45,g,bub(cx,cy,w,hh,11,kleur[kl[i]].c,sd,[0,1,2].map(j=>`<circle cx="${cx-19+j*19}" cy="${cy+Math.sin(t*7+j)*2.5}" r="5.5" fill="${C.k}"/>`).join('')))}
  if(sn<.1)ach+=f;else vo+=f}
 let o='<ellipse cx="640" cy="520" rx="690" ry="260" fill="#fff"/>'+ach+at(t,b,640,440,`<ellipse cx="640" cy="464" rx="250" ry="66" fill="#b9c6f2"/><ellipse cx="640" cy="448" rx="250" ry="66" fill="#dbe3fb"/>`);
 const pa=back(seg(t,a,a+.5)),wg=S(t,l,l+.4),py=lerp(430,330,S(t,a+.2,a+.9));o+=op(1-wg,scale(640,py,pa,R(560,py-80,160,150,16,'#fff','stroke="#14203a" stroke-width="7"')+bar(584,py-52,110,C.k,12)+bar(584,py-26,90)+bar(584,py-4,104)+`<circle cx="700" cy="${py+58}" r="26" fill="${C.b}"/><path d="M688 ${py+58}l9 9 16-18" stroke="#fff" stroke-width="7" fill="none" stroke-linecap="round" stroke-linejoin="round"/>`));
 o+=vo+bel;if(t>l){const p=S(t,l+.1,h),q=6.5/N*2*Math.PI,tx=796,ty=88;const x=lerp(640,tx,p)+Math.sin(p*9)*60*(1-p),y=lerp(-50,ty,p);o+=`<g transform="translate(${x} ${y}) rotate(${Math.sin(p*11)*24*(1-p*.7)})">`+R(-44,-26,88,52,10,C.y,'stroke="#14203a" stroke-width="6"')+`<path d="M18-23v46" stroke="${C.k}" stroke-width="4" stroke-dasharray="5 6"/><path d="M-12-13l4 8 9 1-6 6 1 9-8-4-8 4 1-9-6-6 9-1z" fill="${C.k}"/></g>`}
 return o},
(t,D,c)=>{const w=c('Dan doe je')-.3,s=c('En schrijft')-.15,uit=S(t,s,s+.45);let o='';
 if(uit<1){const N=16,rot=t*7;let m='';for(let i=0;i<N;i++){const a=(i/N*360+rot),k=back(seg(t,.2+((i*7)%N)*.24,.65+((i*7)%N)*.24));if(k>0)m+=`<g transform="rotate(${a} 640 372)">`+fig(FV[(i*7+i%3)%4],{x:640,y:180,s:.68*k,ns:1,f:kleur[(i*3+1)%7],bob:br(t*1.3,i),blink:blk(t,i*.3),dash:i%5==3,...(t>w?{l:[-20,-40+8*Math.sin(t*7+i)],r:[20,-40+8*Math.sin(t*7+i+1)]}:{})})+'</g>'}
  o+=op(1-uit,m+bol(640,372,200,t*.8))}
 if(t>s+.2){const q=s+.3,A=op(S(t,q,q+.35),fig('r',{x:210,look:1,bob:br(t),talk:praat(t,t<q+1.4?1:0)})+fig('b',{x:1070,look:-1,bob:br(t,2),up:.2,mouth:1}));o+=A;
  const p=S(t,q+1.1,q+2.5),x=lerp(330,950,p),y=250-Math.sin(p*Math.PI)*70,m=S(p,.42,.58),fl=Math.abs(Math.cos(m*Math.PI)),B=back(seg(t,q+.2,q+.6)),na=p>.5;
  const col=na?C.b:C.r,sh=na?[0,1,2,3].map(i=>`<circle cx="${x-48+i*32}" cy="${y}" r="11" fill="${C.k}"/>`).join(''):[0,1,2,3].map(i=>`<path d="M${x-60+i*32} ${y+13}l12-26 12 26z" fill="${C.k}"/>`).join('');
  o+=at(t,q+.7,640,330,`<circle cx="640" cy="330" r="62" fill="#fff"/><g transform="rotate(${t*90} 640 330)"><path d="M640 292a38 38 0 0 1 36 26M640 368a38 38 0 0 1-36-26" stroke="${C.y}" stroke-width="13" fill="none" stroke-linecap="round"/><path d="M684 304l-4 24-22-10zM596 356l4-24 22 10z" fill="${C.y}"/></g>`);
  o+=`<g transform="translate(${x} ${y}) scale(${Math.max(.04,fl)*B} ${B}) translate(${-x} ${-y})">${bub(x,y,230,112,20,col,na?1:-1,sh)}</g>`}
 return o},
(t,D,c)=>{const ks=['k','b','y','r'],X=[250,510,770,1030],i1=c('bij een partij')+.1,i2=c('een overheid')-.05,i3=c('een bedrijf')-.05,z=S(t,.3,1.3);let o=mv(0,z*560,spreek(640,614,1.35));
 ks.forEach((k,i)=>{o+=fig(k,{x:X[i],y:lerp(1000,612,back(seg(t,.35+i*.1,.95+i*.1))),dash:k=='k',look:0,up:S(t,i1-.4,i1),bob:br(t,i),blink:blk(t,i*.4)})});
 const kr=(a,x)=>{const p=S(t,a+.45,a+.75);return p>0?`<path d="M${x-62} 112l${124*p} ${124*p}" stroke="#fff" stroke-width="30" stroke-linecap="round"/><path d="M${x-62} 112l${124*p} ${124*p}" stroke="${C.r}" stroke-width="15" stroke-linecap="round"/>`:''};
 const vak=(a,x,i)=>at(t,a,x,174,R(x-88,86,176,176,36,'#fff')+i)+kr(a,x);
 o+=vak(i1,400,`<path d="M352 232V118" stroke="${C.k}" stroke-width="9" stroke-linecap="round"/><path d="M358 120h88l-22 32 22 32h-88z" fill="#8b95ae"/>`);
 o+=vak(i2,640,gebouw(640,240,.38,0).replace(new RegExp(C.b,'g'),'#8b95ae').replace(/fill="#fff"/g,'fill="#c5ccdb"'));
 o+=vak(i3,880,R(832,122,60,118,6,'#8b95ae')+R(890,160,44,80,6,'#5d6784')+[0,1,2].map(j=>R(844,136+j*28,14,14,3,'#fff')+R(866,136+j*28,14,14,3,'#fff')).join('')+[0,1].map(j=>R(902,174+j*26,20,12,3,'#fff')).join(''));
 return o},
(t,D,c,e)=>{const s=c('Als je maar')-.15,h=c('Help je')-.1,a=e+.05,ear=S(t,s,s+.4)*(1-S(t,h-.2,h+.1));let o='';
 const no=1-S(t,s-.1,s+.2);
 o+=fig('k',{x:172,dash:1,look:1,bob:br(t,3)+hopp(t,h+.3)})+fig('b',{x:430,look:1,bob:br(t)+hopp(t,h+.2),blink:blk(t),talk:praat(t,t>.4&&t<s-.2||t>s+.2&&t<h-.3?1:0),r:[lerp(24,34,ear),lerp(38,2+6*Math.sin(t*6),ear)]})
 +fig('r',{x:850,look:-1,bob:br(t,2)+hopp(t,h+.25),blink:blk(t,1),talk:praat(t,t>.4&&t<s-.2?1:0,2),tilt:7*ear,r:[lerp(17,7,ear),lerp(45,-40,ear),-1],rFront:ear>.05})+fig('y',{x:1108,look:-1,bob:br(t,1)+hopp(t,h+.35),l:[lerp(-17,-30,S(t,h,h+.3)),lerp(45,-34+10*Math.sin(t*8),S(t,h,h+.3))]});
 const y=165;
 o+=op(no,at(t,.35,400,250,bub(490,y,220,112,20,C.b,-1,thema('klimaat',490,y,1.75)))+at(t,.75,880,250,bub(790,y,220,112,20,C.r,1,thema('verkeer',790,y,1.75))));
 const p=S(t,s+1.1,s+2),w2=1-S(t,h-.3,h);
 o+=op(w2,at(t,s+.1,400,250,bub(490,y,236,116,22,C.b,-1,strepen(490,y+4,C.k))));
 if(p>0)o+=op(w2,mv(0,0,`<g opacity="${p}">`+at(t,s+1.3,840,250,bub(790,y,236,116,22,C.r,1,lamp(790,y-7,1.02)))+'</g>'));
 return mv(0,zak(t,a),o)+slot(t,a)}
],
vraag:[
(t,D,c)=>{const g=c('leeg stuk')-.2,h=c('De een wil')-.05,p=c('de ander een park')-.05,q=c('Wat doe je')-.1,w1=walker(t,.1,1.3,-140,210),w2=walker(t,.3,1.5,1420,1070),G=S(t,g,g+.5),a1=S(t,h,h+.3),a2=S(t,p,p+.3);
 let o=op(G,lap(640,560,lerp(150,250,out(seg(t,g,g+.6))),'#f3f5fb',`stroke="#8b95ae" stroke-width="6" stroke-dasharray="4 18" stroke-dashoffset="${-t*14}" stroke-linecap="round"`));
 o+=at(t,h,250,300,bub(330,170,270,170,20,C.b,-1,woning(285,215,.85,C.r)+woning(378,215,.85,C.b)))+at(t,p,1030,300,bub(950,170,270,170,20,C.r,1,boom(905,218,.95)+boom(990,218,.95)));
 o+=at(t,q,640,585,txt(640,588,'?',C.b,100));
 return o+fig('b',{...w1,look:1,bob:br(t),blink:blk(t),talk:praat(t,t>h&&t<p?1:0),up:t>g&&t<h?-.6:0,r:[lerp(17,34,a1),lerp(45,-4+5*Math.sin(t*6),a1)]})+fig('r',{...w2,look:-1,bob:br(t,2),blink:blk(t,1),talk:praat(t,t>p&&t<q?1:0),up:t>g&&t<h?-.6:0,l:[lerp(-17,-34,a2),lerp(45,-4+5*Math.sin(t*6),a2)]})},
(t,D,c)=>{const f=.4,d=c('Daarna praten')-.1,i=c('eerste ideeën')-.3,b=c('Bijvoorbeeld')-.1,X=350,Y=40;
 const p1=S(t,d,d+.45),p2=S(t,i,i+.45),kx=lerp(lerp(366,618,p1),964,p2),kw=lerp(lerp(252,346,p1),260,p2);
 const zo=S(t,b,b+.7),z=1+zo*1.25,cx=lerp(640,1094,zo),cy=lerp(360,395,zo);
 const e1=back(seg(t,.05,.5));let o=scale(795,340,e1,paginaA(X,Y,0,{f:seg(t,f,f+1.6),d:seg(t,d+.1,d+1.5),i:seg(t,i+.1,i+1.1),h:(t-c('de helft huizen')+.7)*1.6,g:(t-c('de helft groen')+.3)*1.6,t}));
 o+=op(S(t,f+.2,f+.5)*(1-S(t,b-.1,b+.2)),geel(kx,272,kw,372));
 const w=walker(t,0,.9,-140,180),l=1-S(t,d,d+.3);
 return `<g transform="translate(640 360) scale(${z}) translate(${-cx} ${-cy})">${o}</g>`+mv(-zo*420,0,fig('b',{...w,look:1,bob:br(t),blink:blk(t),talk:t>d&&t<i?praat(t,1):0,r:[lerp(17,30,l),lerp(45,6,l),-1],lens:l>.4}))},
(t,D,c)=>{const h=c('hoger bouwt')-.35,g=c('blijft er ook')-.05,w=seg(t,h,h+1.5),n=t>g?(t-g)*1.5:0,ok=S(t,g+1.1,g+1.6),bl=S(t,g+.9,g+1.2);
 let o=frame(250,40,780,440)+fasenA(310,100,660,S(t,.2,.7))+R(290,155,700,300,22,'#fff')+beter(640,370,1.12,w,n)+steun(470,428,340,2);
 o+=`<clipPath id="st"><rect x="${470+232}" y="420" width="${115*ok}" height="30"/></clipPath><g clip-path="url(#st)">${steun(470,428,340,3)}</g>`;
 const tk=S(t,h-.6,h-.3)*(1-S(t,h+1.6,h+1.9));
 o+=op(tk,at(t,h-.6,130,300,lamp(130,250,1.25,t)));
 return o+fig('b',{x:130,look:1,bob:br(t)+hopp(t,g+1.3),blink:blk(t),talk:praat(t,t>h-.4&&t<g?1:0),r:[lerp(34,30,bl),lerp(-14+5*Math.sin(t*5),-46,bl)]})+fig('r',{x:1150,look:-1,bob:br(t,2)+hopp(t,g+1.4),blink:blk(t,1),query:t<h,talk:praat(t,t>g&&t<D-.6?1:0),...(t<h+.3?{tilt:-6*(1-S(t,h,h+.3)),r:[lerp(5,17,S(t,h,h+.3)),lerp(-38,45,S(t,h,h+.3)),-1],rFront:true}:{l:[lerp(-17,-30,bl),lerp(45,-46,bl)]})})},
(t,D,c)=>{const v=c('gaan we stemmen')-.2,g=c('goede bijdragen')-.6,n=c('De gemeente')-.1,vl=c('dus we volgen'),na=S(t,n,n+.35);let o='<g transform="translate(0 -14)">'+frame(250,30,780,250)+fasenA(300,86,680,1+S(t,.15,.6)+S(t,n+.1,n+.5)+S(t,vl,vl+.4))+R(290,140,700,122,22,'#fff');
 const kl=t>v+.55,vk=(x,cc,p,sel)=>`<circle cx="${x}" cy="201" r="42" fill="${sel?cc:'#fff'}" stroke="${cc}" stroke-width="7"/><path d="${p}" transform="translate(${x} 201)" fill="none" stroke="${sel?'#fff':cc}" stroke-width="9" stroke-linecap="round" stroke-linejoin="round"/>`;
 const pr=1-.12*Math.sin(seg(t,v+.45,v+.75)*Math.PI);
 o+=op(1-na,scale(460,201,pr,vk(460,C.b,'M-17 1l11 12 23-25',kl))+vk(640,C.r,'M-13-13l26 26M13-13l-26 26')+vk(820,C.k,'M-15 0h30')+op(S(t,v-.25,v-.05),cursor(lerp(930,484,S(t,v-.2,v+.45)),lerp(250,216,S(t,v-.2,v+.45)))));
 o+=op(na,(()=>{const q=n+.9;let u=`<path d="M340 201H${lerp(340,900,S(t,q-.4,q)*.45+S(t,vl,vl+.8)*.55)}" stroke="${C.b}" stroke-width="8" stroke-linecap="round" stroke-dasharray="1 18"/>`;u+=at(t,q-.4,370,201,R(318,154,104,94,16,'#eef2fd')+flat(347,238,.34,C.b,4)+boom(388,238,.52));u+=at(t,q+.1,640,201,`<circle cx="640" cy="201" r="50" fill="#fff"/>`+gebouw(640,238,.26,1).replace(/fill="#fff"/g,'fill="#8fa6f0"'));u+=at(t,vl+.3,910,201,`<circle cx="910" cy="201" r="42" fill="${C.y}"/>`+icon(4,910,201,1.7,C.k));return u})())+'</g>';
 const med=(x,y,a)=>at(t,a,x,y,`<circle cx="${x}" cy="${y}" r="17" fill="#1f9d57" stroke="#fff" stroke-width="5"/><path d="M${x-7} ${y}l5 6 10-11" stroke="#fff" stroke-width="5" fill="none" stroke-linecap="round" stroke-linejoin="round"/>`);
 [['b',200,1],['k',480,1],['y',780,-1],['r',1050,-1]].forEach(([k,x,s],i)=>{const h=S(t,v+.2+i*.1,v+.5+i*.1)*(1-S(t,g-.1,g+.2)),A=[lerp(17,17,h)*s,lerp(45,-48+3*Math.sin(t*6+i),h)];
  const f=F[k];o+=fig(k,{x,up:1,dash:k=='k',bob:br(t,i),blink:blk(t,i*.4),look:s*.4,...(s>0?{r:A}:{l:A})});[0,1,2].forEach(j=>o+=med(x-38+j*38,612+(f.sy+18)*1.72,g+i*.08+j*.16))});
 return o},
(t,D,c,e)=>{const h=c('maar het kan')-.1,k=c('Kijk maar')-.1,z=c('begin zelf')-.1,a=e+.05,g=S(t,h,h+.7);let o='';
 const b2=mv(0,0,bol(640,330,lerp(60,190,g),t));
 let kaart='';const N=['klimaat','wonen','onderwijs','natuur','verkeer','zorg','digitaal','economie'];
 N.forEach((n,i)=>{const q=i/8*2*Math.PI-1.2+t*.12,x=640+Math.cos(q)*400,y=300+Math.sin(q)*195;kaart+=at(t,h+.6+i*.16,x,y,R(x-74,y-46,148,92,18,'#fff')+R(x-62,y-32,52,64,12,V6[n][0])+thema(n,x-36,y,.95)+bar(x+2,y-18,58,C.k,10)+bar(x+2,y+2,46)+bar(x+2,y+18,54))});
 const wg=1-S(t,a-.1,a+.25);
 o+=op(1-S(t,h,h+.35),scale(640,300,1-g*.6,R(380,110,520,310,30,'#fff')+beter(640,335,.92)+steun(470,386,340,3)));
 o+=op(S(t,h,h+.3)*wg,b2+kaart);
 o+=op(wg,at(t,z,640,330,`<circle cx="640" cy="330" r="66" fill="${C.y}" stroke="#fff" stroke-width="12"/><path d="M640 300v60M610 330h60" stroke="${C.k}" stroke-width="13" stroke-linecap="round"/>`));
 const fs=[['b',430,-1],['r',850,1]];const w1=walker(t,.1,.9,-140,120),w2=walker(t,.1,.9,1420,1160);
 const ko=S(t,a-.3,a+.2);
 o+=fig('y',{...w1,look:1,up:.5,bob:br(t),blink:blk(t),talk:praat(t,t>.4&&t<e?1:0),r:[lerp(17,32,S(t,k,k+.3)*(1-ko)),lerp(45,-34+12*Math.sin(t*7),S(t,k,k+.3)*(1-ko))]})+fig('k',{...w2,dash:1,look:-1,up:.5,bob:br(t,2)});
 o+=fig('b',{x:430,y:lerp(1250,612,back(seg(t,a-.45,a+.05))),look:1,up:.8,bob:br(t,1)})+fig('r',{x:850,y:lerp(1250,612,back(seg(t,a-.4,a+.1))),look:-1,up:.8,bob:br(t,3)});
 return mv(0,zak(t,a),o)+slot(t,a)}
]};
function plein(t,q,sl){const kick=t*1.15%1,k=Math.sin(seg(kick,0,.22)*Math.PI),bx=lerp(850,985,kick<.5?out(kick*2):1-S(kick,.5,1)),by=592-Math.abs(Math.sin(kick*Math.PI))*150;
 let w=`<clipPath id="r"><rect x="-115" y="-450" width="230" height="190"/></clipPath><g clip-path="url(#r)">`+fig('b',{x:0,y:-75,s:2.05,ns:1,mouth:-1,look:.8,blink:blk(t),dash:t>sl&&t<sl+.5,bob:0})+'</g>';
 let o=R(0,-10,1280,740,0,'#c9d4f6')+[[640,80],[760,190],[930,70],[1010,210],[1220,230],[560,200]].map(([x,y],i)=>`<circle cx="${x}" cy="${y}" r="${4+Math.sin(t*2+i*2)*1.2}" fill="#fff"/>`).join('')+`<path transform="translate(1130 110) scale(2)" d="M6-22A22 22 0 1 0 22 8 18 18 0 0 1 6-22z" fill="${C.y}"/>`+huis(280,640,1,w);
 o+='<ellipse cx="640" cy="720" rx="900" ry="150" fill="#fff"/>'+R(1040,560,170,16,8,C.k)+R(1040,522,170,16,8,C.k)+'<path d="M1062 530v84M1188 530v84" stroke="#14203a" stroke-width="10" stroke-linecap="round"/>';
 const rr=fig('r',{x:760,look:1,lean:-6*k,bob:br(t)-4*k,blink:blk(t,1),l:[lerp(-17,-34,.6+.4*k),lerp(45,4,.5+.5*k)],r:[lerp(17,34,.6+.4*k),lerp(45,8,.5+.5*k)]}).replace(/L13 0h9/,`L${13+24*k} ${-20*k}l9 ${-5*k}`);
 o+=rr+`<g transform="translate(${bx} ${by})"><g transform="rotate(${bx*3})">${bal(0,0,1)}</g></g>`;
 const Q=back(seg(t,q-.1,q+.35));if(Q>0)o+=scale(930,330,Q,`<circle cx="930" cy="225" r="92" fill="${C.y}"/>`+txt(930,273,'?',C.k,136));
 return o}
function fasenA(x,y,w,n){const lo=Math.floor(n+1e-6),fr=n-lo;if(fr<.01)return fasen(x,y,w,lo);return op(1-fr,fasen(x,y,w,lo))+op(fr,fasen(x,y,w,lo+1))}
function paginaA(X,Y,n,p){let o=frame(X,Y,890,600)+`<clipPath id="q"><rect x="${X}" y="${Y}" width="890" height="600" rx="22"/></clipPath><g clip-path="url(#q)">`+R(X,Y,890,130,0,'#fff');
 o+=logo(X+58,Y+36,.62)+bar(X+680,Y+30,60)+bar(X+755,Y+30,45)+bar(X+815,Y+30,45)+woning(X+44,Y+113,.34,C.r)+boom(X+72,Y+113,.32)+bar(X+98,Y+88,400,C.k,20)+fasen(X+60,Y+182,770,n);
 const y=Y+240,h=390;o+=R(X+24,y,236,h,22,'#fff')+icon(0,X+54,y+36,1.1,C.b)+bar(X+80,y+30,110,C.k,13);
 [0,1,2].forEach(i=>{const q=y+68+i*92,b=X+56,k=back(cl(p.f*2.2-i*.55));o+=scale(X+142,q+40,k,R(X+40,q,204,80,14,'#f3f5fb')+(i==0?[14,26,38].map((hh,j)=>R(b+j*13,q+58-hh,9,hh,3,[C.b,C.y,C.k][j])).join(''):i==1?woning(b+18,q+62,.5,C.b):boom(b+18,q+64,.5))+bar(X+112,q+24,112)+bar(X+112,q+44,75)+`<circle cx="${X+232}" cy="${q+10}" r="11" fill="#1f9d57"/><path d="M${X+227} ${q+10}l4 4 7-8" stroke="#fff" stroke-width="3" fill="none" stroke-linecap="round"/>`)});
 o+=R(X+276,y,330,h,22,'#fff');[['r',210,150,0],['b',190,120,30],['k',205,90,0],['y',170,140,30]].forEach(([k,a,b,d],i)=>{const q=y+44+i*82,z=back(cl(p.d*2.6-i*.5));o+=scale(X+330+d,q+20,z,kop(k,X+306+d,q,.6)+R(X+340+d,q-26,a+26,54,20,'#eef2fd')+bar(X+356+d,q-12,a-10)+bar(X+356+d,q+6,b))});
 o+=R(X+622,y,244,h,22,'#fff')+lamp(X+655,y+32,.62)+bar(X+678,y+28,120,C.k,13);
 o+=scale(X+744,y+130,back(cl(p.i*1.8)),half(X+744,y+128,.42,p.h,p.g)+steun(X+640,y+162,208,2))+scale(X+744,y+250,back(cl(p.i*1.8-.7)),`<path d="M${X+640} ${y+192}h208" stroke="#e1e5f0" stroke-width="3"/>`+bar(X+640,y+214,180)+bar(X+640,y+234,130)+steun(X+640,y+260,208,1));
 return o+'</g>'}
window.teken=function(film,T){const f=TL[film],n=f.scenes.length;let i=f.scenes.findIndex(s=>T<s.start+s.D);if(i<0)i=n-1;const s=f.scenes[i],t=T-s.start;
 const c=q=>{const p=s.text.indexOf(q);if(p<0)throw'cue '+film+i+q;return cz(s,p)};
 const e=s.voice+s.d,last=i==n-1,o=FILM[film][i](t,s.D,c,e),a=S(t,0,.25)*(last?1:1-S(t,s.D-.25,s.D));
 const gz=last?zak(t,e+.05):0;
 {const O=document.getElementById('o');if(O){const Z=[...s.text.matchAll(/[^.?!]+[.?!]+/g)].filter(m=>c0(s,m.index)<=t+.05);O.textContent=Z.length&&t<e+.5?Z[Z.length-1][0].trim():''}}document.getElementById('s').innerHTML=mv(0,gz,'<ellipse cx="640" cy="720" rx="900" ry="150" fill="#fff"/>')+op(a,o);return s.text};
