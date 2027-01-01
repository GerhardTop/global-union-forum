const C={y:'#ffd21f',r:'#e5322d',b:'#1b45d6',k:'#14203a',bg:'#e4eafc',w:'#fff'};
const cl=(x,a=0,b=1)=>Math.max(a,Math.min(b,x)),seg=(t,a,b)=>cl((t-a)/(b-a)),lerp=(a,b,p)=>a+(b-a)*p;
const io=p=>p*p*(3-2*p),out=p=>1-Math.pow(1-p,3),back=p=>p<=0?0:p>=1?1:1+2.4*Math.pow(p-1,3)+1.4*Math.pow(p-1,2);
const S=(t,a,b)=>io(seg(t,a,b));
// shapes, feet at 0,0, drawn at scale 1
const F={
 y:{c:C.y,e:C.k,body:[-36,-108,72,80,30],head:'<circle cx="0" cy="-140" r="28" ',hy:-140,ex:9.5,sh:27,sy:-88},
 r:{c:C.r,e:C.w,body:[-30,-120,60,92,28],head:'<ellipse cx="0" cy="-154" rx="24" ry="30" ',hy:-154,ex:9,sh:22,sy:-98},
 b:{c:C.b,e:C.w,body:[-42,-100,84,72,20],head:'<rect x="-27" y="-156" width="54" height="52" rx="18" ',hy:-130,ex:10,sh:33,sy:-82},
 k:{c:C.k,e:C.w,body:[-46,-102,92,74,36],head:'<ellipse cx="0" cy="-134" rx="32" ry="27" ',hy:-134,ex:11.5,sh:35,sy:-80}};
const REST={l:[-17,45],r:[17,45]};
function arm(sx,sy,hx,hy,bend,c,outl){let dx=hx-sx,dy=hy-sy,d=Math.hypot(dx,dy)||1,L=26;if(d>2*L-1){hx=sx+dx/d*(2*L-1);hy=sy+dy/d*(2*L-1);dx=hx-sx;dy=hy-sy;d=2*L-1}
 const h=Math.sqrt(L*L-d*d/4),ex=sx+dx/2-dy/d*h*bend,ey=sy+dy/2+dx/d*h*bend;
 return `<path d="M${sx} ${sy}L${ex} ${ey}L${hx} ${hy}" fill="none" stroke="${c}" stroke-width="13" stroke-linecap="round" stroke-linejoin="round"/>`+(outl?`<circle cx="${hx}" cy="${hy}" r="10" fill="${c}" stroke="${C.bg}" stroke-width="3"/>`:'')}
