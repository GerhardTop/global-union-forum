// Uitlegvideo Global Union Forum, Nederlands. render(T) is deterministisch.
const D=window.D, TL=window.TL, A=TL.A;
const STR=window.STR, WP=window.WARP||{}, CN=window.COUNTRY||{}, DEC=window.LANG=='en'?'.':',';
function w(i,t){const a=WP[i];if(!a||a.length<2||t<=0)return t;for(let k=1;k<a.length;k++){if(t<=a[k][0]){const [x0,y0]=a[k-1],[x1,y1]=a[k];return y0+(t-x0)*(y1-y0)/(x1-x0);}}const l=a[a.length-1];return t-l[0]+l[1];}
const FITS=[];function fit(e,max){FITS.push([e,max]);return e;}
function doFits(){for(let i=FITS.length-1;i>=0;i--){const [e,max]=FITS[i];const L=e.getComputedTextLength();if(L>0){if(L>max){const fs=parseFloat(e.getAttribute('font-size'));e.setAttribute('font-size',(fs*max/L).toFixed(1));}FITS.splice(i,1);}}}
const NL34=16.6;
const COL={europe:'#0077cc',asia:'#ff8c42',americas:'#ee1c25',africa:'#ffd60a',oceania:'#00a551'};
const PALE={europe:'#cfe6f7',asia:'#ffe3cf',americas:'#fbd0d2',africa:'#fff3b8',oceania:'#c8ecd6'};
const ARROWS=['#0077CC','#ff8c42','#EE1C25','#ffd60a','#00A551'];
const NS='http://www.w3.org/2000/svg';
const $=id=>document.getElementById(id);
function el(tag,attrs,parent){const e=document.createElementNS(NS,tag);for(const k in attrs)e.setAttribute(k,attrs[k]);if(parent)parent.appendChild(e);return e;}
const clamp=(x,a=0,b=1)=>Math.max(a,Math.min(b,x));
const ease=x=>{x=clamp(x);return x<.5?4*x*x*x:1-Math.pow(-2*x+2,3)/2};
const prog=(t,a,b)=>ease((t-a)/(b-a));
const lin=(t,a,b)=>clamp((t-a)/(b-a));
const back=x=>{x=clamp(x);const c1=1.70158,c3=c1+1;return 1+c3*Math.pow(x-1,3)+c1*Math.pow(x-1,2)};
function hex(c){return [parseInt(c.slice(1,3),16),parseInt(c.slice(3,5),16),parseInt(c.slice(5,7),16)]}
function mix(a,b,k){k=clamp(k);const x=hex(a),y=hex(b);return '#'+x.map((v,i)=>Math.round(v+(y[i]-v)*k).toString(16).padStart(2,'0')).join('')}
let seed=7;const rnd=()=>{seed=(seed*16807)%2147483647;return (seed-1)/2147483646;};
const inv={},byIso={};D.inv.forEach(c=>{inv[c.id]=c;byIso[c.iso]=c;});
function drawMap(g){const P={};for(const p of D.paths){const e=el('path',{d:p.d,fill:'#dfe4ea',stroke:'#fff','stroke-width':.5,'vector-effect':'non-scaling-stroke'},g);if(p.id)(P[p.id]=P[p.id]||[]).push(e);}return P;}
function setFill(arr,f){if(arr)arr.forEach(e=>e.setAttribute('fill',f));}
function logo(g,cx,cy,r){ // globe of the logo, returns {g,globe,arrows}
  const root=el('g',{},g);const gl=el('g',{},root);
  el('circle',{cx:0,cy:0,r:80,fill:'#3ab0f0'},gl);
  const cid='c'+Math.round(Math.random()*1e9);const cp=el('clipPath',{id:cid},gl);el('circle',{cx:0,cy:0,r:80},cp);
  const lines=el('g',{'clip-path':`url(#${cid})`},gl);
  el('ellipse',{cx:0,cy:0,rx:33,ry:80,fill:'none',stroke:'#fff','stroke-width':1.2,opacity:.6},lines);
  el('ellipse',{cx:0,cy:0,rx:61,ry:80,fill:'none',stroke:'#fff','stroke-width':1,opacity:.45},lines);
  [[0,.6],[-40,.45],[40,.45],[-79,.35],[79,.35]].forEach(([y,o])=>el('line',{x1:-80,x2:80,y1:y,y2:y,stroke:'#fff','stroke-width':1,opacity:o},lines));
  el('circle',{cx:0,cy:0,r:80,fill:'none',stroke:'rgba(255,255,255,.5)','stroke-width':1.5},gl);
  const ar=ARROWS.map((c,i)=>el('path',{d:'M-11,-10 L-11,10 L11,0 Z',fill:c,stroke:c,'stroke-width':3,'stroke-linejoin':'round'},root));
  return {root,gl,ar,place(t,s,arrowK,globeK){root.setAttribute('transform',`translate(${cx},${cy}) scale(${r/80*s})`);gl.setAttribute('transform',`scale(${globeK})`);gl.setAttribute('opacity',globeK>0?1:0);ar.forEach((a,i)=>{const k=clamp(arrowK*1.6-i*.15);a.setAttribute('transform',`translate(${-56+i*28+(1-k)*-40},${104}) scale(${k})`);a.setAttribute('opacity',k);});}};
}

