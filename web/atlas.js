'use strict';
// 即使排程停止，讀者開啟舊的靜態頁面時仍依交易日曆檢查；不猜測假日。
function dataWarnings(A, at=Date.now()){
  const messages=(A.health?.issues||[]).filter(i=>!['stale','calendar_unknown'].includes(i.code)).map(i=>i.message);
  // 台北 09:00 是 UTC 01:00。從這個分界回推一天，週五收盤在週六早上才到期。
  const due=new Date(at-25*3600000).toISOString().slice(0,10);
  for(const [venue,name] of [['TWSE','上市'],['TPEX','上櫃']]){
    const calendar=A.health?.calendar?.[venue]||{};
    let d=due,target=null;
    for(let i=0;i<366;i++){
      if(calendar[d]==null)break;
      if(calendar[d]){target=d;break}
      d=new Date(Date.parse(d+'T00:00:00Z')-86400000).toISOString().slice(0,10);
    }
    if(!target)messages.push(`${name}交易日曆不足，無法確認是否為最新資料；網站行情截至 ${A.day}。`);
    else {
      if(A.day<target)messages.push(`${name}行情應到 ${target}，網站仍顯示 ${A.day}。`);
      const feeds=venue==='TWSE'?[['N01','上市重大訊息']]:[['N02','上櫃重大訊息'],['F02','上櫃法人']];
      for(const [id,label] of feeds){
        const source=A.health?.sources?.[id];
        if(source?.state==='ok'&&source.data_day&&source.data_day<target)
          messages.push(`${label}應到 ${target}，目前 ${source.data_day}。`);
      }
    }
  }
  return [...new Set(messages)];
}
(async()=>{
const $=i=>document.getElementById(i),cv=$('cv'),g=cv.getContext('2d'),R=Math.PI/180,still=matchMedia('(prefers-reduced-motion:reduce)').matches;
const E=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
/* ---------- 資料 ---------- */
async function get(u){const r=await fetch(u,{cache:'no-store'});if(!r.ok)throw Error(u);return r.json()}
let A=window.TWP_ATLAS,G=window.TWP_GEO,demo=window.TWP_ROT,relief=new Image();
try{
  if(!A){for(const p of window.TWP_PUBLIC?['public']:['internal','public'])try{A=await get(`data/${p}/official/atlas.json`);break}catch(e){}G=await get('geo.json');
    if(!window.TWP_PUBLIC)try{const l=await get('data/internal/synthetic/latest.json'),s=await get('data/internal/synthetic/'+l.file);demo={names:Object.fromEntries(s.themes.map(t=>[t.id,t.name])),frames:s.frames.map(f=>[f.day,Object.fromEntries(Object.entries(f.t).map(([k,v])=>[k,v.totalG]))])}}catch(e){}}
  if(!A)throw 0;
}catch(e){$('pbody').innerHTML='<h2>還沒有資料</h2><p>請先執行 <code>python3 -m twpulse daily</code>。</p>';return}
relief.src=window.TWP_RELIEF||'relief.webp';relief.onload=()=>{dirty=true};
const P=[...A.rows,...A.out.map(o=>({...o,far:1,m:null}))],by={},tick={};
P.forEach((p,i)=>{p.ix=i;by[p.id]=p;if(p.t)tick[p.t]=p;if(p.lo!=null){p.vec=vec(p.lo,p.la)}p.on=1;p.al=1});
if(A.fs?.rel){const w=A.fs.who.map(w=>({w}));for(const [a,b,k] of A.fs.rel)A.edges.push([P[a].id,P[b].id,'supplies','',null,[],null,w[k]]);A.fs.rel=null}
const ORD=[...P].sort((a,b)=>(a.m||0)-(b.m||0));
const rank=A.rows.filter(p=>p.m).sort((a,b)=>b.m-a.m);
const S={},C={};                                       // S 供應商、C 客戶：id → [{p,e}]
for(const e of A.edges){(S[e[1]]??=[]).push({p:by[e[0]],e});(C[e[0]]??=[]).push({p:by[e[1]],e})}
const merge=l=>{const m=new Map;for(const x of l||[]){const o=m.get(x.p.id);o?o.es.push(x.e):m.set(x.p.id,{p:x.p,es:[x.e]})}return [...m.values()].sort((a,b)=>(b.p.m||0)-(a.p.m||0))};
const LS=e=>e[6]&&!e[5].length;                       // 只有 Refinitiv、沒有原文
const FS=e=>e[7]&&!e[5].length;                       // 只有 FactSet、沒有原文連結
const KIND={supplies:'供應',manufactures:'代工製造',adopts:'採用',platform:'系統夥伴',plan:'計畫'};
/* ---------- 格式 ---------- */
const num=(v,d=1)=>v==null?'—':(Math.abs(v)<.5*10**-d?'':v>0?'＋':v<0?'−':'')+Math.abs(v).toLocaleString('en-US',{minimumFractionDigits:d,maximumFractionDigits:d});
const pc=(v,d=1)=>v==null?'—':(Math.abs(v)<.5*10**-d?(0).toFixed(d):num(v,d))+'%',cls=v=>v>0.004?'up':v<-0.004?'dn':'mu',val=(v,f=pc)=>`<span class="n ${v==null?'mu':cls(v)}">${f(v)}</span>`;
/* 海外：不在台灣的公司。政府與國營事業在台灣，不算海外 */
const DOM={'台灣':1,'政府與國營':1},abroad=p=>!!p.far&&!DOM[p.k];
const period=p=>p?`${p.slice(0,4)} 年 ${+p.slice(5,7)} 月`:'未公告';
const revenueNote=()=>`比較月份為 ${period(A.revenue_period)}。${period(A.latest_revenue_period)}已有 ${A.latest_revenue_reported}／${A.revenue_total} 家公布。${A.revenue_period!==A.latest_revenue_period?'達半數後切換比較月份。':''}`;
const cap=m=>m==null?'—':m>=1e4?(m/1e4).toFixed(m>=1e5?1:2)+' 兆':Math.round(m).toLocaleString('en-US')+' 億';
/* ---------- 投影：同一顆球，從新竹街區一路拉到全球 ---------- */
function vec(lo,la){const a=lo*R,b=la*R;return [Math.cos(b)*Math.cos(a),Math.cos(b)*Math.sin(a),Math.sin(b)]}
let W=0,H=0,cx=0,cy=0,fw=0,fh=0,DPR=1,M=[];
const cam={lo:121,la:23.7,k:300};
function basis(){const a=cam.lo*R,b=cam.la*R,ca=Math.cos(a),sa=Math.sin(a),cb=Math.cos(b),sb=Math.sin(b);M=[-sa,ca,0,-sb*ca,-sb*sa,cb,cb*ca,cb*sa,sb]}
const pr=v=>[cx+cam.k*(M[0]*v[0]+M[1]*v[1]),cy-cam.k*(M[3]*v[0]+M[4]*v[1]+M[5]*v[2]),M[6]*v[0]+M[7]*v[1]+M[8]*v[2]];
const pts=(a)=>{const o=[];for(let i=0;i<a.length;i+=2)o.push(vec(a[i],a[i+1]));return o};
const geo={land:G.land.map(pts),county:G.county.map(pts),town:G.town.map(pts),world:G.world.map(pts),border:G.border.map(pts)};
const globeR=()=>Math.min(fw,fh)*.44;
const TW={lo:120.95,la:23.72};
const twK=()=>Math.min((W<=900?Math.max(120,fh-128):fh*.86)/(3.55*R),fw*.9/(2.3*R));
function size(){DPR=Math.min(2,devicePixelRatio||1);W=innerWidth;H=innerHeight;cv.width=W*DPR;cv.height=H*DPR;const mob=W<=900,ph=mob?(document.body.classList.contains('low')?92:H*.44):0;fw=mob?W:W-392;fh=H-ph;cx=fw/2;cy=mob?64+(fh-64-54)/2:(fh+40)/2;if(cy>fh)cy=fh/2;bubLayout();dirty=true}
let fly=null,dirty=true;
const ease=t=>t<.5?4*t*t*t:1-(-2*t+2)**3/2;
function go(t,ms=1300){
  t={lo:t.lo,la:Math.max(-80,Math.min(80,t.la)),k:Math.max(globeR()*.9,Math.min(420000,t.k))};
  if(still){Object.assign(cam,t);dirty=true;return}
  let d=t.lo-cam.lo;if(d>180)d-=360;if(d<-180)d+=360;
  const far=Math.hypot(d,t.la-cam.la)*R*Math.min(cam.k,t.k)/Math.min(fw,fh);
  fly={a:{...cam},b:t,d,t0:performance.now(),ms:ms+Math.min(900,far*160),hump:Math.min(1.6,far*.22)};
}
function fit(list,max=60000){                         // 讓所有點入鏡
  const v=list.filter(p=>p.vec);if(!v.length)return TW;
  let x=0,y=0,z=0;for(const p of v){x+=p.vec[0];y+=p.vec[1];z+=p.vec[2]}
  const f=v[0].vec;x+=f[0]*v.length*.12;y+=f[1]*v.length*.12;z+=f[2]*v.length*.12;
  const lo=Math.atan2(y,x)/R,la=Math.atan2(z,Math.hypot(x,y))/R,s={...cam};Object.assign(cam,{lo,la,k:1});basis();
  let mx=1e-6,my=1e-6,back=false;for(const p of v){const q=pr(p.vec);if(q[2]<.05)back=true;mx=Math.max(mx,Math.abs(q[0]-cx));my=Math.max(my,Math.abs(q[1]-cy))}
  Object.assign(cam,s);basis();
  return {lo,la,k:back?globeR():Math.min(max,(fw/2-70)/mx,(fh/2-(W<=900?60:90))/my)};
}
/* ---------- 顏色：光點 ---------- */
const LENS={c:['漲跌',p=>p.c,5],g:['營收年增',p=>p.comparison_yoy,60],fl:['法人買賣（上櫃）',p=>p.fl,2]};
if(A.est)LENS.ev=['預估修正',p=>p.e&&!p.e.thin?p.e.rev:null,5];
let lens='c';
const mix=(a,b,t)=>a.map((v,i)=>Math.round(v+(b[i]-v)*t)),IV=[186,190,190],UP=[200,50,43],DN=[23,128,90],GR=[150,154,155];
const RAMP=[];for(let i=-6;i<=6;i++)RAMP.push(mix(IV,i<0?DN:UP,Math.min(1,Math.abs(i)/4.2)));RAMP.push(GR);
const sprites=RAMP.map(c=>{const s=document.createElement('canvas');s.width=s.height=96;const x=s.getContext('2d'),q=x.createRadialGradient(48,48,0,48,48,48),t=c.join();q.addColorStop(0,`rgba(${t},.34)`);q.addColorStop(.2,`rgba(${t},.17)`);q.addColorStop(.5,`rgba(${t},.05)`);q.addColorStop(1,`rgba(${t},0)`);x.fillStyle=q;x.fillRect(0,0,96,96);return s});
function tint(){const [,f,mx]=LENS[lens];for(const p of P){const v=p.far?null:f(p);p.cl=v==null?13:Math.max(-6,Math.min(6,Math.round(Math.sign(v)*Math.sqrt(Math.abs(v)/mx)*6)))+6}dirty=true}
const css=(i,a=1)=>`rgba(${RAMP[i].join()},${a})`;
for(const p of P)p.r=p.far?3.2:.85+9.5*Math.pow((p.m||3)/550000,.37);
/* ---------- 泡泡：每顆泡泡由公司組成 ---------- */
const bub={all:false,cl:[]};
const asx=(v,u,m)=>Math.asinh(v/u)/Math.asinh(m/u);
const Yv=d=>lens==='ev'?d.ev:d.y,Ym=()=>lens==='ev'?0:(A.mid??0);
function bubLayout(){
  if(!fw)return;
  const was=new Map(A.rows.filter(p=>p.b).map(p=>[p,p.b])),wq=new Map(bub.cl.map(q=>[q.i,[q.x,q.y]]));
  const L=[...A.inds.entries()].filter(([,d])=>d.c!=null&&Yv(d)!=null).sort((a,b)=>b[1].a-a[1].a),use=bub.all?L:L.slice(0,W<=900?11:16);
  const x0=W<=900?20:78,x1=fw-(W<=900?14:34),y0=W<=900?104:128,y1=fh-(W<=900?70:100),area=(x1-x0)*(y1-y0),tot=use.reduce((s,[,d])=>s+d.a,0),K=Math.sqrt(area*(W<=900?.16:.175)/Math.PI/tot);
  const mx=Math.max(1,...use.map(([,d])=>Math.abs(d.c)))*1.12,my=Math.max(1,...use.map(([,d])=>Math.abs(Yv(d)-Ym())))*1.12,fx=v=>(x0+x1)/2+(x1-x0)/2*asx(v,mx/4,mx),fy=v=>(y0+y1)/2-(y1-y0)/2*asx(v-Ym(),my/4,my);
  for(const p of A.rows)p.b=null;
  bub.box={x0,x1,y0,y1,mx,my,fx,fy};bub.cl=[];
  for(const [i,d] of use){
    const c=A.rows.filter(p=>p.i===i&&p.a).sort((a,b)=>b.a-a.a).map(p=>({p,r:Math.max(1.1,K*Math.sqrt(p.a)*.93)+.5}));
    d3.packSiblings(c);const e=d3.packEnclose(c);
    bub.cl.push({i,d,c,ex:e.x,ey:e.y,r:e.r,tx:fx(d.c),ty:fy(Yv(d)),x:fx(d.c),y:fy(Yv(d))});
  }
  for(let n=0;n<420;n++){                               // 推開重疊，但拉著它們別離本來的位置太遠
    for(const a of bub.cl){a.x+=(a.tx-a.x)*.045;a.y+=(a.ty-a.y)*.045}
    for(let i=0;i<bub.cl.length;i++)for(let j=i+1;j<bub.cl.length;j++){const a=bub.cl[i],b=bub.cl[j];let dx=b.x-a.x,dy=b.y-a.y,q=Math.hypot(dx,dy)||1,o=a.r+b.r+(W<=900?15:29)-q;if(o>0){const wa=b.r*b.r/(a.r*a.r+b.r*b.r);dx/=q;dy/=q;a.x-=dx*o*wa*.6;a.y-=dy*o*wa*.6;b.x+=dx*o*(1-wa)*.6;b.y+=dy*o*(1-wa)*.6}}
    for(const a of bub.cl){a.x=Math.max(x0+a.r*.6,Math.min(x1-a.r,a.x));a.y=Math.max(y0+a.r,Math.min(y1-a.r,a.y))}
  }
  for(const q of bub.cl)for(const c of q.c)c.p.b=[q.x+c.x-q.ex,q.y+c.y-q.ey,c.r-.5];
  bub.tw=null;
  if(!still&&st.mode==='bub'&&st.mt===1&&bub.key!==undefined&&bub.key!==lens+bub.all){          // 換縱軸時泡泡滑過去，不是跳過去
    bub.tw={t0:performance.now(),p:A.rows.filter(p=>p.b).map(p=>[p,was.get(p)||[p.b[0],p.b[1],0],p.b]),q:bub.cl.map(q=>[q,wq.get(q.i)||[q.x,q.y],[q.x,q.y]])};slide(performance.now())}
  bub.key=lens+bub.all;
}
function slide(now){const t=Math.min(1,(now-bub.tw.t0)/900),e=ease(t),m=(a,b)=>a+(b-a)*e;for(const [p,a,b] of bub.tw.p)p.b=a.map((v,i)=>m(v,b[i]));for(const [q,a,b] of bub.tw.q){q.x=m(a[0],b[0]);q.y=m(a[1],b[1])}if(t===1)bub.tw=null}
/* ---------- 狀態 ---------- */
const st={mode:'map',mt:0,mv:0,sel:null,t0:0,sup:[],cus:[],trail:[],wide:false,ind:null,list:'m',src:'all',more:false,hover:null,intro:still?1:0,path:null,rot:{f:0,play:false,sp:1,pick:null}};
const arcs=[];let rl=-1;
function buildArcs(){
  arcs.length=0;if(!st.sel)return;const c=st.sel;let k=0;
  for(const [l,s] of [[st.sup,0],[st.cus,1]])for(const x of l){if(!x.p.vec||!c.vec||x.p===c)continue;
    const a=s?c.vec:x.p.vec,b=s?x.p.vec:c.vec,dot=Math.max(-1,Math.min(1,a[0]*b[0]+a[1]*b[1]+a[2]*b[2])),w=Math.acos(dot);if(w<1e-6)continue;
    let n=[a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]];const nl=Math.hypot(...n)||1;n=n.map(v=>v/nl);
    const near=w<.1,h=((x.p.ix*37)%17)/17,bl=near?(.10+.16*h)*(s?-1:1)*(n[0]*.857+n[1]*.515>0?1:-1):0,N=near?22:Math.max(26,Math.round(w*46)),q=[],sw=Math.sin(w)||1;
    for(let i=0;i<=N;i++){const t=i/N,u=Math.sin((1-t)*w)/sw,v=Math.sin(t*w)/sw,z=Math.sin(Math.PI*t),up=1+(near?0:.10*w*z),o=bl*w*z;q.push([(a[0]*u+b[0]*v+n[0]*o)*up,(a[1]*u+b[1]*v+n[1]*o)*up,(a[2]*u+b[2]*v+n[2]*o)*up])}
    arcs.push({q,s,p:x.p,plan:x.es.every(e=>e[2]==='plan'),ls:x.es.every(LS)?x.es[0][6].s:x.es.every(FS)?72:0,dl:Math.min(700,k++*22),h})}
}
/* ---------- 繪圖 ---------- */
const FT='"Noto Sans TC","PingFang TC","Noto Sans CJK TC",sans-serif',FN='"Noto Sans TC","Noto Sans TC","Noto Sans CJK TC",sans-serif';
function ringPath(r){let on=false,s=0;for(const v of r){let q=pr(v);if(q[2]<0){const m=Math.hypot(q[0]-cx,q[1]-cy)||1;q=[cx+(q[0]-cx)/m*cam.k,cy+(q[1]-cy)/m*cam.k];s++}on?g.lineTo(q[0],q[1]):g.moveTo(q[0],q[1]);on=true}return s<r.length}
/* 大陸填色：背面的點壓到地平線上，沿弧線走，不走直線；整塊繞過背面時，填的是曲線到地平線之間 */
function landPath(r,raw){
  let n=0,w=0,p=null;const TAU=Math.PI*2,k=cam.k;
  for(const v of r){const q=pr(v),h=q[2]<0,a=Math.atan2(q[1]-cy,q[0]-cx);if(!h)n++;
    if(p){let d=a-p.a;d-=TAU*Math.round(d/TAU);w+=d;if(h&&p.h)for(let i=1,m=Math.ceil(Math.abs(d)/.05);i<m;i++)g.lineTo(cx+k*Math.cos(p.a+d*i/m),cy+k*Math.sin(p.a+d*i/m))}
    const x=h?cx+k*Math.cos(a):q[0],y=h?cy+k*Math.sin(a):q[1];p?g.lineTo(x,y):g.moveTo(x,y);p={a,h}}
  if(!n)return false;g.closePath();
  if(Math.round(w/TAU)){let c=false;const X=((cam.lo+540)%360)-180,Y=cam.la;for(let i=0,j=raw.length-2;i<raw.length;j=i,i+=2)if((raw[i+1]>Y)!==(raw[j+1]>Y)&&X<(raw[j]-raw[i])*(Y-raw[i+1])/(raw[j+1]-raw[i+1])+raw[i])c=!c;if(!c){g.moveTo(cx+k,cy);g.arc(cx,cy,k,0,TAU)}}
  return true}
function line(r){let on=false;for(const v of r){const q=pr(v);if(q[2]<0){on=false;continue}on?g.lineTo(q[0],q[1]):g.moveTo(q[0],q[1]);on=true}}
function drawMap(al,now){
  g.globalAlpha=al;const gr=cam.k,near=Math.min(1,Math.max(0,(Math.log(cam.k)-Math.log(2200))/1.1)),sea=g.createRadialGradient(cx-fw*.15,cy-fh*.2,0,cx,cy,Math.max(fw,fh)*.85);
  if(gr<Math.hypot(fw,fh)){const h=g.createRadialGradient(cx,cy,gr*.97,cx,cy,gr*1.13);h.addColorStop(0,'rgba(70,80,84,.22)');h.addColorStop(1,'rgba(70,80,84,0)');g.fillStyle=h;g.beginPath();g.arc(cx,cy,gr*1.13,0,7);g.fill()}
  sea.addColorStop(0,'#eceeec');sea.addColorStop(1,'#cdd1d1');g.fillStyle=sea;g.beginPath();g.arc(cx,cy,Math.min(gr,1e6),0,7);if(gr<Math.hypot(W,H)*1.2)g.fill();else g.fillRect(0,0,W,H);
  if(near<1){g.globalAlpha=al*(1-near)*.5;g.strokeStyle='#bcc2c2';g.lineWidth=.6;g.beginPath();for(let a=-180;a<180;a+=20)line(Array.from({length:33},(_,i)=>vec(a,-80+i*5)));for(let b=-60;b<=60;b+=20)line(Array.from({length:73},(_,i)=>vec(-180+i*5,b)));g.stroke()}
  g.globalAlpha=al;g.fillStyle=`rgb(${mix([247,247,244],[226,228,226],near)})`;for(const [wi,r] of geo.world.entries()){let v=false;for(let i=0;i<r.length&&!v;i+=3){const q=pr(r[i]);v=q[2]>-.05&&q[0]>-400&&q[0]<W+400&&q[1]>-400&&q[1]<H+400}if(!v&&cam.k>9000)continue;g.beginPath();if(landPath(r,G.world[wi])){g.fill('evenodd');if(near>.2){g.strokeStyle='rgba(60,70,74,.2)';g.lineWidth=.8;g.stroke()}}}
  if(cam.k<9000){g.globalAlpha=al*.6;g.strokeStyle='#a9b0b1';g.lineWidth=.6;g.beginPath();geo.border.forEach(line);g.stroke()}
  if(near>0){
    g.globalAlpha=al*near;g.save();g.beginPath();geo.land.forEach(ringPath);g.shadowColor='rgba(40,50,55,.5)';g.shadowBlur=22*DPR;g.fillStyle='#f4f4f1';g.fill();g.shadowBlur=0;g.clip();
    if(relief.naturalWidth&&Math.abs(cam.lo-121)<12){const [w,e,n,s]=G.bbox,N=48,ih=relief.naturalHeight/N;for(let i=0;i<N;i++){const la=n-(n-s)*i/N,l2=n-(n-s)*(i+1)/N,a=pr(vec(w,la)),b=pr(vec(e,la)),c=pr(vec((w+e)/2,l2)),m=pr(vec((w+e)/2,la));if(c[1]<-20||m[1]>H+20)continue;g.drawImage(relief,0,i*ih,relief.naturalWidth,ih,a[0],m[1],b[0]-a[0],c[1]-m[1]+1)}}
    g.restore();g.globalAlpha=al*near;g.lineJoin='round';g.strokeStyle='rgba(104,112,114,.75)';g.lineWidth=1;g.beginPath();geo.land.forEach(line);g.stroke();
    g.strokeStyle='rgba(60,70,74,.24)';g.lineWidth=.8;g.beginPath();geo.county.forEach(line);g.stroke();
    const t=Math.min(1,Math.max(0,(cam.k-26000)/22000));if(t){g.globalAlpha=al*t;g.strokeStyle='rgba(60,70,74,.16)';g.beginPath();geo.town.forEach(line);g.stroke()}
  }
  g.globalAlpha=1;
}
const CITY=[['基隆',121.74,25.13],['臺北',121.545,25.03],['桃園',121.25,24.93],['新竹',121.03,24.70],['苗栗',120.86,24.52],['臺中',120.80,24.20],['彰化',120.48,23.98],['南投',120.95,23.85],['雲林',120.38,23.70],['嘉義',120.50,23.42],['臺南',120.32,23.12],['高雄',120.55,22.90],['屏東',120.62,22.50],['宜蘭',121.65,24.62],['花蓮',121.38,23.85],['臺東',121.02,22.90]];
function drawArcs(al,now){
  const el=now-st.t0;g.lineCap='round';
  for(const a of arcs){
    const t=still?1:Math.max(0,Math.min(1,(el-250-a.dl)/900)),c=a.s?'168,102,14':'36,92,146',hot=st.hover===a.p||st.path===a.p,dim=(st.hover&&st.hover.vec&&!hot&&arcs.some(z=>z.p===st.hover))||st.path&&!hot;if(!t)continue;
    const n=a.q.length-1,e=ease(t)*n,rev=!a.s;let on=false,last=null;g.beginPath();
    for(let i=0;i<=Math.ceil(e);i++){const j=rev?n-i:i;let v=a.q[j];if(i>e){const o=a.q[rev?n-i+1:i-1],f=e-i+1;v=o.map((x,k)=>x+(v[k]-x)*f)}const q=pr(v);if(q[2]<0&&Math.hypot(q[0]-cx,q[1]-cy)<cam.k){on=false;continue}on?g.lineTo(q[0],q[1]):g.moveTo(q[0],q[1]);on=true;last=q}
    g.setLineDash(a.ls?[6,5]:a.plan?[1,6]:[]);g.globalAlpha=al*(dim?.12:1)*(a.ls?.3+.6*(a.ls-40)/60:1);g.strokeStyle=`rgba(${c},.16)`;g.lineWidth=hot?9:5;g.stroke();g.strokeStyle=`rgba(${c},${hot?1:.72})`;g.lineWidth=hot?2.6:1.25;g.stroke();
    if(t===1&&!still&&!a.ls)for(let k=0;k<2;k++){const u=((now/2600+a.h+k/2)%1)*n,i=Math.floor(u),v=a.q[i].map((x,m)=>x+(a.q[Math.min(n,i+1)][m]-x)*(u-i)),q=pr(v);if(q[2]<0&&Math.hypot(q[0]-cx,q[1]-cy)<cam.k)continue;g.fillStyle=`rgba(${c},.95)`;g.beginPath();g.arc(q[0],q[1],hot?3:2,0,7);g.fill()}
  }
  g.setLineDash([]);g.globalAlpha=1;
}
function drawBubFrame(al){
  const b=bub.box;if(!b||al<=0)return;g.globalAlpha=al;const X=b.fx(0),Y=b.fy(Ym()),mob=W<=900,E1=lens==='ev'?'預估上修':'營收較快',E2=lens==='ev'?'預估下修':'營收較慢';
  g.fillStyle='rgba(200,50,43,.05)';g.fillRect(X,b.y0,b.x1-X,Y-b.y0);g.strokeStyle='#8b9294';g.lineWidth=1;g.beginPath();g.moveTo(X,b.y0-8);g.lineTo(X,b.y1+8);g.moveTo(b.x0,Y);g.lineTo(b.x1,Y);g.stroke();
  g.fillStyle='#50585b';g.font=`500 ${mob?12:14}px ${FT}`;g.textAlign='left';g.fillText(E1+'、股價跌',b.x0,b.y0-26);g.fillText(E2+'、股價跌',b.x0,b.y1+20);g.textAlign='right';g.fillText(E1+'、股價漲',b.x1,b.y0-26);g.fillText(E2+'、股價漲',b.x1,b.y1+20);
  if(!mob){g.textAlign='center';g.fillText('當日漲跌（成交額加權） →',X,b.y1+20);g.save();g.translate(30,Y);g.rotate(-Math.PI/2);g.fillText(lens==='ev'?'明年獲利預估，30 天修正 →':`${period(A.revenue_period)}營收年增中位數 →`,0,0);g.restore();g.textAlign='left';g.font=`500 13px ${FN}`;g.fillText(lens==='ev'?'沒有修正':`全市場中位 ${pc(A.mid)}`,b.x0+2,Y-7)}
  for(const q of bub.cl){const on=st.ind===q.i;g.beginPath();g.arc(q.x,q.y,q.r+3,0,7);g.fillStyle=on?'rgba(27,31,34,.10)':'rgba(27,31,34,.045)';g.fill();g.strokeStyle=on?'#1b1f22':'rgba(27,31,34,.28)';g.lineWidth=on?2:1;g.stroke()}
  g.globalAlpha=1;
}
function drawBubLabels(al){
  if(al<=.6)return;g.globalAlpha=(al-.6)/.4;g.textAlign='center';const used=[];
  for(const q of bub.cl){const big=q.r>46,fs=big?16:13;
    for(const c of q.c.slice(0,26)){const p=c.p,nm=p.n.replace(/(-KY|\*)$/,'');if(p.b[2]<13)continue;const f=Math.min(15,p.b[2]*1.75/Math.max(2,nm.length));if(f<9)continue;g.font=`700 ${f}px ${FT}`;g.fillStyle=p.cl<13&&Math.abs(p.cl-6)>2?'#fff':'#1b1f22';g.fillText(nm,p.b[0],p.b[1]+(p.b[2]>22?-1:f*.35));if(p.b[2]>22){g.font=`700 ${f*.85}px ${FN}`;g.fillText(lens==='ev'?(p.e&&!p.e.thin?pc(p.e.rev):'—'):pc(p.c),p.b[0],p.b[1]+f*.95)}}
    g.font=`900 ${fs}px ${FT}`;const t=q.d.n+'  '+pc(lens==='ev'?q.d.ev:q.d.c),w=g.measureText(t).width+14,lx=Math.max(w/2+4,Math.min(fw-w/2-4,q.x)),hitb=v=>used.some(k=>lx-w/2<k[2]&&lx+w/2>k[0]&&v-11<k[3]&&v+11>k[1]);let y=q.y-q.r-(big?14:12);if(hitb(y)){const z=q.y+q.r+13;if(!hitb(z))y=z;else{q.lab=null;continue}}used.push([lx-w/2,y-11,lx+w/2,y+11]);q.lab=[lx-w/2,y-11,lx+w/2,y+11];g.fillStyle='rgba(243,243,240,.92)';g.beginPath();g.roundRect(lx-w/2,y-11,w,22,6);g.fill();g.fillStyle=st.ind===q.i?'#1b1f22':'#1b1f22';g.fillText(t,lx,y+fs*.36)}
  g.globalAlpha=1;
}
/* 輪動：有正式歷史就用正式，沒有就用合成示範 */
const ROT=A.frames?.frames?.length?{real:true,...A.frames}:demo?{real:false,...demo}:null;
function rotBox(){const m=W<=900;return {x0:m?34:80,x1:fw-(m?14:40),y0:m?84:110,y1:fh-(m?96:120)}}
function drawRot(al){
  if(!ROT||al<=0)return;g.globalAlpha=al;const b=rotBox(),F=ROT.frames,ids=Object.keys(ROT.names),X0=(b.x0+b.x1)/2,Y0=(b.y0+b.y1)/2,all=F.flatMap(f=>ids.map(i=>f[1][i])).filter(v=>v?.[2]!=null),mx=Math.max(...all.map(v=>Math.abs(v[1])))*1.12,my=Math.max(...all.map(v=>Math.abs(v[2])))*1.12,mz=Math.max(...all.map(v=>Math.abs(v[3])));
  const X=v=>X0+((b.x1-b.x0)/2-rm*.8)*asx(v,mx/8,mx),Y=v=>Y0-((b.y1-b.y0)/2-rm*.8)*asx(v,my/8,my),rm=Math.min(58,(b.x1-b.x0)/11);
  g.fillStyle='rgba(200,50,43,.05)';g.fillRect(X0,b.y0,b.x1-X0,Y0-b.y0);g.fillStyle='rgba(23,128,90,.05)';g.fillRect(b.x0,Y0,X0-b.x0,b.y1-Y0);g.strokeStyle='#8b9294';g.lineWidth=1;g.beginPath();g.moveTo(X0,b.y0);g.lineTo(X0,b.y1);g.moveTo(b.x0,Y0);g.lineTo(b.x1,Y0);g.stroke();
  const m=W<=900;g.font=`700 ${m?13:16}px ${FT}`;g.fillStyle='#50585b';g.textAlign='left';g.fillText('賣壓放緩',b.x0+4,b.y0+18);g.fillText('加速流出',b.x0+4,b.y1-8);g.textAlign='right';g.fillStyle='#c8322b';g.fillText('加速流入',b.x1-4,b.y0+18);g.fillStyle='#50585b';g.fillText('買盤放緩',b.x1-4,b.y1-8);g.font=`500 ${m?12:14}px ${FT}`;g.textAlign='center';g.fillText('← 五日賣超　　五日買超 →',X0,b.y1+20);
  if(!ROT.real){g.save();g.globalAlpha=al*.13;g.fillStyle='#1b1f22';g.font=`900 ${m?44:88}px ${FT}`;g.textAlign='center';g.translate(X0,Y0);g.rotate(-.22);g.fillText('示範資料',0,24);g.restore();g.globalAlpha=al}
  const f=st.rot.f,i0=Math.floor(f),i1=Math.min(F.length-1,i0+1),u=f-i0,at=(id,k)=>{const v=F[Math.max(0,Math.min(F.length-1,k))][1][id];return v?.[2]==null?null:[X(v[1]),Y(v[2]),v]};
  st.rot.hit=[];
  const L=ids.map(id=>{const a=at(id,i0),c=at(id,i1);if(!a||!c)return null;const e=ease(u),z=Math.abs(a[2][3]+(c[2][3]-a[2][3])*e);return {id,x:a[0]+(c[0]-a[0])*e,y:a[1]+(c[1]-a[1])*e,v:a[2][1]+(c[2][1]-a[2][1])*e,yv:a[2][2]+(c[2][2]-a[2][2])*e,r:Math.max(17,rm*Math.sqrt(z/mz))}}).filter(Boolean).sort((a,b)=>b.r-a.r);
  for(const q of L){const pk=st.rot.pick===q.id,dim=st.rot.pick&&!pk;const c=q.v>0?(q.yv>0?'200,50,43':'168,102,14'):(q.yv>0?'120,128,130':'23,128,90');
    if(!dim){g.beginPath();let on=false;for(let k=Math.max(0,i0-(pk?20:4));k<=i0;k++){const t=at(q.id,k);if(!t)continue;on?g.lineTo(t[0],t[1]):g.moveTo(t[0],t[1]);on=true}g.lineTo(q.x,q.y);g.strokeStyle=`rgba(${c},${pk?.8:.3})`;g.lineWidth=pk?2.5:1.5;g.stroke()}
    g.globalAlpha=al*(dim?.25:1);const h=g.createRadialGradient(q.x-q.r*.3,q.y-q.r*.35,q.r*.1,q.x,q.y,q.r);h.addColorStop(0,`rgba(${c},.78)`);h.addColorStop(1,`rgba(${c},.34)`);g.fillStyle=h;g.beginPath();g.arc(q.x,q.y,q.r,0,7);g.fill();g.strokeStyle=pk?'#1b1f22':`rgba(${c},.95)`;g.lineWidth=pk?3:1.5;g.stroke();
    g.fillStyle='#fff';g.textAlign='center';const nm=ROT.names[q.id].replace('合成','');g.font=`700 ${Math.min(15,Math.max(12,q.r*.42))}px ${FT}`;g.fillText(nm,q.x,q.y+(q.r>24?-1:4));if(q.r>24){g.font=`700 ${Math.min(14,q.r*.36)}px ${FN}`;g.fillText(num(q.v/1e8,0)+' 億',q.x,q.y+15)}
    st.rot.hit.push(q);g.globalAlpha=al}
  g.globalAlpha=1;
}
function drawPoints(now){
  const mt=st.mt,sc=Math.max(.72,Math.min(2.1,(cam.k/12000)**.30)),el=now-st.t0,near=cam.k>1500;
  const seld=st.sel&&st.mode==='map',set=st.set;
  g.globalCompositeOperation='source-over';
  for(const p of P){
    if(!p.vec&&(!p.b||mt<=0)){p.x=null;continue}
    let q=p.vec?pr(p.vec):[p.b[0],p.b[1],1];const e=mt<=0?0:mt>=1?1:ease(Math.max(0,Math.min(1,mt*1.55-(p.ix%97)/97*.55)));
    if(q[2]<0&&e<.02){p.x=null;continue}
    let x=q[0],y=q[1],r=p.r*sc,al=1;
    if(p.far){if(!(seld&&set.has(p))&&p!==st.sel){p.x=null;continue}al=1-e}
    if(seld&&!set.has(p))al=.13;
    if(st.ind!=null&&!seld&&mt<.5&&p.i!==st.ind)al=.07;
    if(!near&&!p.far&&!seld)al*=Math.max(0,(cam.k-700)/800);
    if(st.intro<1&&!p.far)al*=Math.max(0,Math.min(1,st.intro*2.4-(25.4-(p.la??25))/3.6*1.3));
    if(e>0){if(p.b)al+=(1-al)*e;if(p.b){const lift=Math.sin(e*Math.PI)*60*((p.ix%7)/7-.2);x+=(p.b[0]-x)*e;y+=(p.b[1]-y)*e-lift;r+=(p.b[2]-r)*e;if(!p.vec)al=e}else al*=1-Math.min(1,e*2)}
    if(st.mode==='rot')al*=1-st.mr;
    p.x=al>.03?x:null;p.y=y;p.sr=r;p.sa=al;if(p.x==null||x<-60||x>W+60||y<-60||y>H+60)continue;
    if(e<1){const s=Math.max(5,r*(p.far?5:6.4));g.globalAlpha=al*(1-e)*(p.m>1000||p.far?1:.75);g.drawImage(sprites[p.far?6:p.cl],x-s,y-s,s*2,s*2)}
  }
  g.globalCompositeOperation='source-over';
  if(mt<1)for(const p of ORD){if(p.x==null)continue;g.globalAlpha=p.sa*(1-mt);g.fillStyle=css(p.far?6:p.cl);g.beginPath();g.arc(p.x,p.y,Math.max(.9,p.sr*.8),0,7);g.fill()}
  if(mt>0)for(const p of A.rows){if(p.x==null||!p.b)continue;const e=ease(Math.max(0,Math.min(1,mt*1.55-(p.ix%97)/97*.55)));if(!e)continue;g.globalAlpha=e*p.sa*(st.ind!=null&&p.i!==st.ind?.3:1);g.fillStyle=css(p.cl);g.beginPath();g.arc(p.x,p.y,Math.max(.8,p.sr),0,7);g.fill()}
  if(seld&&mt<.5){
    for(const p of set){if(p.x==null)continue;const s=st.sset.has(p),c=p===st.sel?'27,31,34':s?'36,92,146':'168,102,14',r=Math.max(4,p.sr)+(p===st.sel?5:3);g.globalAlpha=p.sa;g.strokeStyle=`rgba(${c},.95)`;g.lineWidth=p===st.sel?2.4:1.5;g.beginPath();g.arc(p.x,p.y,r,0,7);g.stroke()}
    const p=st.sel;if(p.x!=null&&!still){const u=(el/1900)%1;g.globalAlpha=(1-u)*.8;g.strokeStyle='#1b1f22';g.lineWidth=1.5;g.beginPath();g.arc(p.x,p.y,12+u*46,0,7);g.stroke()}
  }
  if(st.hover?.x!=null&&st.mode!=='rot'){g.globalAlpha=1;g.strokeStyle='#1b1f22';g.lineWidth=2;g.beginPath();g.arc(st.hover.x,st.hover.y,Math.max(5,st.hover.sr)+3,0,7);g.stroke()}
  g.globalAlpha=1;
}
const boxes=[];
function put(x,y,t,o={}){const f=o.f||13;g.font=`${o.w||500} ${f}px ${FT}`;const w=g.measureText(t).width,try_=[[x+(o.r||0)+6,y,0],[x-(o.r||0)-6-w,y,0],[x-w/2,y-(o.r||0)-f*.9,0],[x-w/2,y+(o.r||0)+f*.95,0]];
  for(const [a,b] of o.c?[[x-w/2,y]]:try_){const q=[a-3,b-f*.62,a+w+3,b+f*.62];if(q[0]<4||q[2]>fw-4||q[1]<54||q[3]>fh-6||boxes.some(k=>q[0]<k[2]&&q[2]>k[0]&&q[1]<k[3]&&q[3]>k[1]))continue;boxes.push(q);g.globalAlpha=o.a??1;g.textAlign='left';g.lineJoin='round';g.lineWidth=3.5;g.strokeStyle='rgba(243,243,240,.94)';g.strokeText(t,a,b+f*.36);g.fillStyle=o.k||'#1b1f22';g.fillText(t,a,b+f*.36);g.globalAlpha=1;return true}return false}
function labels(){
  boxes.length=0;const a=1-st.mt*2;if(a<=0||st.mode==='rot'&&st.mr>.4)return;const seld=st.sel&&st.mode==='map';
  for(const e of [$('hud'),$('trail'),$('tools')]){if(e.hidden)continue;const r=e.getBoundingClientRect();boxes.push([r.left,r.top,r.right,r.bottom])}
  if(seld){if(st.sel.x!=null)put(st.sel.x,st.sel.y,st.sel.n,{f:19,w:900,k:'#1b1f22',r:Math.max(6,st.sel.sr)+5,a});let n=0;const mob=W<=900;for(const p of [...st.set].sort((x,y)=>(y.far?1:0)-(x.far?1:0)||(y.m||0)-(x.m||0))){if(p===st.sel||p.x==null||n>=(mob?14:44))continue;if(put(p.x,p.y,p.n,{f:mob?12:14,k:st.sset.has(p)?'#1f4f7c':'#80500c',w:700,r:Math.max(4,p.sr)+3,a}))n++}}
  if(!seld&&cam.k>4200&&st.intro>.8){let n=0;const L=st.ind!=null?rank.filter(p=>p.i===st.ind):rank,mx=W<=900?16:Math.min(70,24+cam.k/5000);for(const p of L){if(n>=mx)break;if(p.x==null||p.x<0||p.x>fw||p.y<0||p.y>fh)continue;if(put(p.x,p.y,p.n,{f:p.m>10000?15:13,w:p.m>10000?700:500,r:Math.max(3,p.sr)+2,a}))n++}}
  if(cam.k>4200){const f=Math.min(1,(cam.k-4200)/3000);for(const [t,lo,la] of CITY){const q=pr(vec(lo,la));if(q[0]>0&&q[0]<fw)put(q[0],q[1],t,{f:cam.k>40000?15:12.5,k:'#5f686b',a:a*f*(seld?.4:.62),c:1})}}
}
let last=performance.now();
function frame(now){
  const dt=Math.min(60,now-last);last=now;let busy=false;
  if(fly){const t=Math.min(1,(now-fly.t0)/fly.ms),e=ease(t);cam.lo=fly.a.lo+fly.d*e;cam.la=fly.a.la+(fly.b.la-fly.a.la)*e;cam.k=Math.exp(Math.log(fly.a.k)+(Math.log(fly.b.k)-Math.log(fly.a.k))*e-fly.hump*Math.sin(Math.PI*t)**2);if(t===1)fly=null;busy=true}
  const want=st.mode==='bub'?1:0,wr=st.mode==='rot'?1:0;st.mr??=0;
  if(st.mt!==want){st.mt=still?want:Math.max(0,Math.min(1,st.mt+Math.sign(want-st.mt)*dt/1300));busy=true}
  if(st.mr!==wr){st.mr=still?wr:Math.max(0,Math.min(1,st.mr+Math.sign(wr-st.mr)*dt/500));busy=true}
  if(st.intro<1){st.intro=Math.min(1,st.intro+dt/2600);busy=true}
  if(st.mode==='rot'&&st.rot.play&&ROT){st.rot.f+=dt/1000*st.rot.sp*1.1;if(st.rot.f>=ROT.frames.length-1){st.rot.f=ROT.frames.length-1;st.rot.play=false;player()}sync();busy=true}
  if(bub.tw){slide(now);busy=true}
  if(st.sel&&st.mode==='map'&&!still)busy=true;
  if(busy||dirty){dirty=false;basis();g.setTransform(DPR,0,0,DPR,0,0);g.fillStyle='#dcdedc';g.fillRect(0,0,W,H);
    const ma=(1-Math.min(1,st.mt*1.5))*(1-st.mr);if(ma>0)drawMap(ma,now);
    if(st.mt>0)drawBubFrame(st.mt*(1-st.mr));if(st.sel&&ma>0)drawArcs(ma,now);
    if(st.mr<1)drawPoints(now);if(st.mt>0&&st.mr<.5)drawBubLabels(st.mt);if(st.mr>0)drawRot(st.mr);labels()}
  requestAnimationFrame(frame);
}
/* ---------- 選取 ---------- */
function select(p,o={}){
  if(!p)return;if(p!==st.sel)st.more=false;
  if(p.i!=null)st.ind=null;st.sel=p;st.path=null;st.hover=null;st.t0=performance.now();const by_=l=>(l||[]).filter(x=>st.src==='doc'?x.e[5].length:st.src==='ls'?x.e[6]:st.src==='fs'?x.e[7]:1);st.sup=merge(by_(S[p.id]));st.cus=merge(by_(C[p.id])).filter(x=>!st.sup.some(s=>s.p===x.p));
  st.sset=new Set(st.sup.map(x=>x.p));st.set=new Set([p,...st.sup.map(x=>x.p),...st.cus.map(x=>x.p)]);
  if(o.keep!=null)st.trail=st.trail.slice(0,o.keep+1);else if(st.trail.at(-1)!==p){st.trail.push(p);if(st.trail.length>5)st.trail.shift()}
  buildArcs();if(st.mode!=='map')mode('map',1);
  const all=[p,...st.sup.map(x=>x.p),...st.cus.map(x=>x.p)].filter(x=>x.vec),home=all.filter(x=>x===p||!abroad(x));
  st.wide=!!o.wide||abroad(p);
  const la=home.map(x=>x.la),span=Math.max(...la)-Math.min(...la);
  if(p.vec)go(st.wide?fit(all):all.length<2?{lo:p.lo,la:p.la,k:46000}:span>1.4?{...TW,k:twK()}:fit(home,70000),1500);
  hud();crumbs();company(p);sheet('mid');if(!o.nohash)hash('co-'+(p.t||p.id));dirty=true;
}
function clear(){st.sel=null;st.trail=[];st.path=null;arcs.length=0;$('hud').hidden=$('trail').hidden=true;dirty=true}
function home(){clear();st.ind=null;if(st.mode==='map')go({...TW,k:twK()});homePanel();hash(st.mode==='map'?'map':st.mode==='bub'?'bubble':'flow')}
let hv='';function hash(h){hv=h;if(location.hash!=='#'+h)history.replaceState(null,'','#'+h)}
function hud(){const el=$('hud'),n=[st.sup.length,st.cus.length];el.hidden=!st.sel;if(!st.sel)return;el.innerHTML=[['供應商','sup',n[0]],['客戶與夥伴','cus',n[1]]].filter(x=>x[2]).map(([t,c,v])=>`<div><b style="color:var(--${c})" data-n="${v}">${still?v:0}</b><small>${t}</small></div>`).join('')||'<div><small>還沒有收錄關係</small></div>';
  if(!still){const t0=performance.now();(function f(){const t=Math.min(1,(performance.now()-t0)/1100);el.querySelectorAll('b').forEach(b=>b.textContent=Math.round(b.dataset.n*ease(t)));if(t<1)requestAnimationFrame(f)})()}}
function crumbs(){const el=$('trail');el.hidden=st.trail.length<2;el.innerHTML=st.trail.map((p,i)=>`<button data-tr="${i}">${E(p.n)}</button>`).join('<i>›</i>')}
function mode(m,quiet){st.mode=m;if(m!=='map'){clear();}if(m!=='rot')st.rot.play=false;st.hover=null;document.querySelectorAll('#modes button').forEach(b=>b.setAttribute('aria-pressed',b.dataset.mode===m));$('tools').hidden=m==='rot';$('zoom').hidden=m!=='map';player();if(!quiet){st.ind=null;if(m==='rot'){st.rot.f=0;st.rot.play=!still;rl=-1}home();player()}$('day').textContent=m==='rot'&&ROT&&!ROT.real?'示範資料，非市場數字':`${A.day} 收盤${dataTag()}`;dirty=true}
function sheet(s){const p=$('panel'),b=document.body;for(const c of ['big','low']){p.classList.toggle(c,s===c);b.classList.toggle(c,s===c)}if(W<=900){const o=fh;size();if(o!==fh&&st.sel)dirty=true}}
const dataTag=()=>(A.est||A.lseg?'　內部版':'')+(dataWarnings(A).length?'　資料更新待確認':'');
const qualityHTML=()=>dataWarnings(A).map(m=>`<p class="warn">${E(m)}</p>`).join('');
/* ---------- 面板 ---------- */
const top_=()=>`<form id="sf" role="search"><input type="search" id="q" placeholder="搜尋公司、代號、產業、產品" aria-label="搜尋" autocomplete="off"><div id="hits"></div></form><div id="quality" role="status">${qualityHTML()}</div>`;
const sz=p=>st.list[0]==='r'?Math.abs(p.e.rev):st.list==='a'?p.a:p.m;
const item=(p,i,mx)=>`<button class="li" data-co="${p.id}"><span class="r n">${i+1}</span><span><b>${E(p.n)}</b> <span class="mu n">${p.t}</span><small>${E(A.inds[p.i]?.n||'')}　${E(p.p||'未定位')}</small></span>${val(p.c)}<span class="n">${st.list[0]==='r'?val(p.e.rev):st.list==='a'?(p.a==null?'—':p.a.toFixed(0)+' 億'):cap(p.m)}<u><i style="width:${Math.max(2,Math.sqrt(sz(p)/mx)*100)}%"></i></u></span></button>`;
const RV=rank.filter(p=>p.m>200&&p.e&&!p.e.thin&&!p.e.odd&&Math.abs(p.e.rev||0)>=.05);
function listHTML(){const L={m:rank,a:[...rank].sort((a,b)=>(b.a||0)-(a.a||0)),up:rank.filter(p=>p.m>200&&p.c!=null).sort((a,b)=>b.c-a.c),dn:rank.filter(p=>p.m>200&&p.c!=null).sort((a,b)=>a.c-b.c),ru:RV.filter(p=>p.e.rev>0).sort((a,b)=>b.e.rev-a.e.rev),rd:RV.filter(p=>p.e.rev<0).sort((a,b)=>a.e.rev-b.e.rev)}[st.list].slice(0,50),mx=Math.max(...L.map(sz));return L.map((p,i)=>item(p,i,mx)).join('')}
const rnote='<p class="sm mu">右欄是明年 EPS 預估的 30 天修正。至少 3 位分析師，市值 200 億以上。</p>';
const seg=()=>`<div class="seg">${[['m','市值'],['a','成交額'],['up','漲幅'],['dn','跌幅'],...(A.est?[['ru','上修'],['rd','下修']]:[])].map(([k,t])=>`<button data-list="${k}" aria-pressed="${st.list===k}">${t}</button>`).join('')}</div>`;
function homePanel(){
  const b=$('pbody');b.scrollTop=0;
  if(st.mode==='rot')return rotPanel();
  const w=A.rows.filter(p=>p.c!=null),up=w.filter(p=>p.c>0).length,dn=w.filter(p=>p.c<0).length;
  let h=top_();
  if(st.mode==='map'&&lens==='g')h+=`<p class="sm">${revenueNote()}</p>`;
  if(st.mode==='bub')h+=`<h2>每顆泡泡，都是一個產業</h2>${lens==='ev'?`<p>縱軸換成分析師預估。越上面，明年獲利 30 天內上修越多。顏色也是：紅是上修，綠是下修，灰是分析師不到 3 位。</p><p class="mu sm">左上角是「預估上修、股價跌」，右下角是「預估下修、股價漲」。股價是單日，預估是 30 天，兩者期間不同。</p>`:`<p>泡泡裡的小圓就是公司，面積是成交額。越右邊漲越多，越上面月營收年增越快。${revenueNote()}比較月可計算年增率 ${A.revenue_comparable} 家。橫線是同月份的全市場中位數，<span style="white-space:nowrap">${pc(A.mid)}</span>。</p>${A.est?'<div class="row" style="margin:4px 0"><button class="go" data-lens="ev">換成分析師預估修正</button></div>':''}`}<p class="mu sm">為了不重疊，泡泡位置略有推移。精確數字看下表。</p><div class="row"><button class="ghost" data-ball="1">${bub.all?'只看成交額最大的產業':'顯示全部 '+A.inds.length+' 個產業'}</button></div><h3>產業 <small>${lens==='ev'?'當日漲跌｜獲利預估修正':'依成交額'}</small></h3>`+
    [...A.inds.entries()].sort((a,b)=>b[1].a-a[1].a).map(([i,d],k)=>`<button class="li" data-ind="${i}"><span class="r n">${k+1}</span><span><b>${E(d.n)}</b><small>${lens==='ev'?(d.ev==null?'預估家數不足':`${d.eu} 家上修 ${d.ed} 家下修`):`${d.up}漲 ${d.dn}跌　營收${pc(d.y)}　已公布 ${d.revenue_reported}／${d.k} 家`}</small></span>${val(d.c)}<span class="n">${lens==='ev'?val(d.ev):d.a.toFixed(0)+' 億'}</span></button>`).join('');
  else h+=`<h2>今天${['','一','兩','三','四','五'][A.facts.length]}件事</h2>${A.facts.map(f=>`<button class="fact" ${f.id?`data-co="${f.id}"`:`data-indid="${f.ind}"`}><small>${E(f.tag)}</small>${E(f.text).replace(/([\u4e00-\u9fff])(?=\d)/g,'$1 ')}</button>`).join('')}<div class="row"><button class="go" data-tour="1">▶ 帶我看一遍</button></div>${hubs()}
    <h3>全市場 <small>${A.day}</small></h3><div class="ud"><i style="flex:${up};background:var(--up)"></i><i style="flex:${w.length-up-dn};background:#9a9e9f"></i><i style="flex:${dn};background:var(--dn)"></i></div><p class="sm mu"><span class="up">${up} 漲</span>　${w.length-up-dn} 平　<span class="dn">${dn} 跌</span></p><h3>前 50 名</h3>${seg()}<div id="lst">${/^r/.test(st.list)?rnote:''}${listHTML()}</div>`;
  h+=about();b.innerHTML=h;bindSearch();
}
const hubRow=(t,sub,f,min,only=()=>1)=>{const n=A.out.map(o=>by[o.id]).filter(f).map(p=>[p,new Set([...(S[p.id]||[]),...(C[p.id]||[])].filter(x=>x.p.t&&only(x.e)).map(x=>x.p.id)).size]).filter(x=>x[1]>=min).sort((a,b)=>b[1]-a[1]).slice(0,12);return n.length?`<h3>${t} <small>${sub}</small></h3><div class="chips">${n.map(([p,k])=>`<button data-co="${p.id}">${E(p.n)} <span class="n mu">${k}</span></button>`).join('')}</div>`:''};
const SECT=[['tech','國際大廠：科技與電子',4],['fashion','國際大廠：服飾與鞋類',2],['auto','國際大廠：汽車',4],['retail','國際大廠：零售通路',3],['air','國際大廠：航太與航空',4]];
const hubs=()=>(A.fs?SECT.map(([k,t,m])=>hubRow(t,'往來的台股家數',p=>abroad(p)&&p.sec===k,m)).join(''):hubRow('從國際大廠往回看','往來的台股家數',abroad,4))+hubRow('從政府與國營事業往回看','得標的台股家數',p=>p.k==='政府與國營',3,e=>e[5].length);
const about=()=>`<details><summary>資料與限制</summary><p class="sm">行情、市值、營收、季報與上櫃法人，取自證交所與櫃買中心政府開放資料；政府採購取自政府電子採購網；交易日 ${A.day}，${new Date(A.as_of).toLocaleString('zh-TW',{timeZone:'Asia/Taipei',month:'numeric',day:'numeric',hour:'2-digit',minute:'2-digit',hour12:false})} 取得。每個交易日自動更新。</p><p class="sm"><b>上市三大法人未取得</b>，所以法人顏色只涵蓋上櫃公司。</p><p class="sm">位置依公司登記地址，精確到鄉鎮市區。同區公司以螺旋散開，不是門牌位置。${A.lost} 家登記在海外或讀不出地區，不在地圖上。海外公司標到總部城市。</p><p class="sm">有原文的供應鏈關係 ${A.edges.filter(e=>e[5].length).length} 筆，其中 ${A.edges.filter(e=>e[5].some(v=>/^N0/.test(v[0]))).length} 筆由每日重大訊息、${A.edges.filter(e=>e[5].some(v=>/^G01/.test(v[0]))).length} 筆由政府採購決標公告自動抽出，待研究員簽核。採購網只公開部分決標案，這裡只收單筆 5,000 萬元以上，最早到 2024 年 11 月。沒有連線不代表沒有往來。國際大廠只收自己公布供應商名單、或在公告中點名台廠的公司。</p>${A.lseg?`<p class="sm"><b>Refinitiv 供應鏈</b>另有 ${A.lseg.only} 筆，畫成虛線。這是模型從文件推估，看不到原文，方向也可能錯。只畫分數 ${A.lseg.score} 以上、三年內更新的。目前只匯入 ${A.lseg.files.length} 家的供應鏈頁：${A.lseg.files.map(f=>E(by[f[0]].n)).join('、')}。</p>`:''}${A.fs?`<p class="sm"><b>FactSet 供應鏈</b>另有 ${A.fs.only.toLocaleString()} 筆，畫成虛線，${A.fs.at} 讀取，不會每天更新。FactSet 依公司揭露整理，但沒有附逐筆原文，所以和有原文的分開。只收供應商與客戶，不收投資、合作等夥伴關係。另有 ${A.fs.both} 筆原文關係，FactSet 也有。Source: FactSet.</p>`:''}${A.est?`<p class="sm"><b>Refinitiv 分析師預估</b>，${A.est.at} 匯出，共 ${A.est.k} 家。目標價與 EPS 是平均值。產業獲利預估＝明年 EPS 乘股數加總，只用至少 3 位分析師、修正不超過五成的 ${A.est.used} 家。</p><p class="sm"><b>內部版含授權資料，請勿外傳。</b></p>`:''}<p class="sm mu">地形：Mapzen Terrain Tiles（AWS Open Data）。行政區：內政部圖資（taiwan-atlas）。世界：Natural Earth。內容供研究討論，不是投資建議。快照 ${E(A.id)}</p></details>`;
const yrs=x=>{const y=[...new Set(x.es.flatMap(e=>e[5].map(v=>A.docs[v[0]][1].slice(0,4))))].filter(Boolean).sort();return y.length?y.map((v,i)=>i?v.slice(2):v).join('·'):''};
const lsm=x=>x.es.length&&x.es.every(LS)?x.es[0][6]:null;
const fsm=x=>x.es.length&&x.es.every(FS)?x.es[0][7]:null;
const bid=x=>{for(const e of x.es){const m=/^政府採購 (\d+) 筆，共 ([\d,.]+) 億元$/.exec(e[3]);if(m)return m}};
const chip=x=>`<button ${lsm(x)?`class="ls" title="Refinitiv 信心分數 ${lsm(x).s}，${lsm(x).d} 更新，${lsm(x).n} 則片段${lsm(x).bi?'，供應商與客戶兩個方向都有':''}" `:fsm(x)?`class="ls" title="FactSet，${fsm(x).w}" `:''}data-${x.p.vec||(S[x.p.id]||C[x.p.id])?'co':'no'}="${x.p.id}" data-pv="${x.p.id}">${E(x.p.n)}${x.p.c!=null?val(x.p.c):''}${bid(x)?`<em class="n">${x.p.far?bid(x)[1]+' 筆 ':''}${bid(x)[2]} 億</em>`:x.p.c==null&&x.p.p?`<em>${E(x.p.p)}</em>`:''}${lsm(x)?`<i class="n">${lsm(x).s}</i>`:''}</button>`;
const RK={'雙方揭露':4,'多種揭露':3,'供應商揭露':2,'客戶揭露':2};const deg=p=>(S[p.id]?.length||0)+(C[p.id]?.length||0);
const seen=x=>lsm(x)?lsm(x).n:fsm(x)?(RK[fsm(x).w]||1)*1000+Math.min(999,deg(x.p))-9000:999;
function side(l,t,c){if(!l.length)return '';let hid=0;const F=l.filter(x=>abroad(x.p));if(!st.more&&F.length>30){const keep=new Set(F.sort((a,b)=>seen(b)-seen(a)).slice(0,24));hid=F.length-24;l=l.filter(x=>!F.includes(x)||keep.has(x))}const tw=l.filter(x=>!x.p.far),un=l.filter(x=>x.p.far&&x.p.k==='台灣'),fo=l.filter(x=>abroad(x.p)),gv=l.filter(x=>x.p.k==='政府與國營'),gi={},gk={};tw.forEach(x=>(gi[A.inds[x.p.i]?.n||'其他']??=[]).push(x));fo.forEach(x=>(gk[x.p.k]??=[]).push(x));
  const v=tw.map(x=>x.p.c).filter(v=>v!=null),u=v.filter(x=>x>0).length,d=v.filter(x=>x<0).length;
  return `<div class="${c}"><h3><span><i class="dot" style="background:var(--${c})"></i>${t} ${l.length+hid} 家</span><small>${v.length?`上市櫃 ${v.length} 家：${u} 漲 ${d} 跌`:''}</small></h3>${l.some(bid)?'<p class="sm mu">億元是得標金額合計。採購網只公開部分決標案，這裡只收 2024 年 11 月起、單筆 5,000 萬元以上。</p>':''}${v.length>2?`<div class="ud"><i style="flex:${u};background:var(--up)"></i><i style="flex:${v.length-u-d};background:#9a9e9f"></i><i style="flex:${d};background:var(--dn)"></i></div>`:''}`+
   Object.entries(gi).sort((a,b)=>b[1].length-a[1].length).map(([k,x])=>`<h4>${E(k)}</h4><div class="chips">${x.map(chip).join('')}</div>`).join('')+Object.entries(gk).sort((a,b)=>b[1].length-a[1].length).map(([k,x])=>`<h4>${E(k)}</h4><div class="chips">${x.map(chip).join('')}</div>`).join('')+(gv.length?`<h4>政府與國營事業</h4><div class="chips">${gv.map(chip).join('')}</div>`:'')+(un.length?`<h4>未上市${un.some(x=>!x.p.vec)?'，總部位置未查核，不在地圖上':''}</h4><div class="chips">${un.map(chip).join('')}</div>`:'')+(hid?`<div class="row"><button class="ghost" data-more="1">再看 ${hid} 家海外公司</button></div>`:'')+'</div>'}
function view(p){const e=p.e;if(!e)return '';const old=(new Date(A.day)-new Date(A.est.at))/864e5>14;const o=v=>v==null?'—':v.toLocaleString('en-US',{maximumFractionDigits:v>=1000?0:2})+' 元';
  return `<h3>分析師預估 <small>Refinitiv，${A.est.at} 匯出</small></h3>${old?'<p class="warn">這份預估已超過 14 天，請重新匯出。</p>':''}${e.odd||e.thin?`<p class="warn">${e.thin?`只有 ${e.n||0} 位分析師，參考性低。`:''}${e.odd?'數字變動或落差很大，引用前請先查原因。':''}</p>`:''}<div class="two"><div><small>平均目標價</small><b>${o(e.pt)}</b><em>比收盤 ${val(e.up)}</em></div><div><small>明年 EPS，30 天修正</small><b>${e.rev==null?'—':val(e.rev)}</b><em>${e.rev==null?(e.y2==null?'未提供':'基期為負，不計算'):'平均值的變化'}</em></div><div><small>今年 EPS 預估</small><b>${o(e.y1)}</b></div><div><small>明年 EPS 預估</small><b>${o(e.y2)}</b></div></div><p class="sm mu">${e.n} 位分析師${e.rec?`，平均評等 ${e.rec.toFixed(1)}（1 最看好，5 最看淡）`:''}${e.arm!=null?`，預估修正分數 ${e.arm}（滿分 100）`:''}</p>`}
function company(p){
  const b=$('pbody'),far=[...st.sup,...st.cus].filter(x=>abroad(x.p)&&x.p.vec).length,ev=[...st.sup,...st.cus],f=p.f;b.scrollTop=0;
  let h=top_()+`<button class="back" data-home="1">← 回全市場</button>`;
  h+=p.far?`<h2>${E(p.n)}</h2><p class="mu">${E(p.k)}${p.p?'　'+E(p.p):''}</p>`:`<h2>${E(p.n)} <span class="mu n" style="font-size:18px;font-weight:500">${p.t}</span></h2><p class="mu">${E(A.inds[p.i]?.n||'')}　${E(p.p||'登記在海外，不在地圖上')}　${p.v?'上櫃':'上市'}</p><div class="px"><b class="n">${p.px==null?'—':p.px.toLocaleString('en-US')}</b>${val(p.c,v=>pc(v,2))}<span class="mu n">市值 ${cap(p.m)}</span></div>`;
  if(far&&!p.far)h+=`<div class="row"><button class="${st.wide?'ghost':'go'}" data-wide="1">${st.wide?'拉回台灣':'拉遠看全球，海外 '+far+' 家'}</button></div>`;
  const al=[...(S[p.id]||[]),...(C[p.id]||[])],nd=new Set(al.filter(x=>x.e[5].length).map(x=>x.p.id)).size,nl=new Set(al.filter(x=>x.e[6]).map(x=>x.p.id)).size,nf=new Set(al.filter(x=>x.e[7]).map(x=>x.p.id)).size;
  if(nl)h+=`<div class="seg src" role="group" aria-label="關係來源">${[['all','全部'],['doc','有原文 '+nd],['ls','Refinitiv '+nl]].map(([k,t])=>`<button data-src="${k}" aria-pressed="${st.src===k}">${t}</button>`).join('')}</div><p class="sm mu">實線有公開原文。虛線只有 Refinitiv，數字是信心分數。</p>`;
  if(nf)h+=`<div class="seg src" role="group" aria-label="關係來源">${[['all','全部'],['doc','有原文 '+nd],['fs','FactSet '+nf]].map(([k,t])=>`<button data-src="${k}" aria-pressed="${st.src===k}">${t}</button>`).join('')}</div><p class="sm mu">實線有公開原文。虛線來自 FactSet，沒有逐筆原文連結。</p>`;
  if(!p.far)h+=view(p);
  h+=side(st.sup,'供應商','sup')+side(st.cus,'客戶與夥伴','cus');const low=A.lseg?.low[p.id];
  if(low&&st.src!=='doc')h+=`<p class="sm mu">Refinitiv 另有 ${low} 筆沒有畫，因為分數低於 ${A.lseg.score}、超過三年沒更新，或公司名無法辨認。</p>`;
  if(!ev.length)h+=`<h3>供應鏈</h3><p class="mu">${st.src==='all'?'還沒有收錄關係':'這個來源沒有關係'}。同產業不等於有往來，所以留白。</p>`;
  if(!p.far){
    h+=`<h3>營收與獲利</h3><div class="two"><div><small>${period(p.revenue_period)}營收</small><b>${p.rv==null?'—':p.rv.toLocaleString('en-US',{maximumFractionDigits:0})+' 億'}</b><em>年增 ${val(p.g)}</em></div>`+(f?`<div><small>EPS，前 ${f[1]} 季累計</small><b>${f[6]??'—'} 元</b><em>${f[0]} 年</em></div>${f[3]!=null?`<div><small>毛利率</small><b>${f[3].toFixed(1)}%</b><em>前 ${f[1]} 季累計</em></div>`:''}${f[4]!=null?`<div><small>營業利益率</small><b>${f[4].toFixed(1)}%</b><em>前 ${f[1]} 季累計</em></div>`:''}${f[7]!=null?`<div><small>每股淨值</small><b>${f[7].toFixed(2)} 元</b></div>`:''}`:'<div><small>季報</small><b>—</b><em>未取得</em></div>')+`<div><small>三大法人當日</small><b>${p.fl==null?'—':val(p.fl,v=>num(v,2)+' 億')}</b><em>${p.fl==null?(p.v?'未取得':'上市法人檔未取得'):'以收盤價估算'}</em></div></div>`;
    const peer=rank.filter(x=>x.i===p.i),k=peer.indexOf(p);if(k>=0)h+=`<h3>${E(A.inds[p.i].n)}同業 <small>市值第 ${k+1}，共 ${peer.length} 家</small></h3><div class="chips">${peer.slice(0,9).filter(x=>x!==p).slice(0,8).map(x=>chip({p:x,es:[]})).join('')}</div><div class="row"><button class="ghost" data-ind="${p.i}">在地圖上只看${E(A.inds[p.i].n)}</button></div>`;
  }
  if(ev.some(x=>x.es.some(e=>e[5].length)))h+=`<details><summary>逐筆原文　${ev.reduce((s,x)=>s+x.es.reduce((a,e)=>a+e[5].length,0),0)} 份</summary>${ev.map(x=>x.es.filter(e=>e[5].length).map(e=>`<div class="ev"><b>${E(by[e[0]].n)} → ${E(by[e[1]].n)}</b>　<span class="mu">${KIND[e[2]]}　${E(e[3])}</span>${e[6]?`<p class="mu">Refinitiv ${e[6].x?'也有，但方向相反':'也有'}，分數 ${e[6].s}，${e[6].d} 更新</p>`:''}${e[5].map(v=>{const d=A.docs[v[0]],old=!d[1]||(new Date(A.as_of)-new Date(d[1]))/864e5>540;if(/^G01/.test(v[0]))return `<p>${E(v[1])} <span class="mu">${E(v[3])}</span><br><a href="${E(d[0])}" target="_blank" rel="noopener noreferrer">採購網資料檔</a></p>`;return `<p>${E(v[1])} <span class="mu">${E(v[2])}</span><br><a href="${E(d[0])}" target="_blank" rel="noopener noreferrer">原文</a> <span class="mu">${d[1]||'未標日期'}${!d[1]?'，需複核':old?'，超過一年半，需複核':''}</span></p>`}).join('')}</div>`).join('')).join('')}</details>`;
  b.innerHTML=h+about();bindSearch();
}
function industry(i){
  const d=A.inds[i],L=A.rows.filter(p=>p.i===i&&p.m).sort((a,b)=>b.m-a.m),b=$('pbody');b.scrollTop=0;
  b.innerHTML=top_()+`<button class="back" data-home="1">← 回全市場</button><h2>${E(d.n)}</h2><div class="px"><b class="n ${cls(d.c)}">${pc(d.c,2)}</b><span class="mu">成交額加權</span></div><div class="ud"><i style="flex:${d.up};background:var(--up)"></i><i style="flex:${d.dn};background:var(--dn)"></i></div><p class="sm mu">${d.up} 漲　${d.dn} 跌　共 ${d.k} 家</p><p class="sm">${revenueNote()}</p><div class="two"><div><small>${period(A.revenue_period)}營收年增中位</small><b>${val(d.y)}</b><em>已公布 ${d.revenue_reported}／${d.k} 家；年增可比 ${d.revenue_comparable} 家</em></div><div><small>成交額</small><b>${d.a.toFixed(0)} 億</b></div><div><small>總市值</small><b>${cap(d.m)}</b></div><div><small>法人，上櫃部分</small><b>${d.fl==null?'—':val(d.fl,v=>num(v,2)+' 億')}</b><em>只含 ${d.fk} 家上櫃公司</em></div>${A.est?`<div><small>明年獲利預估，30 天修正</small><b>${d.ev==null?'—':val(d.ev)}</b><em>${d.ev==null?'預估家數不足':`${d.ek} 家：${d.eu} 上修 ${d.ed} 下修`}</em></div>`:''}</div><div class="row"><button class="ghost" data-mode="${st.mode==='bub'?'map':'bub'}" data-keep="${i}">${st.mode==='bub'?'看它們在台灣哪裡':'看泡泡圖'}</button></div><h3>公司 <small>依市值</small></h3>${(k0=>{const o=st.list;st.list='m';const h=L.slice(0,60).map((p,k)=>item(p,k,L[0].m)).join('');st.list=o;return h})()}`+about();bindSearch();
}
function pickInd(i){clear();st.ind=i;if(st.mode==='map')go({...TW,k:twK()});industry(i);sheet('mid');dirty=true}
function rotPanel(){const F=ROT?.frames[Math.round(st.rot.f)],b=$('pbody');if(!ROT){b.innerHTML=top_()+'<h2>輪動圖累積中</h2>'+(A.hist?`<p>需要 ${A.hist.need} 個交易日的法人資料。每天收盤後多一天，滿了會自動出現。</p><div class="px"><b class="n">${A.hist.have}</b><span class="mu">／${A.hist.need} 個交易日</span></div><div class="ud"><i style="flex:${A.hist.have};background:var(--gold)"></i><i style="flex:${Math.max(0,A.hist.need-A.hist.have)};background:#c5c9c9"></i></div>`:'<p>還沒有法人資料。</p>')+about();bindSearch();return}
  const r=Object.entries(F[1]).filter(([,v])=>v?.[2]!=null).sort((a,b)=>b[1][1]-a[1][1]),mx=Math.max(...r.map(x=>Math.abs(x[1][1])));
  b.innerHTML=top_()+`<h2>錢在產業之間怎麼跑</h2>${ROT.real?(ROT.scope==='TPEX'?'<p class="mu sm">只含上櫃公司，畫金額最大的 ${Object.keys(ROT.names).length} 個產業。上市三大法人沒有可自動取得的開放資料。</p>':''):`<p class="warn"><b>這一頁是合成示範資料，不是市場數字。</b>累積滿 20 個交易日會自動換成真的${A.hist?`，目前 ${A.hist.have} 天`:''}。</p>`}<p>越右邊，五日買超越多。越上面，買得比平常更兇。點泡泡看它走過的路。</p><h3><span class="n" id="rd">${F[0]}</span><small>五日淨額，億元</small></h3><div id="rl">${rotList(r,mx)}</div>`;bindSearch()}
const rotList=(r,mx)=>r.map(([k,v])=>`<button class="li" style="grid-template-columns:minmax(0,1fr) 130px 72px" data-rp="${k}"><b style="${st.rot.pick===k?'color:var(--gold)':''}">${E(ROT.names[k].replace('合成',''))}</b><u style="margin:0;height:8px;background:none"><i style="width:${Math.abs(v[1])/mx*100}%;background:var(--${v[1]>0?'up':'dn'})"></i></u>${val(v[1]/1e8,x=>num(x,1))}</button>`).join('');
function sync(){const i=Math.round(st.rot.f);if($('rs'))$('rs').value=st.rot.f;if(i===rl)return;rl=i;const F=ROT.frames[i];if($('pd'))$('pd').textContent=F[0].slice(5);if($('rd')){$('rd').textContent=F[0];const r=Object.entries(F[1]).filter(([,v])=>v?.[2]!=null).sort((a,b)=>b[1][1]-a[1][1]);$('rl').innerHTML=rotList(r,Math.max(...r.map(x=>Math.abs(x[1][1]))))}}
function player(){const el=$('player');el.hidden=st.mode!=='rot'||!ROT;if(el.hidden)return;el.innerHTML=`<button data-play="1" aria-label="${st.rot.play?'暫停':'播放'}">${st.rot.play?'❚❚':'▶'}</button><b class="n" id="pd">${ROT.frames[Math.round(st.rot.f)][0].slice(5)}</b><input id="rs" type="range" min="0" max="${ROT.frames.length-1}" step="0.01" value="${st.rot.f}" aria-label="日期"><button class="t" data-sp="1">${st.rot.sp}×</button>`;$('rs').oninput=e=>{st.rot.play=false;st.rot.f=+e.target.value;sync();dirty=true;el.querySelector('[data-play]').textContent='▶'}}
/* ---------- 搜尋 ---------- */
function bindSearch(){const q=$('q'),h=$('hits');q.oninput=()=>{const v=q.value.trim().toLowerCase();if(!v){h.innerHTML='';return}
  const c=[...rank,...A.rows.filter(p=>!p.m)].filter(p=>p.t.startsWith(v)||p.n.toLowerCase().includes(v)).slice(0,6),o=A.out.filter(x=>x.n.toLowerCase().includes(v)&&(S[x.id]||C[x.id])).slice(0,4),d=A.inds.map((x,i)=>[x,i]).filter(([x])=>x.n.includes(v)).slice(0,3),pr_=new Map;for(const e of A.edges)if((e[3]+' '+(e[4]||'')).toLowerCase().includes(v))pr_.set(e[2]==='adopts'?e[1]:e[0],e);
  h.innerHTML=d.map(([x,i])=>`<button type="button" data-ind="${i}"><b>${E(x.n)}</b><span class="mu">產業</span></button>`).join('')+c.map(p=>`<button type="button" data-co="${p.id}"><b>${E(p.n)}</b><span class="mu n">${p.t}</span></button>`).join('')+o.map(p=>`<button type="button" data-co="${p.id}"><b>${E(p.n)}</b><span class="mu">${E(p.k)}</span></button>`).join('')+[...pr_].slice(0,5).map(([i,e])=>`<button type="button" data-co="${i}"><b>${E(by[i].n)}</b><span class="mu">${E(e[4]||e[3])}</span></button>`).join('')||'<p class="mu">找不到。試試代號、公司簡稱或 D9300+。</p>'};
  $('sf').onsubmit=e=>{e.preventDefault();h.querySelector('button')?.click()}}
/* ---------- 導覽 ---------- */
let tour=0;const wait=ms=>new Promise(r=>setTimeout(r,ms));
function stop(){if(tour){tour=0;$('cap').hidden=true;st.path=null}}
async function guide(){const id=tour=Date.now(),say=t=>{const c=$('cap');c.hidden=!t;c.textContent=t||''},run=async(f,t,ms)=>{if(tour!==id)throw 0;f?.();say(t);await wait(ms);if(tour!==id)throw 0},T=tick['2330'],K=tick['2454'],X=by['CN-XIAOMI'];
  try{mode('map',1);clear();go({...TW,k:twK()});homePanel();
    await run(null,'每個光點是一家上市櫃公司，越亮市值越大',3600);
    await run(()=>select(T),A.lseg?'點台積電，供應商和客戶亮起來。實線有原文，虛線是 Refinitiv':'點台積電，有原文的供應商和客戶全部亮起來',5200);
    await run(()=>select(T,{keep:0,wide:1}),'拉遠看，設備和材料來自日本、美國、荷蘭',5600);
    if(A.lseg&&by['US-NVDA'])await run(()=>select(by['US-NVDA']),'換從輝達往回看，上下游一次攤開',5600);
    await run(()=>{select(T,{keep:0});st.path=K},'台積電用 4 奈米，替聯發科做天璣 9300+',4600);
    await run(()=>{select(K,{wide:1});st.path=X},'這顆天璣 9300+，裝進小米 14T Pro',5200);
    await run(()=>{mode('bub',1);st.ind=null;homePanel()},'換個看法：光點飛起來，聚成產業',5200);
    if(A.est){await run(()=>{lens='ev';lensUI();tint();bubLayout();homePanel()},'縱軸換成分析師預估，看誰上修、誰下修',5200);lens='c';lensUI();tint();bubLayout();homePanel()}
    say('');tour=0}catch(e){}}
/* ---------- 互動 ---------- */
function hit(x,y){if(st.mode==='rot'){const q=[...(st.rot.hit||[])].reverse().find(q=>Math.hypot(q.x-x,q.y-y)<q.r);return q?{rot:q.id}:null}
  let b=null,d=1e9;for(const p of P){if(p.x==null||p.sa<.2)continue;const q=Math.hypot(p.x-x,p.y-y),r=st.mode==='bub'?p.sr:Math.max(9,p.sr+5);if(q<r){const s=q-(p.m||0)**.3*.35-(st.set?.has(p)&&st.sel?6:0);if(s<d){d=s;b=p}}}
  if(b)return b;if(st.mode==='bub'){const q=bub.cl.find(q=>Math.hypot(q.x-x,q.y-y)<q.r+3||q.lab&&x>q.lab[0]&&x<q.lab[2]&&y>q.lab[1]&&y<q.lab[3]);if(q)return {ind:q.i}}return null}
const ptr=new Map;let mv=0,pin=0;
cv.onpointerdown=e=>{cv.setPointerCapture(e.pointerId);ptr.set(e.pointerId,[e.clientX,e.clientY]);mv=0;pin=0;fly=null;$('hits')&&($('hits').innerHTML='')};
cv.onpointermove=e=>{const o=ptr.get(e.pointerId);
  if(o){const dx=e.clientX-o[0],dy=e.clientY-o[1];
    if(st.mode==='map'){if(ptr.size===2){const [a,b]=[...ptr.values()],d0=Math.hypot(a[0]-b[0],a[1]-b[1]);o[0]=e.clientX;o[1]=e.clientY;const d1=Math.hypot(a[0]-b[0],a[1]-b[1]);zoomAt((a[0]+b[0])/2,(a[1]+b[1])/2,d1/d0);mv=99}
      else{mv+=Math.hypot(dx,dy);if(mv>5){cam.lo-=dx/cam.k/R/Math.max(.2,Math.cos(cam.la*R));cam.la=Math.max(-80,Math.min(80,cam.la+dy/cam.k/R));o[0]=e.clientX;o[1]=e.clientY;cv.classList.add('drag');stop();dirty=true}}}else mv+=Math.hypot(dx,dy);return}
  if(e.pointerType==='touch')return;const h=hit(e.clientX,e.clientY),t=$('tip');cv.classList.toggle('hit',!!h);const p=h&&!h.rot&&h.ind==null?h:null;if(st.hover!==p){st.hover=p;dirty=true}
  if(!h||h.rot){t.hidden=true;return}t.hidden=false;t.innerHTML=h.ind!=null?`<b>${E(A.inds[h.ind].n)}</b><br>漲跌 ${pc(A.inds[h.ind].c,2)}　${period(A.revenue_period)}營收年增中位 ${pc(A.inds[h.ind].y)}<br>成交額 ${A.inds[h.ind].a.toFixed(0)} 億`:p.far?`<b>${E(p.n)}</b><br>${E(p.k)} ${E(p.p||'')}${(x=>x&&lsm(x)?`<br>Refinitiv 分數 ${lsm(x).s}，${lsm(x).d} 更新`:'')([...st.sup,...st.cus].find(x=>x.p===p))}`:`<b>${E(p.n)}</b> ${p.t}<br>${pc(p.c,2)}　市值 ${cap(p.m)}<br>${period(lens==='g'?A.revenue_period:p.revenue_period)}營收年增 ${pc(lens==='g'?p.comparison_yoy:p.g)}${p.e?.rev!=null?`<br>明年 EPS 30 天修正 ${pc(p.e.rev)}${p.e.thin?'（不到 3 位分析師）':''}`:''}`;
  t.style.left=Math.min(W-t.offsetWidth-10,e.clientX+16)+'px';t.style.top=Math.max(8,e.clientY-t.offsetHeight-12)+'px'};
cv.onpointerup=e=>{ptr.delete(e.pointerId);cv.classList.remove('drag');if(mv>5)return;stop();const h=hit(e.clientX,e.clientY);if(!h){if(st.sel||st.ind!=null){if(st.mode==='map'){clear();st.ind=null;homePanel();hash('map')}else home()}else if(st.rot.pick){st.rot.pick=null;dirty=true}return}
  if(h.rot){st.rot.pick=st.rot.pick===h.rot?null:h.rot;rl=-1;sync();dirty=true}else if(h.ind!=null)pickInd(h.ind);else select(h)};
cv.onpointercancel=e=>ptr.delete(e.pointerId);cv.onpointerleave=()=>{$('tip').hidden=true;if(st.hover){st.hover=null;dirty=true}};
function zoomAt(x,y,f){if(st.mode!=='map')return;const k=Math.max(globeR()*.75,Math.min(420000,cam.k*f)),r=k/cam.k;cam.lo+=(x-cx)/cam.k/R*(1-1/r)/Math.max(.2,Math.cos(cam.la*R));cam.la=Math.max(-80,Math.min(80,cam.la-(y-cy)/cam.k/R*(1-1/r)));cam.k=k;dirty=true}
cv.addEventListener('wheel',e=>{e.preventDefault();fly=null;stop();zoomAt(e.clientX,e.clientY,Math.exp(-e.deltaY*(e.ctrlKey?.01:.0016)))},{passive:false});
document.addEventListener('click',e=>{const x=e.target.closest('button');if(!x||x.id==='grip')return;const d=x.dataset;if(!d.tour&&x.closest('#panel,#modes,#trail,#tools'))stop();
  if(d.mode){const k=d.keep;mode(d.mode);if(k!=null)pickInd(+k);sheet('mid')}else if(d.co)select(by[d.co]);else if(d.ind!=null)pickInd(+d.ind);else if(d.indid)pickInd(A.inds.findIndex(i=>i.id===d.indid));
  else if(d.home)home();else if(d.tr!=null)select(st.trail[+d.tr],{keep:+d.tr});else if(d.wide){st.wide=!st.wide;select(st.sel,{keep:st.trail.length-1,wide:st.wide})}
  else if(d.lens){lens=d.lens;lensUI();tint();if(st.mode==='bub')bubLayout();if(st.ind==null&&!st.sel)homePanel()}else if(d.list){st.list=d.list;$('lst').innerHTML=(/^r/.test(st.list)?rnote:'')+listHTML();x.parentNode.outerHTML=seg()}else if(d.ball){bub.all=!bub.all;bubLayout();homePanel();dirty=true}
  else if(d.src){st.src=d.src;select(st.sel,{keep:st.trail.length-1,wide:st.wide})}else if(d.more){st.more=true;const y=$('pbody').scrollTop;company(st.sel);$('pbody').scrollTop=y}else if(d.tour)guide();else if(d.play){if(!st.rot.play&&st.rot.f>=ROT.frames.length-1)st.rot.f=0;st.rot.play=!st.rot.play;player()}else if(d.sp){st.rot.sp=st.rot.sp===1?2:st.rot.sp===2?.5:1;player()}else if(d.rp){st.rot.pick=st.rot.pick===d.rp?null:d.rp;rl=-1;sync();dirty=true}
  else if(d.z==='in'||d.z==='out')go({...cam,k:cam.k*(d.z==='in'?1.9:1/1.9)},420);else if(d.z==='tw')go({...TW,k:twK()});else if(d.z==='gl')go({lo:cam.lo,la:Math.max(-20,Math.min(35,cam.la)),k:globeR()})});
document.addEventListener('pointerover',e=>{const b=e.target.closest?.('[data-pv]');const p=b?by[b.dataset.pv]:null;if(b&&st.hover!==p){st.hover=p;dirty=true}else if(!b&&e.target.closest?.('#panel')&&st.hover){st.hover=null;dirty=true}});
document.addEventListener('keydown',e=>{if(e.key==='Escape'){stop();home()}});
{let y0=null;const gp=$('grip');gp.onpointerdown=e=>{y0=e.clientY;gp.setPointerCapture(e.pointerId)};gp.onpointerup=e=>{const d=e.clientY-y0,p=$('panel'),c=p.classList.contains('big')?2:p.classList.contains('low')?0:1,n=Math.abs(d)<8?(c===1?2:1):Math.max(0,Math.min(2,c-Math.sign(d)));sheet(['low','mid','big'][n])}}
function lensUI(){$('lens').innerHTML=Object.entries(LENS).map(([k,v])=>`<button data-lens="${k}" aria-pressed="${lens===k}">${v[0]}</button>`).join('')}
/* ---------- 開場 ---------- */
setInterval(()=>{const q=$('quality');if(q)q.innerHTML=qualityHTML();if(st.mode!=='rot')$('day').textContent=`${A.day} 收盤${dataTag()}`},60000);
$('day').textContent=`${A.day} 收盤${dataTag()}`;addEventListener('resize',()=>{size();if(!st.sel&&st.mode==='map'&&!fly)Object.assign(cam,{...TW,k:twK()})});
lensUI();tint();size();
function route(){const h=decodeURIComponent(location.hash.slice(1));if(h===hv&&hv)return;const m=h.match(/^co-(.+)$/),p=m&&(tick[m[1]]||by[m[1]]);if(p)return select(p);const d=h.match(/^ind-(.+)$/),i=d?A.inds.findIndex(x=>x.id===d[1]):-1;if(i>=0){mode('map',1);return pickInd(i)}mode(h==='bubble'?'bub':h==='flow'?'rot':'map')}
if(still)Object.assign(cam,{...TW,k:twK()});else Object.assign(cam,{lo:96,la:14,k:globeR()});
route();if(!still&&!st.sel&&st.mode==='map')go({...TW,k:twK()},2300);
addEventListener('hashchange',route);if(document.fonts)document.fonts.ready.then(()=>{dirty=true});
window.__t={st,cam,by,tick,select,mode,hit,P,A,bub};
requestAnimationFrame(frame);
})();
