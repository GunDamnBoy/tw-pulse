'use strict';
const ALT={a:'白色立體台灣，每個鄉鎮市區立著一疊圓片，愈高代表成交額愈大',b:'兩千顆球依產業聚成團，上漲的浮在零線上，下跌的沉在零線下',c:'一條條線從台灣的公司連到海外客戶'};
const CN='零一二三四五六七八九',cn=n=>n<10?CN[n]:(n<20?'':CN[Math.floor(n/10)])+'十'+(n%10?CN[n%10]:'');
// 漲跌相反測試：漲跌正負對調，電子零組件與半導體的成交額互換。
function flip(D){const g=n=>D.companies.filter(c=>c.ind===n).reduce((s,c)=>s+(c.turnover||0),0),a='半導體',b='電子零組件',A=g(a),B=g(b);
  for(const c of D.companies){if(c.chg)c.chg=-c.chg;if(c.turnover)c.turnover*=c.ind===a?B/A:c.ind===b?A/B:1}
  for(const i of D.industries){if(i.chg)i.chg=-i.chg;if(i.n===a)i.turnover*=B/A;if(i.n===b)i.turnover*=A/B;[i.up,i.down]=[i.down,i.up]}return D}
(async()=>{
  const q=new URLSearchParams(location.search),key=q.get('view')||'a',W=innerWidth,H=innerHeight,mob=W<=760,$=s=>document.querySelector(s);
  let D=await(await fetch('mock.json')).json();if(q.has('flip'))D=flip(D);
  const C=D.companies,T=C.reduce((s,c)=>s+(c.turnover||0),0),I=D.industries.filter(i=>i.turnover&&i.chg!=null),top=I.slice().sort((a,b)=>b.turnover-a.turnover)[0],byc=I.slice().sort((a,b)=>b.chg-a.chg),hi=byc[0],lo=byc[byc.length-1],
    up=C.filter(c=>c.chg>0).length,dn=C.filter(c=>c.chg<0).length,t20=C.map(c=>c.turnover||0).sort((a,b)=>b-a).slice(0,20).reduce((a,b)=>a+b,0),pc=Math.round(top.turnover/T*100),mv=v=>(v>=0?'漲':'跌')+' '+Math.abs(v).toFixed(1)+'%';
  const l2=`${cn(pc)}元在${top.n}。`;$('h1').innerHTML=`<span>每一百元成交，</span><span>${l2}</span>`;if(l2.length>9)$('h1').className='long';
  $('.copy').textContent=`上漲 ${up} 家，下跌 ${dn} 家。${hi.n}最強，${mv(hi.chg)}。${lo.n}最弱，${mv(lo.chg)}。成交最多的二十家公司，占全市場 ${Math.round(t20/T*100)}%。`;
  $('.upd').textContent=`${D.day} 收盤，每個交易日傍晚起更新`;$('.num').textContent=pc+'%';$('.big p').textContent=`${top.n}占全市場成交額`;$('canvas').setAttribute('aria-label',ALT[key]);
  const S=studio($('canvas'),key!=='a'?{sun:[-.55,.75,.95],reach:8,cone:.14,skyShare:.5,front:1}:{}),o=await({a:jia,b:yi,c:bing}[key])(S,D,mob),v=o.view;
  S.size(W,H,Math.min(2,devicePixelRatio));S.cam.fov=v.fov;S.cam.aspect=W/H;S.cam.position.set(...v.pos);S.cam.lookAt(...v.at);S.cam.updateProjectionMatrix();if(o.center)S.center.set(...o.center);
  await document.fonts.ready;
  const box=[],P=o.labels.map(l=>({l,p:S.spot(l.v,v.shift,W,H)}));
  const wire=(x1,y1,x2,y2)=>{const i=document.createElement('i'),d=Math.hypot(x2-x1,y2-y1);i.className='wire';i.style.cssText=`left:${x1}px;top:${y1}px;width:${d}px;transform:rotate(${Math.atan2(y2-y1,x2-x1)}rad)`;$('#labs').append(i)};
  if(o.side)P.sort((a,b)=>a.p[1]-b.p[1]);
  for(const [k,{l,p:[x,y]}] of P.entries()){const e=document.createElement('div');e.className='lab';e.innerHTML=l.h;$('#labs').append(e);const w=e.offsetWidth,h=e.offsetHeight;let px,py;
    if(o.side){const X=o.side.x*W,R=o.side.dir>0,gap=mob?25:32;py=Math.max(k?box[k-1][1]+gap:o.side.y*H,Math.min(y-h/2,o.side.y*H+gap*k));px=R?X:X-w;wire(R?X-6:X+6,py+h/2,x,y)}
    else if(l.right){px=x+10;py=y-h/2;if(px+w>W-10){px=W-10-w}}
    else{px=Math.max(12,Math.min(W-w-12,x-w/2+(l.dx||0)));py=l.below?y+8:y-h-(l.up??10);for(let k=0;k<60&&box.some(b=>px<b[2]+6&&px+w>b[0]-6&&py<b[3]+2&&py+h>b[1]-2);k++)py+=l.below?6:-6;if(!l.below&&y-py-h>14)wire(x,py+h+2,x,y-4)}
    box.push([px,py,px+w,py+h]);e.style.transform=`translate(${px}px,${py}px)`}
  const N=+q.get('n')||o.samples;(function go(){for(let k=0;k<2&&S.n<N;k++)S.sample(v.shift);S.n<N?requestAnimationFrame(go):document.documentElement.dataset.ready='yes'})();
})();