// ================= SCENE 1 =================
const S1={};
(function(){
  const P=drawMap($('m1'));S1.P=P;
  const fx=$('fx1');
  S1.eur=D.inv.filter(c=>c.region=='europe').map(c=>c.id);
  const de=byIso.DE.c;
  S1.arrow=el('path',{d:`M800,122 Q760,168 ${de[0]+26},${de[1]+6}`,fill:'none',stroke:'#ee1c25','stroke-width':5,'stroke-linecap':'round','marker-end':'url(#ahr)'},fx);
  S1.arrowLen=S1.arrow.getTotalLength();
  const ux=405, uy=178;
  S1.link=el('path',{d:`M${ux},${uy} Q${(ux+de[0])/2},${Math.min(uy,de[1])-90} ${de[0]-6},${de[1]+4}`,fill:'none',stroke:'#0077cc','stroke-width':4,'stroke-linecap':'round'},fx);
  S1.linkLen=S1.link.getTotalLength();
  function lbl(x,y,t,size,col){const e=el('text',{x,y,'text-anchor':'middle','font-size':size||26,'font-weight':700,fill:col||'#1a1a1a',stroke:'#f7f9fb','stroke-width':6,'paint-order':'stroke'},fx);e.textContent=t;return e;}
  S1.lRu=lbl(905,112,STR.ru);
  S1.lEu=lbl(de[0]-20,de[1]-38,STR.eu,'26','#0077cc');
  S1.lUs=lbl(335,205,STR.us);
  S1.q=lbl(0,0,'?',40,'#5e6877');
  const un=el('g',{},fx);S1.un=un;
  el('rect',{x:-250,y:-58,width:500,height:116,rx:18,fill:'#fff',stroke:'#d8dde4','stroke-width':2},un);
  const tb=el('g',{transform:'translate(-175,0)'},un);
  el('circle',{cx:0,cy:0,r:30,fill:'none',stroke:'#0077cc','stroke-width':6},tb);
  for(let i=0;i<5;i++){const a=i/5*Math.PI*2-Math.PI/2;el('circle',{cx:Math.cos(a)*44,cy:Math.sin(a)*44,r:7,fill:'#0077cc'},tb);}
  const tx=el('text',{x:-115,y:-6,'font-size':27,'font-weight':700,fill:'#1a1a1a'},un);tx.textContent=STR.un;fit(tx,265);
  const tx2=el('text',{x:-115,y:26,'font-size':20,fill:'#5e6877'},un);tx2.textContent=STR.unsub;fit(tx2,265);S1.unSub=tx2;
  const lk=el('g',{},un);S1.lock=lk;
  el('rect',{x:-16,y:-6,width:32,height:26,rx:4,fill:'#1a1a1a'},lk);
  S1.shackle=el('path',{d:'M-10,-6 v-9 a10,10 0 0 1 20,0 v9',fill:'none',stroke:'#1a1a1a','stroke-width':5},lk);
})();
function r1(t){
  const z=1+0.05*lin(t,-0.6,11);
  $('m1').setAttribute('transform',`translate(640,330) scale(${z}) translate(-640,-330)`);
  $('fx1').setAttribute('transform',`translate(640,330) scale(${z}) translate(-640,-330)`);
  const dim=1-0.35*prog(t,8.0,8.6);
  $('m1').setAttribute('opacity',dim);
  const ke=prog(t,2.0,2.6);
  for(const id in S1.P){let f='#dfe4ea';
    if(S1.eur.includes(id)) f=mix('#dfe4ea','#0077cc',ke);
    if(id=='643') f=mix('#dfe4ea','#7d8692',prog(t,1.9,2.4));
    if(id=='840') f=mix('#dfe4ea','#9aa3ae',prog(t,4.0,4.5));
    if(inv[id]) f=mix(f,COL[inv[id].region],1-prog(t,-0.45,0.5));
    setFill(S1.P[id],f);}
  const a=prog(t,2.4,3.3);S1.arrow.setAttribute('stroke-dasharray',`${S1.arrowLen*a} ${S1.arrowLen}`);S1.arrow.setAttribute('opacity',t<2.4?0:1);
  S1.lRu.setAttribute('opacity',prog(t,2.0,2.4));S1.lEu.setAttribute('opacity',prog(t,2.6,3.0));S1.lUs.setAttribute('opacity',prog(t,4.1,4.5));
  // link US-Europe: drawn, then breaks
  const L=S1.linkLen, dr=prog(t,4.3,5.1), br=prog(t,6.3,7.2);
  const gap=L*0.34*br, half=(L-gap)/2;
  if(br<=0) S1.link.setAttribute('stroke-dasharray',`${L*dr} ${L}`);
  else S1.link.setAttribute('stroke-dasharray',`${half} ${gap} ${half} ${L}`);
  S1.link.setAttribute('stroke',mix('#0077cc','#9aa3ae',br));S1.link.setAttribute('opacity',t<4.3?0:1);
  const mid=S1.link.getPointAtLength(L/2);S1.q.setAttribute('x',mid.x);S1.q.setAttribute('y',mid.y+14);S1.q.setAttribute('opacity',prog(t,6.8,7.3));
  // UN
  const u=back(lin(t,8.2,8.75));S1.un.setAttribute('transform',`translate(640,612) scale(${0.6+0.4*u})`);S1.un.setAttribute('opacity',lin(t,8.2,8.5));
  const lk=prog(t,9.4,9.9);S1.lock.setAttribute('transform',`translate(212,${-70+70*lk})`);S1.lock.setAttribute('opacity',lin(t,9.2,9.5));
  S1.shackle.setAttribute('transform',`translate(0,${-8*(1-prog(t,9.9,10.2))})`);
  S1.unSub.setAttribute('opacity',prog(t,9.6,10.0));
}

