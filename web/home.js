'use strict';
(async()=>{
const $=s=>document.querySelector(s),T=0,NM=1,IND=2,PL=3,LO=4,LA=5,AMT=6,CHG=7,CAP=8,mob=()=>innerWidth<=760,still=matchMedia('(prefers-reduced-motion:reduce)').matches;
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const D=await(await fetch('home.json',{cache:'no-store'})).json(),R=D.rows,total=R.reduce((s,r)=>s+(r[AMT]||0),0);
const sg=v=>v==null?'—':Math.abs(v)<.05?'0.0%':(v>0?'＋':'−')+Math.abs(v).toLocaleString('en-US',{minimumFractionDigits:1,maximumFractionDigits:1})+'%',cls=v=>v>0?'up':v<0?'dn':'',money=v=>v==null?'—':v>=1e4?(v/1e4).toFixed(1)+' 兆':Math.round(v).toLocaleString('en-US')+' 億';
/* ---------- 資料是否過期 ---------- */
const quality=()=>{const w=dataWarnings({...D,health:D.health});$('#quality').innerHTML=w.map(m=>`<p>${esc(m)}</p>`).join('');$('.stale').hidden=!w.length};quality();setInterval(quality,60000);
/* ---------- 公司清單 ---------- */
{let sort='a',word='';const big=r=>r[CAP]>200&&r[CHG]!=null,order={a:(a,b)=>(b[AMT]||0)-(a[AMT]||0),m:(a,b)=>(b[CAP]||0)-(a[CAP]||0),up:(a,b)=>b[CHG]-a[CHG],dn:(a,b)=>a[CHG]-b[CHG]};
const draw=()=>{const w=word.trim().toLowerCase();let L=R;if(w)L=L.filter(r=>r[T].startsWith(w)||r[NM].toLowerCase().includes(w)||D.inds[r[IND]].includes(w));else if(sort==='up'||sort==='dn')L=L.filter(big);
  const all=L.length;L=[...L].sort(order[w&&(sort==='up'||sort==='dn')?'a':sort]).slice(0,20);
  $('#rows').innerHTML=L.map((r,i)=>`<li><a href="map.html#co-${esc(r[T])}"><i>${i+1}</i><b>${esc(r[NM])}</b><small>${esc(r[T])}　${esc(D.inds[r[IND]])}</small><span class="${cls(r[CHG])}">${sg(r[CHG])}</span><em>${money(sort==='m'?r[CAP]:r[AMT])}</em></a></li>`).join('')||'<li class="none">找不到符合的公司。試試股票代號。</li>';
  $('#rowsnote').textContent=(w?`符合 ${all} 家${all>20?'，列出前 20 家':''}。`:sort==='up'||sort==='dn'?'前 20 名，只列市值 200 億元以上。':'前 20 名。')+'點一家公司，看它的供應商與客戶。右欄是'+(sort==='m'?'市值。':'成交額。')};
$('#find').hidden=$('.tabs').hidden=false;$('#find').onsubmit=e=>{e.preventDefault();const a=$('#rows a');if(word&&a)location.href=a.href};$('#q').oninput=e=>{word=e.target.value;draw()};
$('.tabs').onclick=e=>{const b=e.target.closest('button');if(!b)return;sort=b.dataset.s;document.querySelectorAll('.tabs button').forEach(x=>x.setAttribute('aria-pressed',x===b));draw()}}
/* ---------- 逐盞燈打光：每格兩次，打滿就停 ---------- */
function develop(S,canvas,view,N,ready){let id=0;const step=()=>{id=0;const k=S.n<4?4:2;for(let i=0;i<k&&S.n<N;i++)S.sample(view.shift);if(S.n>=(still?N:10))canvas.classList.add('on');if(S.n<N)id=requestAnimationFrame(step);else ready?.()};return {go(){if(!id)id=requestAnimationFrame(step)},stop(){cancelAnimationFrame(id);id=0}}}
const aim=(S,v,w,h,turn=0)=>{const c=S.cam,x=v.pos[0]-v.at[0],z=v.pos[2]-v.at[2],a=Math.cos(turn),b=Math.sin(turn);c.fov=v.fov;c.aspect=w/h;c.position.set(v.at[0]+x*a+z*b,v.pos[1],v.at[2]-x*b+z*a);c.lookAt(...v.at);c.updateProjectionMatrix()};
const wire=(box,x1,y1,x2,y2)=>{const i=document.createElement('i');i.className='wire';i.style.cssText=`left:${x1}px;top:${y1}px;width:${Math.hypot(x2-x1,y2-y1)}px;transform:rotate(${Math.atan2(y2-y1,x2-x1)}rad)`;box.append(i)};
const label=(box,html)=>{const e=document.createElement('div');e.className='lab';e.innerHTML=html;box.append(e);return e};
const quit=(c,S)=>{c.addEventListener('webglcontextlost',e=>{e.preventDefault();c.classList.remove('on')})};
/* ---------- 首屏：石膏台灣 ---------- */
async function hero(){
  const view=()=>mob()?{pos:[-6,9.4,7.4],at:[0,.12,-.12],fov:26,shift:[-.03,.15]}:{pos:[-8.7,8.3,.55],at:[0,.1,0],fov:17.8*Math.max(1,1.6/(cv.clientWidth/cv.clientHeight)),shift:[-.08,.135]};
  const cv=$('#land'),box=$('#labs'),tip=$('#tip'),S=studio(cv,{reach:3,map:mob()?1024:2048});quit(cv);
  floor(S);const land=await terrain(S,{step:mob()?2:1});S.scene.add(land);
  const M={};for(const c of R){if(!c[AMT]||c[LO]==null)continue;const t=M[c[PL]]??={n:D.places[c[PL]].replace(/（.*）/,''),a:0,x:0,z:0,l:[]};t.a+=c[AMT];t.x+=GX(c[LO])*c[AMT];t.z+=GZ(c[LA])*c[AMT];t.l.push(c)}
  // 體積等於成交額占全市場的比重，所以每天的總體積相同，比的是分布。
  const L=Object.values(M).sort((a,b)=>b.a-a.a),K=.211/total,f=5857/total;
  for(const t of L){t.x/=t.a;t.z/=t.a;t.hx=t.x;t.hz=t.z;t.r=.017*Math.pow(t.a*f,.27)+.006;t.h=K*t.a/(Math.PI*t.r*t.r)}
  for(let k=0;k<260;k++)for(let i=0;i<L.length;i++){const a=L[i];a.x+=(a.hx-a.x)*.02;a.z+=(a.hz-a.z)*.02;for(let j=i+1;j<L.length;j++){const b=L[j];let dx=b.x-a.x,dz=b.z-a.z,q=Math.hypot(dx,dz)||1e-4,o=(a.r+b.r)*1.05-q;if(o>0){const w=b.a/(a.a+b.a);dx/=q;dz/=q;a.x-=dx*o*w;a.z-=dz*o*w;b.x+=dx*o*(1-w);b.z+=dz*o*(1-w)}}}
  // 資金極度集中時柱子會太高。整體等比例縮短，直到最高的一根留在畫面內。
  let W=cv.clientWidth,H=cv.clientHeight,V=view(),turn=0;S.size(W,H,1);aim(S,V,W,H);
  for(let i=0;i<60&&L.some(t=>S.spot(new THREE.Vector3(t.x,land.heightAt(t.x,t.z)+t.h,t.z-t.r),V.shift,W,H)[1]<(mob()?88:62));i++)for(const t of L)t.h*=.96;
  const mesh=new THREE.InstancedMesh(new THREE.CylinderGeometry(1,1,1,40,1),new THREE.MeshLambertMaterial(),L.reduce((s,t)=>s+t.l.length,0)),m=new THREE.Matrix4(),q=new THREE.Quaternion();let k=0;mesh.castShadow=mesh.receiveShadow=true;
  for(const t of L){t.l.sort((a,b)=>b[AMT]-a[AMT]);let y=land.heightAt(t.x,t.z)-.02;t.base=y;t.l.forEach((c,i)=>{const h=t.h*c[AMT]/t.a+(i?0:.02),s=i%2&&h>.004?.965:1;m.compose(new THREE.Vector3(t.x,y+h/2,t.z),q,new THREE.Vector3(t.r*s,h,t.r*s));mesh.setMatrixAt(k,m);mesh.setColorAt(k++,tone(c[CHG]));y+=h});t.top=y}
  S.scene.add(mesh);
  const names=()=>{box.textContent='';const small=mob(),side=small?{x:.6,y:.15,dir:1,gap:25}:{x:.262,y:.15,dir:-1,gap:32},P=L.slice(0,small?3:5).map(t=>({t,p:S.spot(new THREE.Vector3(t.x,t.top,t.z),V.shift,W,H)})).sort((a,b)=>a.p[1]-b.p[1]);let last=-99;
    P.forEach(({t,p:[x,y]},i)=>{const e=label(box,`${esc(t.n)}<b>${Math.round(t.a/total*100)}%</b>`),w=e.offsetWidth,h=e.offsetHeight,X=side.x*W,right=side.dir>0,py=Math.max(last+side.gap,small?118:112,Math.min(y-h/2,side.y*H+side.gap*i)),px=right?Math.min(X,W-w-10):X-w;last=py;e.style.transform=`translate(${px}px,${py}px)`;wire(box,right?px-6:X+6,py+h/2,x,y)});box.classList.remove('quiet')};
  const N=mob()?72:96;let run;
  const fit=()=>{W=cv.clientWidth;H=cv.clientHeight;const small=mob();V=view();S.size(W,H,Math.min(devicePixelRatio,small?2:1.5));aim(S,V,W,H,turn);S.reset();names();run.go()};
  run=develop(S,cv,{get shift(){return V.shift}},N);
  await document.fonts.ready;fit();let tm;new ResizeObserver(()=>{if(cv.clientWidth===W&&Math.abs(cv.clientHeight-H)<90)return;clearTimeout(tm);tm=setTimeout(fit,160)}).observe(cv);
  // 拖曳轉動台灣，點一疊看是哪些公司。
  let grab=null;const near=(x,y)=>{let best=null,d=1e9;for(const t of L){const [ax,ay]=S.spot(new THREE.Vector3(t.x,t.top,t.z),V.shift,W,H),[bx,by]=S.spot(new THREE.Vector3(t.x,t.base,t.z),V.shift,W,H),[ex]=S.spot(new THREE.Vector3(t.x,t.top,t.z+t.r),V.shift,W,H),r=Math.max(9,Math.abs(ex-ax)+3),u=Math.max(0,Math.min(1,((x-ax)*(bx-ax)+(y-ay)*(by-ay))/((bx-ax)**2+(by-ay)**2||1))),q=Math.hypot(x-ax-(bx-ax)*u,y-ay-(by-ay)*u);if(q<r){const depth=S.cam.position.distanceTo(new THREE.Vector3(t.x,t.top,t.z));if(depth<d){d=depth;best=t}}}return best};
  const show=(x,y)=>{const t=near(x,y);tip.hidden=!t;if(!t)return;tip.innerHTML=`<b>${esc(t.n)}</b>　${(t.a/total*100).toFixed(1)}%<br>${t.l.length} 家公司<br>`+t.l.slice(0,3).map(c=>`${esc(c[NM])} <span class="${cls(c[CHG])}">${sg(c[CHG])}</span>`).join('<br>');const w=tip.offsetWidth,h=tip.offsetHeight;tip.style.transform=`translate(${Math.max(10,Math.min(W-w-10,x+16))}px,${Math.max(10,Math.min(H-h-10,y-h-12))}px)`};
  cv.onpointerdown=e=>{grab={x:e.clientX,t:turn,far:0};cv.setPointerCapture(e.pointerId)};
  cv.onpointermove=e=>{const b=cv.getBoundingClientRect();if(!grab){if(e.pointerType==='mouse')show(e.clientX-b.left,e.clientY-b.top);return}const d=e.clientX-grab.x;grab.far=Math.max(grab.far,Math.abs(d));if(grab.far<6)return;tip.hidden=true;cv.classList.add('drag');box.classList.add('quiet');turn=Math.max(-.75,Math.min(.3,grab.t+d/W*1.8));aim(S,V,W,H,turn);S.reset();run.go()};
  const drop=e=>{if(!grab)return;const far=grab.far;grab=null;cv.classList.remove('drag');if(far<6){const b=cv.getBoundingClientRect();if(e.type==='pointerup')show(e.clientX-b.left,e.clientY-b.top)}else names()};
  cv.onpointerup=cv.onpointercancel=drop;cv.onpointerleave=e=>{if(e.pointerType==='mouse'&&!grab)tip.hidden=true};addEventListener('scroll',()=>{tip.hidden=true},{passive:true});
}
/* ---------- 供應線：捲到才畫 ---------- */
async function supply(){
  const cv=$('#lines'),box=$('#pegs'),W=cv.clientWidth,H=cv.clientHeight,small=W<=760,S=studio(cv,{sun:[-.55,.75,.95],reach:small?4:8,cone:.14,skyShare:.5,front:1,map:small?1024:2048});quit(cv);
  const high=6.4,half=high*W/H/2,F=small?Math.min(1.15,half*.62):1.32,ox=small?-half+.62*F+.25:-half+1.75*F,oy=small?.35:0,hold=new THREE.Group();hold.add(await terrain(S,{step:small?2:1,ex:3.4,lift:.17}));const land=hold.children[0];hold.rotation.x=Math.PI/2;hold.scale.setScalar(F);hold.position.set(ox,oy,0);S.scene.add(hold);
  const wall=new THREE.Mesh(new THREE.PlaneGeometry(60,60),S.plaster());wall.position.z=.002;wall.receiveShadow=true;S.scene.add(wall);
  const C=D.customers.slice(0,24),ord=[];C.forEach((c,i)=>i%2?ord.push(c):ord.unshift(c));
  const gap=.7,sum=ord.reduce((s,c)=>s+Math.sqrt(c.l.length)+gap,0),X=half-(small?1.45:2.6),bend=small?.55:.9,span=high*.86,unit=span/sum;let u=0;
  const pm=S.plaster(),mats=new Map(),mat=c=>{const k=tone(c).getHexString();if(!mats.has(k))mats.set(k,new THREE.MeshLambertMaterial({color:tone(c)}));return mats.get(k)};
  for(const c of ord){const w=Math.sqrt(c.l.length),t=(u+(w+gap)/2)/sum;u+=w+gap;c.y=span*(.5-t);c.x=X-bend*Math.pow(t*2-1,2);c.r=unit*w*.42;
    const p=new THREE.Mesh(new THREE.CylinderGeometry(c.r,c.r,.5,36),pm);p.rotation.x=Math.PI/2;p.position.set(c.x,c.y,.25);p.castShadow=p.receiveShadow=true;S.scene.add(p);
    const l=c.l.map(i=>R[i]).filter(r=>r[LO]!=null).sort((a,b)=>b[LA]-a[LA]);l.forEach((s,i)=>{const gx=GX(s[LO]),gz=GZ(s[LA]),x=ox+gx*F,y=oy-gz*F,z=land.heightAt(gx,gz)*F+.01,q=l.length>1?i/(l.length-1)-.5:0,ex=c.x-c.r*Math.sqrt(1-(q*1.7)**2),ey=c.y-q*1.7*c.r,ez=.34+((i*7)%5)*.024,d=Math.hypot(ex-x,ey-y);
      const m=new THREE.Mesh(new THREE.TubeGeometry(new THREE.CubicBezierCurve3(new THREE.Vector3(x,y,z),new THREE.Vector3(x+d*.22,y+d*.05,z+d*.1),new THREE.Vector3(ex-d*.38,ey,ez+d*.03),new THREE.Vector3(ex,ey,ez)),42,small?.0085:.0095,6),mat(s[CHG]));m.castShadow=m.receiveShadow=true;S.scene.add(m)})}
  const v={pos:[0,0,high/2/Math.tan(10*Math.PI/180)],at:[0,0,0],fov:20,shift:[0,0]};S.size(W,H,Math.min(devicePixelRatio,small?2:1.5));aim(S,v,W,H);
  for(const c of C.slice(0,small?5:7)){const e=label(box,`${esc(c.n.replace(/（.*）/,''))}<b>${c.l.length}</b>`),[x,y]=S.spot(new THREE.Vector3(c.x+c.r,c.y,.5),v.shift,W,H);e.style.transform=`translate(${Math.min(W-e.offsetWidth-8,x+10)}px,${y-e.offsetHeight/2}px)`}
  develop(S,cv,v,small?72:112).go();
}
try{if(!window.THREE||!document.createElement('canvas').getContext('webgl'))throw Error('no webgl');await hero()}catch(e){console.warn('改用靜態圖',e);$('.threads').classList.add('none');return}
if(D.customers.length)new IntersectionObserver((e,o)=>{if(!e[0].isIntersecting)return;o.disconnect();supply().catch(x=>{console.warn(x);$('.threads').classList.add('none')})},{rootMargin:'500px'}).observe($('.threads'));
})();