function fig(k,o){const f={...F[k],...(o.f||{})},bob=o.bob||0,look=o.look||0,up=o.up||0;let g='';
 const w=o.walk;
 [-1,1].forEach(s=>{let fx=13*s,fy=0;if(w!=null&&o.wa>0){const a=w+(s>0?Math.PI:0);fx=lerp(13*s,5*s+Math.sin(a)*17,o.wa);fy=-Math.max(0,Math.cos(a))*11*o.wa}
  const toe=lerp(s,o.dir||1,o.wa||0);g+=`<path d="M${11*s} ${-34+bob}L${fx} ${fy}h${9*toe}" fill="none" stroke="${k=='k'?C.b:C.k}" stroke-width="7" stroke-linecap="round" stroke-linejoin="round"/>`});
 let u='';const L=o.l||REST.l,R=o.r||REST.r;
 u+=arm(-f.sh,f.sy,-f.sh+L[0],f.sy+L[1],L[2]||1,f.c,0)+(o.rFront?'':arm(f.sh,f.sy,f.sh+R[0],f.sy+R[1],R[2]||-1,f.c,0));
 const b=f.body;u+=`<rect x="${b[0]}" y="${b[1]}" width="${b[2]}" height="${b[3]}" rx="${b[4]}" fill="${f.c}"/>`;
 let h=f.head+`fill="${f.c}"/>`;const lx=look*5,ly=-up*4,ey=f.hy-2+ly;
 const bl=o.blink?0.12:1,dash=o.dash&&f.c!=C.y&&f.c!='#ffe88a';
 [-1,1].forEach(s=>{const x=f.ex*s+lx;h+=dash?`<path d="M${x-5} ${ey}h10" stroke="${f.e}" stroke-width="3.8" stroke-linecap="round"/>`:`<ellipse cx="${x}" cy="${ey}" rx="3.9" ry="${3.9*bl}" fill="${f.e}"/>`;
  if(o.brow){const i=o.brow;h+=`<path d="M${x-6*s} ${ey-10+3*i}L${x+3.5*s} ${ey-10-2.5*i}" stroke="${f.e}" stroke-width="3.5" stroke-linecap="round"/>`}});
 if(o.query)h+=`<path d="M${f.ex*.6+lx-5} ${ey-10}l10 -4" stroke="${f.e}" stroke-width="3.5" stroke-linecap="round"/>`;
 const my=f.hy+12+ly*.6,m=o.mouth==null?1:o.mouth;
 h+=o.talk?`<ellipse cx="${lx}" cy="${my}" rx="6" ry="${1.5+5*o.talk}" fill="${f.e}"/>`:`<path d="M${lx-9} ${my}Q${lx} ${my+9*m} ${lx+9} ${my}" fill="none" stroke="${f.e}" stroke-width="3.6" stroke-linecap="round"/>`;
 u+=`<g transform="rotate(${o.tilt||0} 0 ${f.hy+28})">${o.back?f.head+`fill="${f.c}"/>`:h}</g>`;
 if(o.rFront)u+=arm(f.sh,f.sy,f.sh+R[0],f.sy+R[1],R[2]||-1,f.c,1);
 if(o.lens){const hx=f.sh+R[0],hy=f.sy+R[1];u+=`<path d="M${hx} ${hy}l3 -26" stroke="${C.k}" stroke-width="6" stroke-linecap="round"/><circle cx="${hx+4}" cy="${hy-42}" r="16" fill="#fff" stroke="${C.k}" stroke-width="5"/><circle cx="${hx}" cy="${hy}" r="8" fill="${f.c}"/>`}
 g+=`<g transform="translate(0 ${bob}) rotate(${o.lean||0} 0 -30)">${u}</g>`;
 const Y=o.y==null?612:o.y,Q=o.s||1.72;return (o.ns?'':`<ellipse cx="${o.x}" cy="${Y+3*Q}" rx="${42*Q}" ry="${4.6*Q}" fill="#c9d4f6"/>`)+`<g transform="translate(${o.x} ${Y}) scale(${Q})">${g}</g>`}
function ring(cx,cy,w,h,sw,col,tail,side){const x=cx-w/2,y=cy-h/2,b=cy+h/2;
 let t='';if(tail>0){const a=cx+side*w*.30,tx=cx+side*w*.44;t=`<path d="M${a} ${b}L${tx} ${b+sw/2+34*tail}L${a-side*46} ${b}Z" fill="${col}" stroke="${col}" stroke-width="4" stroke-linejoin="round"/>`}
 return t+`<rect x="${x}" y="${y}" width="${w}" height="${h}" rx="${h/2}" fill="none" stroke="${col}" stroke-width="${sw}"/>`}
const scale=(x,y,s,i)=>s<=0.01?'':`<g transform="translate(${x} ${y}) scale(${s}) translate(${-x} ${-y})">${i}</g>`;
function walker(t,a,b,x0,x1){const p=out(seg(t,a,b)),x=lerp(x0,x1,p),wa=1-S(t,b-.35,b);return{x,walk:x/17,wa,dir:Math.sign(x1-x0)}}
const G='#cfd6e6',ground='<ellipse cx="640" cy="720" rx="900" ry="150" fill="#fff"/>';
const R=(x,y,w,h,r,f,e='')=>`<rect x="${x}" y="${y}" width="${w}" height="${h}" rx="${r}" fill="${f}" ${e}/>`;
const bar=(x,y,w,c=G,h=11)=>R(x,y,w,h,h/2,c);
const IC=[ '<circle cx="-3" cy="-3" r="8"/><path d="M3 3l8 8"/>','<path d="M-10 10l2-8L5-11l7 7L-2 9z"/>','<rect x="-10" y="-10" width="20" height="20" rx="4"/><path d="M-5 0l4 4 7-8"/>','<path d="M-10-8H10M-10 0H10M-10 8H-1M3 7l4 4 6-8"/>','<path d="M-8 12V-11H10L5-4l5 7H-8"/>'];
const icon=(i,x,y,s,c,w=3)=>`<g transform="translate(${x} ${y}) scale(${s})" fill="none" stroke="${c}" stroke-width="${w}" stroke-linecap="round" stroke-linejoin="round">${IC[i]}</g>`;
function fasen(x,y,w,n,r=26){const st=(w-2*r-20)/4;let o='';for(let i=0;i<4;i++)o+=`<path d="M${x+r+10+i*st} ${y}h${st}" stroke="${i<n?C.b:'#b9c6f2'}" stroke-width="6"/>`;
 for(let i=0;i<5;i++){const cx=x+r+10+i*st;if(i==n)o+=`<circle cx="${cx}" cy="${y}" r="${r+9}" fill="${C.y}"/><circle cx="${cx}" cy="${y}" r="${r+5}" fill="#fff"/>`;o+=`<circle cx="${cx}" cy="${y}" r="${r}" fill="${i<n?C.b:i==n?C.y:'#fff'}"/>`+icon(i,cx,y,r/26,i<n?'#fff':C.k)}return o}