// ================= SCENE 2 =================
const S2={};
(function(){
  S2.ar=ARROWS.map(c=>el('path',{d:'M-22,-20 L-22,20 L22,0 Z',fill:c,stroke:c,'stroke-width':5,'stroke-linejoin':'round'},$('ar2')));
  const rows=[[CN.CA,'9,08','75','0,897'],[CN.JP,'8,85','71','0,925'],[CN.CL,'7,97','63','0,930'],[CN.GH,'6,24','43','0,912']].map(r=>r.map(v=>v.replace(',',DEC)));
  const tb=$('t2').querySelector('table');
  rows.forEach(r=>{const tr=document.createElement('tr');r.forEach((v,i)=>{const td=document.createElement('td');td.textContent=v;td.dataset.col=['','di','cpi','hri'][i];tr.appendChild(td);});tb.appendChild(tr);});
  S2.pills=[[STR.pills[0],6.3,'#0077cc'],[STR.pills[1],7.3,'#ff8c42'],[STR.pills[2],8.85,'#ee1c25'],[STR.pills[3],14.0,'#00a551'],[STR.pills[4],17.0,'#e0b400']].map(([w,tt,c])=>{const s=document.createElement('span');s.className='pill';s.textContent=w;$('pl2').appendChild(s);return {s,tt,c};});
  S2.cols={di:6.3,hri:7.3,cpi:8.85};
})();
function r2(t){
  // arrows fly in
  S2.ar.forEach((a,i)=>{const k=prog(t,-0.2+i*0.12,0.9+i*0.12);const sx=[-200,1480,640,-200,1480][i],sy=[-100,-100,-150,820,820][i];const tx=640-112+i*56,ty=110;a.setAttribute('transform',`translate(${sx+(tx-sx)*k},${sy+(ty-sy)*k}) rotate(${(1-k)*180})`);});
  const up=prog(t,4.9,5.6);
  $('ar2').setAttribute('opacity',1-prog(t,4.7,5.2));
  $('hd2').style.transform=`translateY(${-112*up}px) scale(${1-.3*up})`;$('hd2').style.transformOrigin='640px 0';
  $('h2a').style.opacity=prog(t,0.3,0.9);$('h2b').style.opacity=prog(t,2.9,3.4);$('h2b').style.top=(228-15*up)+'px';
  const tk=prog(t,5.0,5.7), dn=prog(t,12.3,13.0);
  $('t2').style.opacity=tk*(1-dn);$('t2').style.transform=`translateY(${(1-tk)*40-60*dn}px) scale(${1-0.12*dn})`;
  for(const c in S2.cols){const on=prog(t,S2.cols[c]-0.1,S2.cols[c]+0.25);const th=$('c_'+c);th.style.background=mix('#ffffff','#0077cc',on);th.style.color=on>.5?'#fff':'#1a1a1a';
    $('t2').querySelectorAll(`td[data-col=${c}]`).forEach(td=>{td.style.background=mix('#ffffff','#e8f3fc',on);td.style.fontWeight=on>.5?700:400;});}
  $('src2').style.opacity=prog(t,10.0,10.5);
  $('pl2').style.opacity=prog(t,5.3,5.8);
  $('pl2').style.transform=`translateY(${-230*dn}px)`;
  S2.pills.forEach(p=>{const k=prog(t,p.tt-0.1,p.tt+0.3);p.s.style.background=mix('#ffffff',p.c,k);p.s.style.borderColor=mix('#d8dde4',p.c,k);p.s.style.color=k>.5?(p.c=='#e0b400'?'#1a1a1a':'#fff'):'#9aa3ae';p.s.style.transform=`scale(${1+0.12*Math.sin(Math.PI*lin(t,p.tt,p.tt+0.5))})`;});
}

// ================= SCENE 3+4 (map and economy) =================
const K={};
(function(){
  const kmap=$('k_map'),kfx=$('k_fx'),kch=$('k_chart'),kdots=$('k_dots'),kw=$('k_words');
  seed=7;
  K.paths={};for(const p of D.paths){if(!p.d)continue;const e=el('path',{d:p.d,fill:'#dfe4ea',stroke:'#fff','stroke-width':.5},kmap);if(p.id)(K.paths[p.id]=K.paths[p.id]||[]).push(e);}
  K.marks={};D.inv.forEach(c=>{c.delay=9.7+rnd()*2.8;K.marks[c.id]=el('circle',{cx:c.c[0],cy:c.c[1],r:0,fill:COL[c.region]},kfx);});
  const canada=byIso.CA,de=byIso.DE;
  K.arc=el('path',{d:`M${de.c[0]},${de.c[1]} Q${(de.c[0]+canada.c[0])/2},${Math.min(de.c[1],canada.c[1])-140} ${canada.c[0]},${canada.c[1]}`,fill:'none',stroke:'#0077cc','stroke-width':3,'stroke-dasharray':'8 7','stroke-linecap':'round'},kfx);
  K.arcLen=K.arc.getTotalLength();
  K.W=[[STR.words[0],13.67,'zuid'],[STR.words[1],14.2,'oost'],[STR.words[2],14.85,'noord'],[STR.words[3],15.35,'west']];
  K.wordEls=K.W.map(()=>el('text',{x:0,y:598,'font-size':34,'font-weight':700,fill:'#1a1a1a','text-anchor':'start'},kw));
  K.W.forEach(([w],i)=>K.wordEls[i].textContent=w+(i<3?',':'.'));
  const BASE=560,PX=11,BX=380,BW=140;Object.assign(K,{BASE,PX,BX,BW});
  const title=el('text',{x:640,y:90,'text-anchor':'middle','font-size':26,'font-weight':600,fill:'#3f4753'},kch);title.textContent=STR.chart;
  K.euBar=el('rect',{x:BX,width:BW,rx:8,fill:'#0077cc'},kch);
  K.restBar=el('rect',{x:BX,width:BW,rx:8,fill:'#7cc3ef'},kch);
  K.ourLbl=el('text',{x:BX+BW/2,'text-anchor':'middle','font-size':34,'font-weight':700,fill:'#0077cc'},kch);
  K.ourName=el('text',{x:BX+BW/2,y:BASE+36,'text-anchor':'middle','font-size':22,'font-weight':600,fill:'#1a1a1a'},kch);
  K.ourSub=el('text',{x:BX+BW/2,y:BASE+62,'text-anchor':'middle','font-size':16,fill:'#5e6877'},kch);
  K.others=[[STR.vs,26.0,700],[STR.china,16.6,880]].map(([n,p,x])=>{const r=el('rect',{x:x,width:BW,rx:8,fill:'#c9ced6'},kch);const l=el('text',{x:x+BW/2,'text-anchor':'middle','font-size':30,'font-weight':700,fill:'#5e6877'},kch);const nm=el('text',{x:x+BW/2,y:BASE+36,'text-anchor':'middle','font-size':22,'font-weight':600,fill:'#1a1a1a'},kch);nm.textContent=n;fit(nm,170);l.textContent=Math.round(p)+'%';return {r,l,nm,p};});
  K.src=el('text',{x:640,y:122,'text-anchor':'middle','font-size':16,fill:'#5e6877'},kch);K.src.textContent=STR.src34;
  el('line',{x1:300,x2:1080,y1:BASE,y2:BASE,stroke:'#c9ced6','stroke-width':2},kch);
  K.WORLD=118485.328;
  // beeld 4 starts at 15.0; country names follow the new recording
  K.named={'GB':21.70,'JP':23.56,'CA':23.96,'CL':24.55,'GH':24.95,'AU':25.54};
  D.inv.forEach(c=>{
    c.dr=Math.max(3,Math.sqrt(c.gdp)*0.42);
    c.fly0=c.eu?17.2+rnd()*1.6:(K.named[c.iso]?K.named[c.iso]+0.35:20.8+rnd()*5.4);
    c.tx=BX+12+rnd()*(BW-24);
    c.dot=el('circle',{r:c.dr,fill:COL[c.region],stroke:'#fff','stroke-width':1.2},kdots);
    if(K.named[c.iso]!==undefined){c.tag=el('text',{'font-size':18,'font-weight':600,fill:'#1a1a1a','text-anchor':'middle',stroke:'#f7f9fb','stroke-width':4,'paint-order':'stroke'},kdots);c.tag.textContent=CN[c.iso]||c.name;}
  });
})();
function r34(t){
  const {BASE,PX}=K;
  const tt=t-(NL34-15.0); // scene 4 parts were timed with beeld 4 at 15.0
  const mapOp=1-0.9*prog(tt,15.0,16.2);
  $('k_map').setAttribute('opacity',clamp((t+0.3)/0.6)*mapOp);$('k_fx').setAttribute('opacity',mapOp);
  for(const c of D.inv){
    const p=K.paths[c.id];let fill=null;
    if(t>0.3)fill=PALE[c.region];
    if(c.eu&&t>7.25+(c.c[0]%7)/14)fill=COL.europe;
    if(c.iso=='CA'&&t>7.75)fill=COL.americas;
    if(!c.eu&&c.iso!='CA'&&t>c.delay)fill=COL[c.region];
    setFill(p,fill||'#dfe4ea');
    const m=K.marks[c.id];let r=0,op=1;
    const start=c.eu?7.25:(c.iso=='CA'?7.75:c.delay);
    const k=(t-start)/0.6;if(k>0&&k<1){r=4+16*k;op=1-k;m.setAttribute('fill','none');m.setAttribute('stroke',COL[c.region]);m.setAttribute('stroke-width',2);}
    else if(k>=1&&c.gdp<60){r=3.2;op=1;m.setAttribute('fill',COL[c.region]);m.setAttribute('stroke','none');}
    K.W.forEach(([w,tw,g])=>{const q=(t-tw)/0.7;if(c.dir==g&&q>0&&q<1){r=6+22*q;op=1-q;m.setAttribute('fill','none');m.setAttribute('stroke',COL[c.region]);m.setAttribute('stroke-width',3);}});
    m.setAttribute('r',r);m.setAttribute('opacity',op);
  }
  const a=prog(t,7.8,8.6);K.arc.setAttribute('stroke-dasharray',`${K.arcLen*a} ${K.arcLen}`);K.arc.setAttribute('opacity',t<7.8?0:(1-prog(t,11.8,12.8)));
  let tot=K.wordEls.reduce((s,w)=>s+w.getBBox().width+14,-14);let x=770-tot/2;K.wordEls.forEach((w,i)=>{w.setAttribute('x',x);x+=w.getBBox().width+14;const tw=K.W[i][1];w.setAttribute('opacity',prog(t,tw,tw+0.25)*(1-prog(t,16.1,16.5)));});
  t=tt; // from here: scene 4, old timing
  $('k_chart').setAttribute('opacity',prog(t,15.4,16.2));
  let euArr=0,restArr=0;
  for(const c of D.inv){const k=(t-c.fly0)/0.9;if(k>=1){if(c.eu)euArr+=c.gdp;else restArr+=c.gdp;}}
  const euP=euArr/K.WORLD*100,allP=(euArr+restArr)/K.WORLD*100;
  K.euBar.setAttribute('y',BASE-euP*PX);K.euBar.setAttribute('height',euP*PX);
  K.restBar.setAttribute('y',BASE-allP*PX);K.restBar.setAttribute('height',Math.max(0,(allP-euP)*PX)+(allP>euP?8:0));
  K.euBar.parentNode.appendChild(K.euBar);
  K.ourLbl.setAttribute('y',BASE-allP*PX-14);K.ourLbl.textContent=allP>3?Math.round(allP)+'%':'';
  K.ourName.textContent=t<20.78?STR.eu27:STR.eup;K.ourSub.textContent=t<20.78?STR.l27:STR.l54;K.ourName.removeAttribute('textLength');if(K.ourName.getComputedTextLength()>200){K.ourName.setAttribute('textLength',200);K.ourName.setAttribute('lengthAdjust','spacingAndGlyphs');}
  K.others.forEach((o,i)=>{const g=prog(t,27.7+i*0.25,28.5+i*0.25);const h=o.p*PX*g;o.r.setAttribute('y',BASE-h);o.r.setAttribute('height',h);o.l.setAttribute('y',BASE-h-14);o.l.setAttribute('opacity',g);o.nm.setAttribute('opacity',g);});
  const em=t>28.6;K.restBar.setAttribute('stroke',em?'#1a1a1a':'none');K.restBar.setAttribute('stroke-width',em?3*prog(t,28.6,29.1):0);
  K.src.setAttribute('opacity',prog(t,27.9,28.6));
  for(const c of D.inv){
    const appear=prog(t,15.6,16.4);const k=(t-c.fly0)/0.9;
    let x=c.c[0],y=c.c[1],op=appear;
    if(k>0){const e=ease(k);const ty=BASE-((c.eu?euP:allP)*PX)-8;x=x+(c.tx-x)*e;y=y+(ty-y)*e-Math.sin(Math.PI*e)*60;if(k>=1)op=0;}
    c.dot.setAttribute('cx',x);c.dot.setAttribute('cy',y);c.dot.setAttribute('r',c.dr);c.dot.setAttribute('opacity',t<15.6?0:op);
    if(c.tag){const tn=K.named[c.iso];const tg=prog(t,tn-0.4,tn-0.1)*(1-prog(t,tn+0.5,tn+0.8));c.tag.setAttribute('x',c.c[0]);c.tag.setAttribute('y',c.c[1]-c.dr-8);c.tag.setAttribute('opacity',tg);}
  }
}