const kop=(k,x,y,s)=>{const f=F[k];return`<g transform="translate(${x} ${y}) scale(${s}) translate(0 ${-f.hy})">${f.head}fill="${f.c}"/>`+[-1,1].map(q=>k=='k'?`<path d="M${f.ex*q-5} ${f.hy-3}h10" stroke="${f.e}" stroke-width="4" stroke-linecap="round"/>`:`<circle cx="${f.ex*q}" cy="${f.hy-3}" r="4" fill="${f.e}"/>`).join('')+`<path d="M-9 ${f.hy+10}q9 9 18 0" fill="none" stroke="${f.e}" stroke-width="4" stroke-linecap="round"/></g>`};
const bal=(x,y,s)=>`<g transform="translate(${x} ${y}) scale(${s})"><circle r="24" fill="#fff" stroke="${C.k}" stroke-width="6"/><path d="M0-12L11-4 7 9H-7L-11-4z" fill="${C.k}"/></g>`;
const klok=(x,y,s)=>`<g transform="translate(${x} ${y}) scale(${s})"><circle r="24" fill="${C.y}" stroke="${C.k}" stroke-width="6"/><path d="M0 0L-9-6M0 0V-15" stroke="${C.k}" stroke-width="5" stroke-linecap="round"/></g>`;
const maan=(x,y,s)=>`<path transform="translate(${x} ${y}) scale(${s})" d="M6-22A22 22 0 1 0 22 8 18 18 0 0 1 6-22z" fill="${C.b}"/>`;
const pijl=(x,y)=>`<path d="M${x} ${y}h26m-9-9l9 9-9 9" fill="none" stroke="${C.k}" stroke-width="5" stroke-linecap="round" stroke-linejoin="round"/>`;
const frame=(x,y,w,h)=>R(x-10,y-4,w+20,h+22,30,'#b9c6f2')+R(x-10,y-10,w+20,h+20,30,'#fff')+R(x,y,w,h,22,'#e4eafc');
const steun=(x,y,w,n)=>[0,1,2].map(i=>bar(x+i*(w+8)/3,y,(w-16)/3,i<n?C.b:'#d7dcea',10)).join('');
const geel=(x,y,w,h)=>`<rect x="${x}" y="${y}" width="${w}" height="${h}" rx="24" fill="none" stroke="${C.y}" stroke-width="9"/>`;
const logo=(x,y,s)=>`<g transform="translate(${x} ${y}) scale(${s}) rotate(-20) translate(-39 -22)" fill="none" stroke-width="7.5"><rect x="4" y="11" width="40" height="22" rx="11" stroke="${C.b}"/><rect x="34" y="11" width="40" height="22" rx="11" stroke="${C.r}"/><path d="M35.85 11.37A11 11 0 0 1 41.67 15.23" stroke="${C.b}"/></g>`;
const cursor=(x,y)=>`<path transform="translate(${x} ${y}) scale(1.5)" d="M0 0v26l7-6 5 11 6-3-5-10h9z" fill="${C.k}" stroke="#fff" stroke-width="2.5" stroke-linejoin="round"/>`;
function idee(x,y,w,n){return bal(x+30,y+30,.85)+pijl(x+62,y+30)+klok(x+122,y+30,.85)+pijl(x+154,y+30)+maan(x+212,y+30,.85)+steun(x,y+68,w,n)}