// ================= SCENE 5 =================
const S5={};
(function(){
  S5.P=drawMap($('m5'));
  S5.east=['PL','CZ','SK','HU','SI','EE','LV','LT','RO','BG','HR'].map(i=>byIso[i]);
  S5.east.forEach((c,i)=>{c.t5=3.7+i*0.26;});
  S5.old=['AT','BE','DK','FI','FR','DE','GR','IE','IT','LU','NL','PT','ES','SE','CY','MT'].map(i=>byIso[i].id);
  S5.rings=S5.east.map(c=>el('circle',{cx:c.c[0],cy:c.c[1],r:0,fill:'none',stroke:'#0077cc','stroke-width':2,'vector-effect':'non-scaling-stroke'},$('fx5')));
  seed=11;
  S5.dots=D.inv.map(c=>({c,el:el('circle',{r:4,fill:COL[c.region]},$('fx5')),d:rnd()*0.5,a:rnd()*Math.PI*2,rr:Math.sqrt(rnd())*70}));
  S5.logo=logo($('logo5'),640,300,110);
})();
function r5(t){
  const zi=prog(t,2.9,3.9), zo=prog(t,7.1,8.0), z=1+2.6*zi*(1-zo);
  const fx=670,fy=150; // Europe focus
  const cx=640+(fx-640)*zi*(1-zo), cy=360+(fy-360)*zi*(1-zo);
  const tr=`translate(640,330) scale(${z}) translate(${-cx},${-cy+0})`;
  $('m5').setAttribute('transform',tr);
  $('m5').setAttribute('opacity',(0.35+0.65*prog(t,2.7,3.3))*(1-prog(t,9.0,9.6)));
  const world=prog(t,7.3,8.3);
  for(const id in S5.P){let f='#dfe4ea';const c=inv[id];
    if(S5.old.includes(id)) f=mix('#dfe4ea','#0077cc',prog(t,3.0,3.5));
    if(c&&c.t5) f=t<c.t5?mix('#dfe4ea','#b9d3e8',prog(t,3.0,3.5)):mix('#b9d3e8','#0077cc',prog(t,c.t5,c.t5+0.3));
    if(c&&world>0) f=mix(f,COL[c.region],world);
    setFill(S5.P[id],f);}
  S5.rings.forEach((r,i)=>{const c=S5.east[i];const q=lin(t,c.t5,c.t5+0.7);const p=`translate(640,330) scale(${z}) translate(${-cx},${-cy})`;r.setAttribute('transform',p);r.setAttribute('r',q>0&&q<1?(2+8*q):0);r.setAttribute('opacity',1-q);});
  // words
  $('t5a').style.opacity=prog(t,-0.1,0.3)*(1-prog(t,2.7,3.1));$('t5b').style.opacity=prog(t,1.15,1.5)*(1-prog(t,2.7,3.1));
  // dots to globe
  S5.dots.forEach(o=>{const k=prog(t,8.7+o.d,9.6+o.d);const x0=o.c.c[0],y0=o.c.c[1];const tx=640+Math.cos(o.a)*o.rr,ty=300+Math.sin(o.a)*o.rr;o.el.setAttribute('cx',x0+(tx-x0)*k);o.el.setAttribute('cy',y0+(ty-y0)*k);o.el.setAttribute('opacity',t<8.6?0:(1-prog(t,9.7,10.2)));o.el.setAttribute('r',3+Math.sqrt(o.c.gdp)*0.12);});
  const g=back(lin(t,9.5,10.1));S5.logo.place(t,1,lin(t,9.8,10.6),g);
  $('t5c').style.opacity=prog(t,9.9,10.4);
}

// ================= SCENE 6 =================
const S6={};
(function(){
  S6.logo=logo($('logo6'),640,250,120);
  const avs=[['M','#0077cc'],['S','#ff8c42'],['J','#ee1c25'],['A','#00a551'],['K','#e0b400'],['R','#005ea3'],['L','#ff8c42'],['T','#00a551'],['F','#ee1c25']];
  S6.av=avs.map(([l,c])=>{const d=document.createElement('div');d.className='av';d.style.background=c;d.textContent=l;$('avs6').appendChild(d);return d;});
})();
function r6(t){
  S6.logo.place(t,1,lin(t,-0.2,0.6),back(lin(t,-0.3,0.3)));
  $('t6a').style.opacity=prog(t,0.1,0.5);$('t6b').style.opacity=prog(t,1.2,1.6);
  const m=prog(t,2.7,3.3);$('man6').style.opacity=m;$('man6').style.transform=`translateY(${(1-m)*60}px)`;
  // camera on the real page: full, zoom on title at "ons plan", then scroll a little
  const zin=prog(t,4.5,5.1), zout=prog(t,5.6,6.6);
  const s=1+0.3*zin*(1-zout), x=147.7*zin*(1-zout), y=35.2*zin*(1-zout)+120*zout;
  $('mimg').style.transform=`scale(${s}) translate(${-x}px,${-y}px)`;
  const ov=prog(t,5.6,6.0);$('ov6').style.opacity=ov;$('ov6').style.transform=`translateX(-50%) translateY(${(1-ov)*30}px)`;
  S6.av.forEach((a,i)=>{const k=back(lin(t,5.75+i*0.25,6.1+i*0.25));a.style.transform=`scale(${k})`;a.style.opacity=k>0?1:0;});
  $('kn6').style.opacity=prog(t,7.3,7.7);
}

// ================= SCREENS 7-10 =================
const IC={feiten:'<circle cx="10.5" cy="10.5" r="5.5"/><path d="M15 15l4.5 4.5"/>',bijstellen:'<path d="M4 20h4L19 9l-4-4L4 16z"/><path d="M13.5 6.5l4 4"/>',stemmen:'<rect x="4" y="4" width="16" height="16" rx="3"/><path d="M8 12.5l3 3 5-6"/>',vervolg:'<path d="M5 21V4"/><path d="M5 4h11l-2 4 2 4H5"/>'};
const LAB={feiten:STR.phases[0],bijstellen:STR.phases[1],stemmen:STR.phases[2],vervolg:STR.phases[3]};
let pbCur=-1;
function phasebar(cur){if(cur===pbCur)return;pbCur=cur;const keys=['feiten','bijstellen','stemmen','vervolg'];let o='<ol class="gu-proposal-steps gu-phasebar" style="--steps:4">';
  keys.forEach((k,i)=>{const st=i==cur?'current':(i<cur?'done':'todo');const left=(st=='current'&&k!='vervolg')?'<span class="gu-proposal-steps__left">'+STR.left+'</span>':'';
  o+=`<li class="gu-proposal-steps__step gu-phasebar__step is-${st}"><span class="gu-phasebar__icon" id="pi${i}"><svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round">${IC[k]}</svg></span><span class="gu-phasebar__label"><span class="gu-proposal-steps__title">${LAB[k]}</span>${left}</span></li>`;});
  $('pb').innerHTML=o+'</ol>';}
const INS=STR.ins;
function camFit(id,smax){const e=$(id);let x=0,y=0,n=e;while(n&&n.id!=='cam'){x+=n.offsetLeft;y+=n.offsetTop;n=n.offsetParent;}const w=e.offsetWidth,h=e.offsetHeight;const s=Math.min(smax,1280/(w+80),720/(h+80));return [s,x+w/2-640/s,y+h/2-360/s];}
function cam(s,x,y){$('cam').style.transform=`scale(${s}) translate(${-x}px,${-y}px)`;}
function camMix(a,b,k){return [a[0]+(b[0]-a[0])*k,a[1]+(b[1]-a[1])*k,a[2]+(b[2]-a[2])*k];}
function show(id,o,dy){const e=$(id);e.style.opacity=o;e.style.display=o>0?'block':'none';if(dy!==undefined)e.style.transform=`translateY(${dy}px)`;}
function cursor(x,y,o,s){const c=$('cur');c.style.left=x+'px';c.style.top=y+'px';c.style.opacity=o;c.style.transform=`scale(${s||1})`;}
function rS(T){
  const t7=w(7,T-A[7]),t8=w(8,T-A[8]),t9=w(9,T-A[9]),t10=w(10,T-A[10]);
  const cur=t10>=-0.2?3:(t9>=-0.2?2:(t8>=-0.2?1:0));phasebar(cur);
  // pulse on new current icon
  const tc=[t7,t8,t9,t10][cur];const pi=$('pi'+cur);if(pi)pi.style.transform=`scale(${1+0.25*Math.sin(Math.PI*lin(tc,-0.2,0.5))})`;
  // camera keyframes [scale,x,y]
  const full=[1,0,0], bar=[1.1,58,70], low=[1.1,58,150], low2=[1.1,58,250];
  let c=full;
  if(cur==0){ c=camMix(full,bar,prog(t7,1.4,2.0)); c=camMix(c,camFit('fact7',1.55),prog(t7,2.9,3.5)); c=camMix(c,camFit('disc7',1.4),prog(t7,6.3,6.9)); c=camMix(c,low2,prog(t7,7.8,8.4)); }
  else if(cur==1){ c=camMix(low2,low,prog(t8,-0.3,0.3)); }
  else c=low;
  cam(...c);
  // phase 7 content
  show('ph7',cur==0?1:0);
  ['ln7','lg7'].forEach((id,i)=>{const ln=$(id);const L=ln.getTotalLength();ln.style.strokeDasharray=`${L*prog(t7,3.1+i*0.3,4.3+i*0.3)} ${L}`;});$('lnl').style.opacity=prog(t7,4.2,4.5);$('lgl').style.opacity=prog(t7,4.5,4.8);
  $('fact7').style.opacity=prog(t7,2.9,3.3);$('disc7').style.opacity=prog(t7,6.4,6.8);
  $('pa7').style.opacity=prog(t7,6.7,7.0);$('pl7').style.opacity=prog(t7,7.4,7.7);
  $('ea7').textContent=STR.agree+' '+Math.round(8*lin(t7,7.0,8.2));$('el7').textContent=STR.agree+' '+Math.round(5*lin(t7,7.8,8.6));
  // proposal card
  let py=640;
  if(cur==0) py=700-100*prog(t7,7.9,8.5); else if(cur==1) py=470;
  show('prop',cur==0?prog(t7,7.8,8.2):(cur==1?1:0)); $('prop').style.top=py+'px';
  $('pins').textContent=cur>=1?INS.slice(0,Math.round(INS.length*lin(t8,2.0,3.3))):'';
  $('aanp').style.boxShadow=cur==1&&t8>1.7&&t8<2.1?'0 0 0 4px rgba(0,119,204,.3)':'none';
  // phase 8: lucas highlight
  show('luc8',cur==1?prog(t8,1.75,2.1):0);
  // phase 9 vote
  show('vote9',cur==2?prog(t9,-0.2,0.2):0);
  const cl=t9>0.9;$('bv').className='btn'+(cl?' pri':'');$('ok9').style.opacity=prog(t9,1.05,1.35);
  if(cur==2){const cr=$('cam').getBoundingClientRect(),br=$('bv').getBoundingClientRect(),sc=c[0];const bx=(br.x+br.width*0.55-cr.x)/sc,by=(br.y+br.height*0.6-cr.y)/sc;const k=prog(t9,0.1,0.8);cursor(bx+260*(1-k),by+170*(1-k),lin(t9,0,0.2),t9>0.85&&t9<1.0?0.85:1);} else cursor(0,0,0);
  // phase 10
  show('res10',cur==3?prog(t10,-0.2,0.2):0);
  const b=prog(t10,0.2,1.4);$('bar10').style.width=(78*b)+'%';$('pct10').textContent=Math.round(78*b)+'%';
  const mi=prog(t10,3.5,4.0)*(1-prog(t10,5.2,5.5));show('man10',cur==3?mi:0,(1-prog(t10,3.5,4.0))*30);
  $('mi10').style.opacity=prog(t10,4.2,4.6);$('mi10').style.transform=`translateX(${(1-prog(t10,4.2,4.7))*-80}px)`;
  show('fol10',cur==3?prog(t10,5.5,5.9):0);
  $('f1').style.opacity=prog(t10,6.9,7.3);$('f2').style.opacity=prog(t10,7.8,8.2);
}

// ================= SCENE 11 =================
const S11={};
(function(){
  const g=$('g11');
  const P=STR.pairs,ini=x=>x[0].toUpperCase();const rows=[[[P[0][0],0.0,'#0077cc',ini(P[0][0])],[P[0][1],1.76,null],[P[0][2],2.3,'#ff8c42',ini(P[0][2])]],[['17',3.47,'#ee1c25','17'],[P[1][1],4.46,null],['90+',4.75,'#00a551','90']],[[P[2][0],5.9,'#e0b400',ini(P[2][0])],[P[2][1],7.57,null],[P[2][2],7.85,'#005ea3',ini(P[2][2])]]];
  S11.items=[];
  rows.forEach((r,ri)=>{const y=180+ri*120;const xs=[400,640,880];r.forEach(([w,tt,c,l],i)=>{const tx=el('text',{x:xs[i],y:y+14,'text-anchor':'middle','font-size':i==1?28:42,'font-weight':i==1?400:700,fill:i==1?'#5e6877':'#1a1a1a'},g);tx.textContent=w;if(i!=1)fit(tx,300);const it={tx,tt,c,x:xs[i],y,off:i==0?-190:190};if(c){it.ci=el('circle',{cx:xs[i]+it.off,cy:y,r:26,fill:c},g);it.cl=el('text',{x:xs[i]+it.off,y:y+8,'text-anchor':'middle','font-size':l.length>1?19:22,'font-weight':700,fill:'#fff'},g);it.cl.textContent=l;}S11.items.push(it);});});
  seed=5;S11.extra=[];for(let i=0;i<26;i++){const c=['#0077cc','#ff8c42','#ee1c25','#ffd60a','#00a551'][i%5];S11.extra.push({el:el('circle',{r:9,fill:c},g),x:80+rnd()*1120,y:60+rnd()*600,d:rnd()*0.4,a:rnd()*Math.PI*2,rr:Math.sqrt(rnd())*85});}
  S11.logo=logo($('logo11'),640,280,105);
})();
function r11(t){
  const W0=9.0; // "Iedereen is welkom"
  const out=prog(t,W0-0.1,W0+0.4);
  S11.items.forEach(it=>{const k=prog(t,it.tt-0.05,it.tt+0.3);it.tx.setAttribute('opacity',k*(1-out));
    if(it.ci){const kc=back(lin(t,it.tt,it.tt+0.35));const fly=prog(t,W0,W0+0.8);
      const bx=it.x+it.off,by=it.y;const ang=Math.atan2(by-280,bx-640);const tx=640+Math.cos(ang)*45,ty=280+Math.sin(ang)*45;
      const x=bx+(tx-bx)*fly,y=by+(ty-by)*fly;it.ci.setAttribute('cx',x);it.ci.setAttribute('cy',y);it.ci.setAttribute('r',26*kc*(1-0.4*fly));it.ci.setAttribute('opacity',(kc>0?1:0)*(1-prog(t,W0+0.8,W0+1.1)));
      it.cl.setAttribute('x',x);it.cl.setAttribute('y',y+8);it.cl.setAttribute('opacity',(kc>0.5?1:0)*(1-fly));}});
  S11.extra.forEach(o=>{const a=prog(t,W0-0.2+o.d,W0+0.1+o.d);const f=prog(t,W0+0.1+o.d,W0+0.9+o.d);const tx=640+Math.cos(o.a)*o.rr,ty=280+Math.sin(o.a)*o.rr;o.el.setAttribute('cx',o.x+(tx-o.x)*f);o.el.setAttribute('cy',o.y+(ty-o.y)*f);o.el.setAttribute('opacity',a*(1-prog(t,W0+0.9,W0+1.2)));});
  const g=back(lin(t,W0+0.75,W0+1.3));S11.logo.place(t,1,lin(t,W0+1.0,W0+1.7),g);
  const bk=back(lin(t,10.3,10.7));$('btn11').style.transform=`scale(${bk})`;$('btn11').style.opacity=bk>0?1:0;
  const click=t>11.5&&t<11.7;$('btn11').style.background=click?'#005ea3':'#0077cc';
  $('url11').style.opacity=prog(t,10.9,11.4);
  const ck=prog(t,10.8,11.5);const c=$('cur11');c.style.left=(900+(660-900)*ck)+'px';c.style.top=(690+(560-690)*ck)+'px';c.style.opacity=lin(t,10.7,10.9);c.style.transform=`scale(${click?0.85:1})`;
}

// ================= MASTER =================
const R={sc1:T=>r1(w(1,T-A[1])),sc2:T=>r2(w(2,T-A[2])),sc34:T=>r34(T<A[4]?w(3,T-A[3]):NL34+w(4,T-A[4])),sc5:T=>r5(w(5,T-A[5])),sc6:T=>r6(w(6,T-A[6])),scS:rS,sc11:T=>r11(w(11,T-A[11]))};
function render(T){
  for(const [id,s,e] of TL.G){const d=$(id);
    if(T>=s-0.001&&T<e){d.style.display='block';const fin=id=='sc1'?1:lin(T,s,s+0.3);const fout=id=='sc11'?1-lin(T,e-0.6,e):1-lin(T,e-0.3,e);d.style.opacity=Math.min(fin,fout);if(FITS.length)doFits();R[id](T);}
    else d.style.display='none';}
}
window.render=render;render(0);
