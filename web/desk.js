'use strict';
{
/* 前端只顯示快照裡算好的數字，不重算指標。金額單位：快照為元，畫面為億元。 */
const $=i=>document.getElementById(i),main=$('main');
const E=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const VEN={TWSE:'上市',TPEX:'上櫃',SYN:'合成市場',ALL:'上市＋上櫃'},INV={total:'三大法人',foreign:'外資',trust:'投信',dealer:'自營商'},VAL={G:'逐日收盤',F:'期末收盤'};
const WHY={flow_missing:'法人檔未取得',flow_isolated:'與官方合計不符，已隔離',flow_withheld:'授權不公開',price_missing:'缺收盤價',history_short:'歷史天數不足',unregistered_action:'疑似公司行動未登錄',end_price_missing:'期末缺價'};
const NAV=[['market','市場'],['theme','主題'],['co','公司'],['chain','供應鏈'],['brief','晨會'],['data','資料']];
const num=(v,d=2)=>v==null?'—':(v<0&&Math.abs(v)>=.5*10**-d?'−':v>0&&v>=.5*10**-d?'＋':'')+Math.abs(v).toLocaleString('en-US',{minimumFractionDigits:d,maximumFractionDigits:d});
const yi=(v,d=2)=>v==null?'—':num(v/1e8,d),pc=(v,d=1)=>v==null?'—':num(v,d)+'%';
const cl=v=>v==null?'mu':v>0?'up':v<0?'dn':'';
const val=(v,f=yi)=>{const t=f(v);return `<span class="${v==null?'mu':/^[＋−]/.test(t)?cl(v):''}">${t}</span>`};
const A=(u,t)=>/^https:\/\//.test(u)?`<a href="${E(u)}" target="_blank" rel="noopener noreferrer">${E(t)}</a>`:E(t);
const btn=(k,v,t,on,x='')=>`<button type="button" data-${k}="${E(v)}" aria-pressed="${!!on}" ${x}>${E(t)}</button>`;
const lk=(k,v,t)=>`<button type="button" class="link" data-${k}="${E(v)}">${E(t)}</button>`;
const tpe=t=>new Date(t).toLocaleString('zh-TW',{timeZone:'Asia/Taipei',year:'numeric',month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',hour12:false});
const mon=p=>+p.slice(5,7)+' 月';

const DB={};let S,N,T,I,api=false;
const st={cls:'official',scope:null,inv:'total',val:'G',layer:null,chart:null,win:1,theme:null,co:null,trail:[],deep:false,pair:[0,1],frame:null,sort:'d1',rm:'fixed',all:false};

async function load(cls){
  if(DB[cls])return DB[cls];
  if(window.TWP_DATA)return DB[cls]=window.TWP_DATA[cls]||null;
  for(const p of ['internal','public'])try{
    const r=await fetch(`data/${p}/${cls}/latest.json`,{cache:'no-store'});if(!r.ok)continue;
    const l=await r.json(),s=await fetch(`data/${p}/${cls}/${l.file}`);if(s.ok)return DB[cls]=await s.json();
  }catch(e){}
  return null;
}
async function use(cls){
  const s=await load(cls);
  if(!s){if(cls==='official'){main.innerHTML='<h1>還沒有正式資料快照</h1><p>請先執行 <code>python3 -m twpulse daily</code>。</p>';return false}return false}
  S=s;st.cls=cls;N=Object.fromEntries(s.sec.map(x=>[x[0],{sid:x[0],tk:x[1],name:x[2],iid:x[3],ven:x[4],ind:x[5],px:x[6],chg:x[7],amt:x[8],st:x[9]}]));
  T=Object.fromEntries(s.themes.map(t=>[t.id,t]));I={};
  for(const k in s.issuers)I[k]={name:s.issuers[k],sids:[]};
  for(const k in N)(I[N[k].iid]??={name:N[k].name,sids:[]}).sids.push(k);
  st.scope=s.default_scope;st.layer=s.themes.some(t=>t.layer==='industry')?'industry':'research';
  st.theme=null;st.co=null;st.trail=[];st.frame=null;st.win=1;st.chart=null;st.pair=[0,1];
  $('demo').hidden=cls!=='synthetic';
  const top=themes()[0];st.theme=(top||s.themes[0]).id;
  st.co=N[topOf(T[st.theme])||'TWSE:2330']?.iid||s.sec[0][3];
  const hub='TW-22099131';st.hub=s.edges.some(e=>e.src===hub||e.dst===hub)?hub:s.edges[0]?.src;st.trail=st.hub?[st.hub]:[];
  return true;
}
/* ---- 取值 ---- */
const R=(t,sc=st.scope,inv=st.inv,v=st.val)=>t.r[sc]?.[inv]?.[v];
const W=(t,n=st.win,sc)=>R(t,sc)?.w[n];
const amt=w=>w?(w.v??w.p):null;
const topOf=t=>W(t,1)?.top;
const themes=(layer=st.layer)=>S.themes.filter(t=>t.layer===layer&&t.op[st.scope]).sort((a,b)=>(amt(W(b))??-1e18)-(amt(W(a))??-1e18));
const rev=iid=>{const r=S.revenue[iid],p=r&&Object.keys(r).sort().pop();return p?{p,...r[p]}:null};
const part=w=>w&&w.v==null&&w.p!=null?`<span class="tag w" title="${E(Object.entries(w.why).map(([k,c])=>WHY[k]+' '+c+' 筆').join('、'))}">只涵蓋 ${w.ok}／${w.ex} 檔</span>`:'';
const flowOf=(sid,n)=>S.flows[sid]?.[st.inv]?.[st.val]?.[{1:0,5:1,20:2}[n]];
const go=h=>{if(location.hash==='#'+h)route();else location.hash=h};
const hs=s=>s.replace(':','-').replace('@','--');
const unhs=h=>S.sec.find(x=>hs(x[0])===h)?.[0];

/* ---- 共用元件 ---- */
function controls(o={}){
  const v=S.scopes.map(s=>btn('scope',s,VEN[s],st.scope===s)).join('');
  return `<div class="ctl">${S.scopes.length>1&&!o.noscope?`<div><span>市場</span>${v}</div>`:''}<div><span>法人</span>${Object.entries(INV).map(([k,t])=>btn('inv',k,t,st.inv===k)).join('')}</div>`+
   `<div><span>視窗</span>${[1,5,20].map(n=>btn('win',n,n===1?'當日':n+' 日',st.win===n)).join('')}</div><div><span>估價</span>${Object.entries(VAL).map(([k,t])=>btn('val',k,t,st.val===k)).join('')}</div></div>`;
}
function bars(rows){
  const mx=Math.max(...rows.map(r=>r.v),0),mn=Math.min(...rows.map(r=>r.v),0),sp=(mx-mn)||1,z=-mn/sp*100;
  return `<div class="bars" style="--z:${z}%">`+rows.map(r=>`<div class="r"><span>${r.h}</span><span class="t"><i style="left:${r.v<0?z-(-r.v/sp*100):z}%;width:${Math.max(.4,Math.abs(r.v)/sp*100)}%;background:var(--${r.v<0?'dn':'up'})"></i></span><b class="n">${yi(r.v)}</b></div>`).join('')+'</div>';
}
const obs=new ResizeObserver(es=>es.forEach(e=>{const w=Math.round(e.contentRect.width);if(w&&e.target._w!==w){e.target._w=w;e.target._d?.(w)}}));
function plot(id,fn){const el=$(id);if(!el)return;el._d=w=>{el.innerHTML=fn(w)};el._w=el.clientWidth;el._d(el.clientWidth);obs.observe(el)}
const asinh=(v,u,m)=>Math.asinh(v/u)/Math.asinh(m/u);
function place(items,x0,y0,x1,y1){                    // 標籤避讓：放不下就不放，滑過或看表
  const bx=items.map(a=>[a.x-a.r,a.y-a.r,a.x+a.r,a.y+a.r]);
  for(const a of items){const w=a.t.length*13.5+4;
    for(const [cx,cy] of [[a.x,a.y-a.r-10],[a.x,a.y+a.r+11],[a.x+a.r+w/2+4,a.y],[a.x-a.r-w/2-4,a.y]]){
      const b=[cx-w/2,cy-8,cx+w/2,cy+8];
      if(b[0]<x0||b[2]>x1||b[1]<y0||b[3]>y1||bx.some(q=>b[0]<q[2]&&b[2]>q[0]&&b[1]<q[3]&&b[3]>q[1]))continue;
      a.lab=[cx,cy];bx.push(b);break}}
  return items;
}
function bubble(w,o){
  const h=Math.max(330,Math.min(500,w*.62)),L=54,B=46,Tp=14,Rr=10,pw=w-L-Rr,ph=h-Tp-B;
  const X=v=>L+pw/2*(1+o.fx(v)),Y=v=>Tp+ph/2*(1-o.fy(v)),mx=Math.max(...o.d.map(a=>a.s),1),rm=Math.min(27,w/22);
  let s=`<svg viewBox="0 0 ${w} ${h}" height="${h}" role="group" aria-label="${E(o.label)}">`;
  s+=`<rect x="${X(0)}" y="${Tp}" width="${L+pw-X(0)}" height="${Y(0)-Tp}" fill="var(--soft)"/>`;
  for(const v of o.tx)s+=`<path d="M${X(v)} ${Tp}V${Tp+ph}" stroke="var(--${v?'grid':'mute'})"/><text class="m" x="${X(v)}" y="${Tp+ph+17}" text-anchor="middle">${v}</text>`;
  for(const v of o.ty)s+=`<path d="M${L} ${Y(v)}H${L+pw}" stroke="var(--${v?'grid':'mute'})"/><text class="m" x="${L-7}" y="${Y(v)+4}" text-anchor="end">${v}</text>`;
  s+=`<text class="m" x="${L+pw/2}" y="${h-5}" text-anchor="middle">${E(o.xl)}</text>`;
  o.q.forEach((t,i)=>{const r=i%2,b=i>1;s+=`<text class="m" x="${r?L+pw-7:L+7}" y="${b?Tp+ph-9:Tp+17}" text-anchor="${r?'end':'start'}">${t}</text>`});
  const it=place(o.d.map(a=>({...a,x:X(a.a),y:Y(a.b),r:Math.max(5,rm*Math.sqrt(a.s/mx))})).sort((a,b)=>b.r-a.r),L,Tp+22,L+pw,Tp+ph-22);
  if(o.path?.length>1)s+=`<polyline fill="none" stroke="var(--ink)" stroke-dasharray="3 4" points="${o.path.map(p=>X(p[0])+','+Y(p[1])).join(' ')}"/>`;
  for(const a of it)s+=`<g tabindex="0" role="button" data-t="${a.id}" data-tip="${E(a.tip)}" aria-label="${E(a.tip.replace(/\n/g,'，'))}"><circle cx="${a.x}" cy="${a.y}" r="${Math.max(a.r,14)}" fill="transparent"/><circle class="mk" cx="${a.x}" cy="${a.y}" r="${a.r}" fill="var(--${a.c>0?'up':'dn'})" fill-opacity=".78" stroke="var(--bg)" stroke-width="2"/></g>`;
  for(const a of it)if(a.lab)s+=`<text x="${a.lab[0]}" y="${a.lab[1]+4}" text-anchor="middle" pointer-events="none" style="paint-order:stroke;stroke:var(--bg);stroke-width:4px;font-weight:500">${E(a.t)}</text>`;
  return s+'</svg>';
}
const nice=m=>{const p=10**Math.floor(Math.log10(m));return [1,2,2.5,5,10].map(k=>k*p).find(v=>v>=m)};
const ticks=(m,k=2)=>{const s=nice(m/k),o=[];for(let v=-Math.floor(m/s)*s;v<=m+1e-9;v+=s)o.push(+v.toFixed(6));return o};

/* ---- 市場 ---- */
function rotData(){
  const f=st.frame!=null?S.frames[st.frame]:null;
  return S.themes.filter(t=>t.layer===st.layer).map(t=>{
    const r=f?f.t[t.id]?.[st.inv+st.val]:null,a=R(t);
    const x=f?r?.[1]:a?.x,y=f?r?.[2]:a?.y,z=f?r?.[3]:a?.w[20].v,ph=f?r?.[4]:a?.phase;
    return x==null||y==null?null:{id:t.id,t:t.name,a:x/1e8,b:y/1e8,s:Math.abs(z)/1e8,c:x,tip:`${t.name}　${ph}\n五日 ${yi(x)} 億\n短長日均差 ${yi(y)} 億／日\n二十日 ${yi(z)} 億`}}).filter(Boolean);
}
function rotation(w){
  const d=rotData(),ref=S.frames.length?S.frames.flatMap(f=>Object.values(f.t).map(t=>t[st.inv+st.val])).filter(r=>r[2]!=null):d.map(a=>[0,a.a*1e8,a.b*1e8]);
  const mx=Math.max(...ref.map(r=>Math.abs(r[1])))/1e8*1.08,my=Math.max(...ref.map(r=>Math.abs(r[2])))/1e8*1.08,ux=mx/12,uy=my/12;
  const tk=(m)=>{const a=nice(m*.12),b=nice(m*.42);return [-b,-a,0,a,b].filter(v=>Math.abs(v)<m)};
  const path=st.frame!=null?S.frames.slice(Math.max(0,st.frame-5),st.frame+1).map(f=>f.t[st.theme]?.[st.inv+st.val]).filter(r=>r?.[2]!=null).map(r=>[r[1]/1e8,r[2]/1e8]):null;
  return bubble(w,{d,path,fx:v=>asinh(v,ux,mx),fy:v=>asinh(v,uy,my),tx:tk(mx),ty:tk(my),xl:'五日淨額（億元）',label:'板塊輪動圖',q:['賣超緩和','買超增強','賣超加深','買超放緩']});
}
function matrixData(){
  return themes().map(t=>{const q=t.ratio[st.scope]?.[st.win],o=t.op[st.scope],w=W(t);
    return q==null||o.median==null||st.inv!=='total'?null:{id:t.id,t:t.name,a:q*100,b:o.median,s:t.mkt[st.scope].amt,c:q,tip:`${t.name}\n淨額占成交額 ${pc(q*100,2)}\n營收年增中位數 ${pc(o.median)}（${o.n}／${o.N} 家）\n法人淨額 ${yi(amt(w))} 億`}}).filter(Boolean);
}
function matrix(w){
  const d=matrixData(),mx=Math.max(...d.map(a=>Math.abs(a.a)))*1.12,my=Math.max(...d.map(a=>Math.abs(a.b)))*1.18;
  return bubble(w,{d,fx:v=>v/mx,fy:v=>v/my,tx:ticks(mx),ty:ticks(my),xl:'法人淨額占成交額（%）',label:'資金與營收矩陣',q:['營收成長、法人賣','營收成長、法人買','營收衰退、法人賣','營收衰退、法人買']});
}
function arrivals(){
  const v=S.venues,m={complete:['已到檔','o'],withheld:['授權不公開','w'],absent:['未取得','b'],partial:['不完整','w']};
  const rows=Object.entries(v).flatMap(([k,x])=>[['quote','行情'],['flow','法人']].map(([d,t])=>`<div><span>${VEN[k]}${t}</span><span class="tag ${m[x[d]][1]}">${m[x[d]][0]}</span></div>`)).join('');
  const h=Math.max(...Object.values(v).map(x=>x.days.length));
  return `<aside class="arr" aria-label="今日到檔"><h2>${E(S.trade_day)}　${S.status==='complete'?'資料到齊':'暫定，尚未到齊'}</h2>${rows}<div><span>歷史累積</span><span class="n">${h}／20 個交易日</span></div><p class="meter" style="max-width:none"><i style="width:${Math.min(100,h*5)}%"></i></p></aside>`;
}
function market(){
  const b=S.brief.market,ts=themes(),hasRot=S.themes.some(t=>R(t)?.y!=null)||S.frames.length,hasMat=matrixData().length>2;
  const ch=st.chart&&(st.chart==='rot'?hasRot:hasMat)?st.chart:hasRot?'rot':hasMat?'mat':'none';
  const rows=ts.map(t=>({t,w:W(t)})).filter(r=>amt(r.w)!=null);
  const layers=[['industry','官方產業'],['research','研究主題']].filter(([l])=>S.themes.some(t=>t.layer===l));
  let h=`<div class="hero"><div><h1>${E(b.headline)}</h1><ol class="br">${b.lines.map(l=>`<li>${E(l)}</li>`).join('')}</ol></div>${arrivals()}</div>`;
  h+=`<section>${controls()}<div class="row" style="justify-content:space-between;margin-bottom:12px"><div class="row">${layers.length>1?layers.map(([l,t])=>btn('layer',l,t,st.layer===l)).join(''):''}</div><div class="row">${hasMat&&hasRot?btn('chart','mat','資金 × 營收',ch==='mat'):''}${hasMat&&hasRot?btn('chart','rot','板塊輪動',ch==='rot'):''}</div></div>`;
  const reason=!rows.length?`${VEN[st.scope]}在這個條件下沒有可用的法人資料`:'';
  h+='<div class="wide"><div>';
  if(ch==='rot')h+=`<h2>誰的買盤在加速</h2><p class="sub">右上是五日買超而且比二十日平均更快。圓面積是二十日淨額。兩軸刻度非等距。點圓圈看成分。</p><div id="c1"></div>`+(S.frames.length?`<div class="row" style="margin-top:8px"><label for="fr">回放</label><input type="range" id="fr" min="0" max="${S.frames.length-1}" value="${st.frame??S.frames.length-1}"><b class="n" id="frd">${S.frames[st.frame??S.frames.length-1].day}</b></div><p class="sub">每一幀只用當日 23:59 前已知的資料。虛線是目前主題最近六幀的路徑。</p>`:'');
  else if(ch==='mat')h+=`<h2>錢流進的地方，營收有沒有跟上</h2><p class="sub">圓面積是成交額。紅色買超、綠色賣超。營收是全公司 ${mon(ts.find(t=>t.op[st.scope].period)?.op[st.scope].period||'0000-00')}數字，不能當成單一產品營收。</p><div id="c1"></div>`;
  else h+=`<h2>這個條件還畫不出圖</h2><div class="note"><p>${E(reason||'歷史天數不足，或目前只看單一法人。')}</p></div>`;
  if(!hasRot)h+=`<p class="note" style="margin-top:14px">板塊輪動圖需要 20 個交易日。每天收盤後累積一日，湊滿後自動開啟。</p>`;
  h+=`</div><div><h2>${VEN[st.scope]}${INV[st.inv]}淨額</h2><p class="sub">${st.win===1?'當日':st.win+' 日'}，億元。${st.scope==='ALL'&&S.scopes.length>1?'兩市場統計範圍不同，合計僅供參考。':''}</p>`;
  if(rows.length){const top=rows.length>16&&!st.all?[...rows.slice(0,8),...rows.slice(-8)]:rows;
    h+=bars(top.map(({t,w})=>({v:amt(w),h:lk('t',t.id,t.name)})))+(rows.length>16?`<p style="margin-top:10px">${btn('all',1,st.all?'只看前後八名':'看全部 '+rows.length+' 個',false)}</p>`:'')}
  else h+=`<div class="note"><p>${E(reason)}。</p><p>${st.scope==='TWSE'||st.scope==='ALL'?'上市三大法人沒有免費且可自動取用的開放資料。到「資料」頁匯入檔案後就會出現。':'五日與二十日要等天數累積足夠。'}</p></div>`;
  h+=`</div></div></section>`;
  h+=`<section><h2>扣掉最大一檔，還剩多少</h2><p class="sub">淨買超扣最大買超股，淨賣超扣最大賣超股。集中度是那一檔占同方向金額的比重。</p><div class="scroll"><table><thead><tr><th class="name">${st.layer==='industry'?'產業':'主題'}</th><th class="n">淨額 億</th><th>扣掉</th><th class="n">剩餘 億</th><th class="n">集中度</th><th class="n">買超檔數</th><th class="n">占成交額</th><th class="n">營收年增中位</th><th class="n">營收家數</th></tr></thead><tbody>`;
  h+=ts.map(t=>{const w=W(t),o=t.op[st.scope],q=t.ratio[st.scope]?.[st.win];return `<tr class="${t.id===st.theme?'sel':''}"><td class="name">${lk('t',t.id,t.name)} ${part(w)}</td><td class="n">${val(amt(w))}</td><td>${w?.top?lk('s',w.top,N[w.top].name):'<span class="mu">—</span>'}</td><td class="n">${val(w?w.res??w.pres:null)}</td><td class="n">${w?.conc==null?'—':(w.conc*100).toFixed(0)+'%'}</td><td class="n">${w&&w.ok?w.up+'／'+w.ex:'—'}</td><td class="n">${st.inv==='total'&&q!=null?pc(q*100,2):'—'}</td><td class="n">${val(o.median,pc)}</td><td class="n">${o.n}／${o.N}</td></tr>`}).join('')+'</tbody></table></div></section>';
  h+=diverge()+pairs();
  main.innerHTML=h;
  if(ch==='rot')plot('c1',rotation);if(ch==='mat')plot('c1',matrix);
  const fr=$('fr');if(fr)fr.oninput=()=>{st.frame=+fr.value;$('frd').textContent=S.frames[st.frame].day;$('c1')._d($('c1').clientWidth)};
}
function diverge(){
  const n=st.win===5?5:1,k=(S.diverge[st.scope+n]?st.scope:Object.keys(S.venues).find(v=>S.diverge[v+n])),d=S.diverge[k+n];
  if(!d)return '';
  const col=(t,c,rows,x)=>`<div><h3>${t}　<span class="n">${c}</span> 檔</h3><div class="scroll"><table><thead><tr><th>公司</th><th class="n">淨額 億</th><th class="n">營收年增</th></tr></thead><tbody>${rows.slice(0,8).map(r=>`<tr><td>${lk('s',r[0],N[r[0]].tk+' '+N[r[0]].name)}</td><td class="n">${val(r[1])}</td><td class="n">${val(r[2],pc)}</td></tr>`).join('')||'<tr><td colspan="3" class="mu">沒有</td></tr>'}</tbody></table></div></div>`;
  return `<section><h2>籌碼與營收方向相反</h2><p class="sub">${VEN[k]}，三大法人${n===1?'當日':'五日'}淨額對照${mon(d.buy[0]?.[3]||d.sell[0]?.[3]||'0000-00')}營收年增率。可比對 ${d.base} 檔，各列金額最大的 8 檔。這是差異清單，不是預測。</p><div class="two">${col('買超，但營收衰退',d.buy_n,d.buy)}${col('賣超，但營收成長',d.sell_n,d.sell)}</div></section>`;
}
function pairs(){
  const rt=S.themes.filter(t=>t.layer==='research');if(rt.length<2)return '';
  let [a,b]=st.pair;if(a===b)b=(a+1)%rt.length;
  const A1=rt[a],B1=rt[b],p=S.pairs.find(p=>(p.a===A1.id&&p.b===B1.id)||(p.a===B1.id&&p.b===A1.id)),u=p.r[st.inv+st.val][{1:0,5:1,20:2}[st.win]];
  const sel=(id,v)=>`<select id="${id}" aria-label="選擇主題">${rt.map((t,i)=>`<option value="${i}" ${i===v?'selected':''}>${E(t.name)}</option>`).join('')}</select>`;
  return `<section><h2>兩個題材是不是同一筆買盤</h2><p class="sub">同一檔股票在兩個主題都出現時，合併只算一次。</p><div class="row">${sel('pa',a)}<span>與</span>${sel('pb',b)}</div><div class="kpi" style="grid-template-columns:repeat(3,minmax(0,1fr))"><div><small>直接相加</small><b>${u.whole?yi(u.gross):'—'}</b></div><div style="border-top:0;border-left:1px solid var(--line)"><small>重複計入</small><b>${u.whole?yi(u.removed):'—'}</b></div><div style="border-top:0"><small>去重後</small><b>${u.whole?yi(u.net):'—'}</b></div></div><p>共同 ${p.shared.length} 檔　${p.shared.map(s=>lk('s',s,N[s].name)).join('、')||'沒有共同成分'}</p>${u.whole?'':'<p class="note">成分股的法人資料還不完整，先不給合併金額。共同成分名單仍可參考。</p>'}</section>`;
}

/* ---- 主題 ---- */
function daily(ids,sc){
  const ds=S.venues[sc==='ALL'?Object.keys(S.venues)[0]:sc].days,o=ds.map(()=>({v:0,h:0}));
  for(const s of ids){const q=S.series[s]?.[st.inv];if(!q)continue;q.forEach((v,i)=>{if(v!=null&&o[i]){o[i].v+=v;o[i].h++}})}
  return ds.map((d,i)=>({d,v:o[i].h?o[i].v:null}));
}
function columns(w,d){
  const h=190,L=52,B=24,mx=Math.max(...d.map(a=>a.v??0),0),mn=Math.min(...d.map(a=>a.v??0),0),sp=(mx-mn)||1,Y=v=>10+(mx-v)/sp*(h-B-18),bw=(w-L)/d.length,g=Math.min(24,Math.max(2,bw-2));
  return `<svg viewBox="0 0 ${w} ${h}" height="${h}" role="group" aria-label="逐日淨額長條圖"><path d="M${L} ${Y(0)}H${w}" stroke="var(--mute)"/><text class="m" x="${L-6}" y="${Y(0)+4}" text-anchor="end">0</text>${[mx,mn].filter(v=>Math.abs(v)/sp>.15).map(v=>`<text class="m" x="${L-6}" y="${Y(v)+4}" text-anchor="end">${yi(v,1)}</text>`).join('')}`+
   d.map((a,i)=>`<g data-tip="${a.d}\n${a.v==null?'未取得':yi(a.v)+' 億'}" tabindex="0" role="img" aria-label="${a.d} ${a.v==null?'未取得':yi(a.v)+' 億'}"><rect x="${L+i*bw}" y="0" width="${bw}" height="${h-B}" fill="transparent"/>${a.v==null?`<text class="m" x="${L+i*bw+bw/2}" y="${Y(0)-5}" text-anchor="middle">缺</text>`:`<rect class="mk" x="${L+i*bw+(bw-g)/2}" y="${Math.min(Y(a.v),Y(0))}" width="${g}" height="${Math.max(1,Math.abs(Y(a.v)-Y(0)))}" fill="var(--${a.v<0?'dn':'up'})"/>`}</g>`).join('')+
   `<text class="m" x="${L}" y="${h-5}">${d[0].d.slice(5)}</text>${d.length>1?`<text class="m" x="${w}" y="${h-5}" text-anchor="end">${d.at(-1).d.slice(5)}</text>`:''}</svg>`;
}
function theme(){
  const t=T[st.theme];
  const sc=t.op[st.scope]?(t.layer==='research'&&t.op.ALL?'ALL':st.scope):t.op.ALL?'ALL':Object.keys(t.op)[0];
  const w=W(t,st.win,sc),o=t.op[sc],rs=R(t,sc),mem=t.members.filter(s=>sc==='ALL'||N[s].ven===sc);
  const key={d1:s=>flowOf(s,1),d5:s=>flowOf(s,5),d20:s=>flowOf(s,20),yoy:s=>rev(N[s].iid)?.yoy,amt:s=>N[s].amt}[st.sort];
  const list=[...mem].sort((a,b)=>(key(b)??-1e18)-(key(a)??-1e18)),show=st.all?list:list.slice(0,40);
  const th=(k,x)=>`<th class="n"><button type="button" data-sort="${k}" aria-pressed="${st.sort===k}">${x}</button></th>`;
  const net=amt(w),dset=daily(mem,sc);
  let h=`<div class="row" style="margin-bottom:10px"><label for="ts">主題</label><select id="ts">${[['research','研究主題'],['industry','官方產業']].map(([l,x])=>{const a=S.themes.filter(q=>q.layer===l);return a.length?`<optgroup label="${x}">${a.map(q=>`<option value="${q.id}" ${q.id===t.id?'selected':''}>${E(q.name)}</option>`).join('')}</optgroup>`:''}).join('')}</select>${t.layer==='research'&&S.cls==='official'?'<span class="tag w">草稿分類，待研究員覆核</span>':''}</div>`;
  h+=`<h1>${E(t.name)}</h1><p>${E(t.definition)}</p>${controls({noscope:t.layer==='research'})}`;
  h+=`<div class="kpi"><div><small>${VEN[sc]}${st.win===1?'當日':st.win+' 日'}淨額，億</small><b>${val(net)}</b><em>${w&&w.v==null&&w.p!=null?`只涵蓋 ${w.ok}／${w.ex} 檔，不是主題總額`:w?.v!=null?`${w.ok}／${w.ex} 檔到齊`:Object.entries(w?.why||{}).map(([k])=>WHY[k]).join('、')||'法人檔未取得'}</em></div>`+
     `<div><small>買超／賣超檔數</small><b>${w?.ok?w.up+'／'+w.dn:'—'}</b><em>${w?.flat?w.flat+' 檔無買賣超':''}</em></div>`+
     `<div><small>扣掉最大同向股</small><b>${val(w?(st.rm==='daily'?w.rd:w.res??w.pres):null)}</b><em>${w?.top?(st.rm==='daily'?'逐日各扣當日最大':N[w.top].name+' '+yi(flowOf(w.top,st.win))):''}</em></div>`+
     `<div><small>${o.period?mon(o.period):''}營收年增中位數</small><b>${val(o.median,pc)}</b><em>${o.n}／${o.N} 家，${o.up} 家成長${o.both!=null?`，其中 ${o.both} 家當日獲買超`:''}</em></div></div>`;
  h+=`<div class="row">${btn('rm','fixed','固定扣同一檔',st.rm==='fixed')}${btn('rm','daily','逐日扣當日最大',st.rm==='daily')}</div>`;
  h+=`${dset.length>1?`<section><h2>逐日淨額</h2><p class="sub">億元，逐日收盤估價。${dset.length<20?`目前累積 ${dset.length} 日。`:''}標「缺」的日子沒有資料，不以零代替。</p><div id="c2"></div></section>`:'<p class="note" style="margin-top:18px">逐日走勢從第二個交易日開始畫。目前累積 1 日。</p>'}`;
  h+=`<section><h2>成分股</h2><p class="sub">${mem.length} 檔。點欄位標題排序。${w?.v!=null?`明細加總 ${num(list.reduce((a,s)=>a+(flowOf(s,st.win)??0),0),0)} 元，與主題淨額一致。`:''}</p><div class="scroll"><table><thead><tr><th class="name">公司</th>${th('d1','當日 億')}${th('d5','5 日 億')}${th('d20','20 日 億')}${th('yoy','營收年增')}<th class="n">營收 億</th>${th('amt','成交額 億')}<th>市場</th></tr></thead><tbody>`+
    show.map(s=>{const c=N[s],r=rev(c.iid);return `<tr><td class="name">${lk('s',s,c.tk+' '+c.name)}</td>${[1,5,20].map(n=>`<td class="n">${val(flowOf(s,n))}</td>`).join('')}<td class="n">${r?.yoy==null?`<span class="mu">${E(r?.why||'—')}</span>`:val(r.yoy,pc)}</td><td class="n">${r?.v==null?'—':(r.v/1e8).toLocaleString('en-US',{maximumFractionDigits:1})}</td><td class="n">${c.amt==null?'—':(c.amt/1e8).toFixed(1)}</td><td class="sm mu">${VEN[c.ven]}</td></tr>`}).join('')+`</tbody></table></div>${list.length>40?`<p style="margin-top:12px">${btn('all',1,st.all?'只看前 40 檔':'看全部 '+list.length+' 檔',false)} ${csvBtn()}</p>`:`<p style="margin-top:12px">${csvBtn()}</p>`}</section>`;
  main.innerHTML=h;plot('c2',x=>columns(x,dset));
  $('ts').onchange=e=>go('theme-'+e.target.value);
}
const csvBtn=()=>window.TWP_DATA?'':'<button type="button" data-csv="1">下載明細 CSV</button>';

/* ---- 公司 ---- */
function company(){
  const c=I[st.co],sid=c.sids[0],s=N[sid],r=S.revenue[st.co]||{},ps=Object.keys(r).sort(),l=rev(st.co),ed=edgesOf(st.co);
  if(!s){main.innerHTML=`<h1>${E(c.name)}</h1><p>海外或未上市公司，沒有台股交易資料。</p><p>${lk('hub',st.co,'看供應鏈關係')}</p>`+evidence(ed,st.co);return}
  const ts=S.themes.filter(t=>t.members.includes(sid)),f=S.flows[sid],cur=T[st.theme];
  let h=`<h1>${E(s.tk)}　${E(s.name)}</h1><div class="row"><span class="tag">${VEN[s.ven]}</span>${ts.map(t=>btn('t',t.id,t.name,t.id===st.theme)).join('')}</div>`;
  if(!cur.members.includes(sid))h+=`<p class="sub" style="margin-top:10px">目前主題「${E(cur.name)}」沒有收錄這家公司。主題未切換。</p>`;
  h+=`<div class="kpi"><div><small>${S.trade_day.slice(5)} 收盤，元</small><b>${s.px??'—'}</b><em>${s.st==='traded'?`漲跌 ${num(s.chg)}`:{no_trade:'當日無成交',missing:'行情檔沒有這一檔'}[s.st]||''}</em></div><div><small>成交額，億</small><b>${s.amt==null?'—':(s.amt/1e8).toFixed(2)}</b></div><div><small>三大法人當日，億</small><b>${val(f?.total?.G?.[0])}</b><em>${f?'':'法人檔未取得'}</em></div><div><small>${l?mon(l.p):''}營收年增率</small><b>${l?.yoy==null?E(l?.why||'—'):val(l.yoy,pc)}</b><em>${l?.v==null?'':(l.v/1e8).toLocaleString('en-US',{maximumFractionDigits:2})+' 億，累計年增 '+pc(l.ytd)}</em></div></div>`;
  h+=`<div class="wide" style="margin-top:28px"><div><h2>法人買賣超</h2><p class="sub">億元。以逐日收盤價估算，不是實際成交淨額。</p>`;
  h+=f?`<div class="scroll"><table><thead><tr><th class="name">法人</th><th class="n">當日</th><th class="n">5 日</th><th class="n">20 日</th></tr></thead><tbody>${Object.entries(INV).map(([k,x])=>`<tr><td class="name">${x}</td>${[0,1,2].map(i=>`<td class="n">${val(f[k]?.G?.[i])}</td>`).join('')}</tr>`).join('')}</tbody></table></div><div id="c3" style="margin-top:16px"></div>`:`<div class="note"><p>${VEN[s.ven]}法人檔未取得，沒有估計值。</p></div>`;
  h+=`</div><div><h2>月營收</h2>${ps.length?`<div class="scroll"><table><thead><tr><th>月份</th><th class="n">營收 億</th><th class="n">年增率</th></tr></thead><tbody>${ps.reverse().map(p=>`<tr><td>${p.slice(0,7)}</td><td class="n">${r[p].v==null?'—':(r[p].v/1e8).toFixed(2)}</td><td class="n">${r[p].yoy==null?E(r[p].why):val(r[p].yoy,pc)}</td></tr>`).join('')}</tbody></table></div>`:'<p class="mu">尚未公告或未取得</p>'}<h3>還沒接上的資料</h3><p class="sub">${s.ind==='IND17'?'淨利差、逾放比、信用成本、資本適足率。':'毛利率、存貨與應收天數、營業現金流、資本支出。'}集保級距、融資餘額也待接。</p>`;
  const fc=S.facility[st.co];if(fc)h+=`<h3>已收錄廠區</h3><p>${fc.map(x=>E(x[0]+'　'+x[1])).join('<br>')}</p><p class="sub">${A(S.docs[fc[0][2]].uri,'公司廠區頁')}。只列示意據點，不含產能與客戶。</p>`;
  h+=`</div></div><section><div class="row" style="justify-content:space-between"><h2>有原文證據的關係　${ed.length} 筆</h2>${ed.length?lk('hub',st.co,'看關係圖'):''}</div>${evidence(ed,st.co)}</section>`;
  main.innerHTML=h;
  if(f){const d=S.venues[s.ven].days.map((x,i)=>({d:x,v:S.series[sid].total[i]}));if(d.length>1)plot('c3',x=>columns(x,d))}
}
/* ---- 供應鏈 ---- */
const edgesOf=i=>S.edges.filter(e=>e.src===i||e.dst===i);
const age=d=>d?Math.floor((new Date(S.as_of)-new Date(d))/864e5/30.4):null;
function evidence(ed,me){
  if(!ed.length)return '<div class="note"><p>尚無收錄證據。同產業、同題材或同時買超，都不能當成供應關係，所以留白。</p></div>';
  return ed.map(e=>`<div class="ev"><div class="row">${[e.src,e.dst].map(i=>i===me?`<b>${E(I[i].name)}</b>`:lk('hub',i,I[i].name)).join(`<span>→</span>`)}<span class="tag ${e.kind==='plan'?'w':''}">${e.kindName}</span><span>${E(e.product||'')}</span></div>${e.ev.map(v=>{const d=S.docs[v.doc],m=age(d.published);return `<p>${E(v.claim)}<br><span class="mu">不能推論：${E(v.limitation)}</span></p><p class="sm">${A(d.uri,'原文')}　${E(v.locator)}　${d.published?d.published+(m>=12?`　<span class="tag w">證據已 ${m} 個月，需複核</span>`:''):'原文未標日期'}　<span class="mu">${E(v.reviewer)}</span></p>`}).join('')}</div>`).join('');
}
function graph(w){
  const c=st.hub,uniq=a=>[...new Set(a)],L=uniq(S.edges.filter(e=>e.dst===c).map(e=>e.src)),R1=uniq(S.edges.filter(e=>e.src===c).map(e=>e.dst)).filter(x=>!L.includes(x));
  const seen=new Set([c,...L,...R1]),L2=st.deep?uniq(S.edges.filter(e=>L.includes(e.dst)).map(e=>e.src)).filter(x=>!seen.has(x)):[];L2.forEach(x=>seen.add(x));
  const R2=st.deep?uniq(S.edges.filter(e=>R1.includes(e.src)).map(e=>e.dst)).filter(x=>!seen.has(x)):[];
  const cols=[L2,L,[c],R1,R2].filter((x,i)=>x.length||i===2),bw=Math.min(132,(w-14*(cols.length-1))/cols.length-(w<560?4:40)),rh=52,h=Math.max(...cols.map(x=>x.length))*rh+26,P={};
  cols.forEach((col,i)=>{const x=cols.length>1?i*(w-bw)/(cols.length-1):(w-bw)/2;col.forEach((k,j)=>P[k]=[x,h/2+(j-(col.length-1)/2)*rh])});
  const es=S.edges.filter(e=>P[e.src]&&P[e.dst]&&(st.deep||e.src===c||e.dst===c)&&P[e.src][0]!==P[e.dst][0]);
  let s=`<svg viewBox="0 0 ${w} ${h}" height="${h}" role="group" aria-label="供應鏈關係圖"><defs><marker id="ar" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="8" markerHeight="8" orient="auto"><path d="M0 0L8 4L0 8Z" fill="var(--ink)"/></marker></defs>`;
  for(const e of es){const [a,b]=[P[e.src],P[e.dst]],f=a[0]<b[0],x1=a[0]+(f?bw:0),x2=b[0]+(f?-3:bw+3),m=(x1+x2)/2;const o=es.some(z=>z.src===e.dst&&z.dst===e.src)?(f?-9:9):0,ya=a[1]+o,yb=b[1]+o;s+=`<path d="M${x1} ${ya}C${m} ${ya} ${m} ${yb} ${x2} ${yb}" fill="none" stroke="var(--ink)" stroke-width="1.5" ${e.kind==='plan'?'stroke-dasharray="5 5"':''} marker-end="url(#ar)"/>`}
  const fs=bw<84?12:14;
  for(const k in P){const [x,y]=P[k],on=k===c;s+=`<g tabindex="0" role="button" data-hub="${k}" aria-label="${E(I[k].name)}"><rect class="mk" x="${x}" y="${y-19}" width="${bw}" height="38" fill="var(--${on?'sc':'card'})" stroke="var(--ink)" stroke-width="1.5"/><text x="${x+bw/2}" y="${y+5}" text-anchor="middle" style="font-size:${fs}px;font-weight:${on?700:500};${on?'fill:#0b0b0b':''}">${E(I[k].name)}</text></g>`}
  return s+'</svg>';
}
function chain(){
  if(!S.edges.length){main.innerHTML='<h1>合成資料沒有供應鏈關係</h1><p>關係必須有真實原文，所以不產生合成版本。請切回正式資料。</p>';return}
  const c=st.hub,ed=edgesOf(c),hubs=Object.entries(S.edges.reduce((o,e)=>{o[e.src]=(o[e.src]||0)+1;o[e.dst]=(o[e.dst]||0)+1;return o},{})).sort((a,b)=>b[1]-a[1]).slice(0,6);
  main.innerHTML=`<h1>${E(I[c].name)}的上下游，只畫有原文的</h1><p>箭頭由供應方指向採用方。虛線是計畫，尚未證實量產。線的粗細沒有意義，因為原文都沒揭露金額。</p><div class="row" style="margin:14px 0">${hubs.map(([k])=>btn('hub',k,I[k].name,k===c)).join('')}${btn('deep',1,st.deep?'只看一層':'展開第二層',st.deep)}</div>`+
   (st.trail.length>1?`<p class="sm">瀏覽順序　${st.trail.map((k,i)=>i===st.trail.length-1?`<b>${E(I[k].name)}</b>`:lk('tr',i,I[k].name)).join(' › ')}<br><span class="mu">這只是你的點選順序。多段關係來自不同年份、不同產品，不能串成同一批貨。</span></p>`:'')+
   `<div id="c4" class="box"></div><section><h2>逐筆證據　${ed.length} 筆</h2>${evidence(ed,c)}</section>${I[c].sids.length?`<p>${lk('s',I[c].sids[0],'看'+I[c].name+'的法人與營收')}</p>`:''}`;
  plot('c4',graph);
}
/* ---- 晨會 ---- */
function briefText(){
  const k=st.briefOf||'market',b=S.brief[k]||S.brief.market,o=[`${S.trade_day}　${k==='market'?'市場':b.headline}　${S.status==='complete'?'完整':'暫定'}`];
  if(b.tag)o.push(b.tag);if(k==='market')o.push(b.headline);
  o.push(...b.lines,'口徑：法人淨股數 × 收盤價，為估計值，不是實際成交淨額。',...S.warnings.slice(0,3));
  const src=S.sources.filter(x=>x.state==='已接通').map(x=>`${x.name}　${x.page}`);
  o.push('資料來源',...src,`快照 ${S.id}`);return o.join('\n');
}
function brief(){
  const k=st.briefOf||'market',b=S.brief[k]||S.brief.market;
  main.innerHTML=`<div class="row noprint" style="margin-bottom:14px"><label for="bs">範圍</label><select id="bs"><option value="market">市場</option>${S.themes.map(t=>`<option value="${t.id}" ${t.id===k?'selected':''}>${E(t.name)}</option>`).join('')}</select><button type="button" class="go" data-copy="1">複製全文與來源</button>${window.TWP_DATA?'':'<button type="button" data-dl="1">下載 .txt</button><button type="button" data-print="1">列印</button>'}<span id="cp" role="status"></span></div><p class="sub">${E(S.trade_day)}　${S.status==='complete'?'完整資料':'暫定資料'}</p><h1>${E(b.headline)}</h1><ol class="br" style="font-size:18px">${b.lines.map(l=>`<li>${E(l)}</li>`).join('')}</ol><section><h2>口徑與限制</h2><p>法人淨股數乘收盤價，是估計值，不是實際成交淨額。</p>${S.warnings.map(x=>`<p>${E(x)}</p>`).join('')}</section><section><h2>出處</h2>${S.cls==='synthetic'?'<p>合成測試資料，沒有外部出處。</p>':S.sources.filter(x=>x.state==='已接通').map(x=>`<p>${A(x.page,x.name)}　<span class="mu">取得 ${tpe(x.at)}</span></p>`).join('')}<p class="sm mu">快照編號 ${E(S.id)}</p></section>`;
  $('bs').onchange=e=>{st.briefOf=e.target.value;brief()};
}
/* ---- 資料 ---- */
let files=[],pv=null;
function data(){
  const m={已接通:'o',未取得:'b'};
  main.innerHTML=`<h1>${S.cls==='synthetic'?'合成測試資料':S.status==='complete'?'今天的資料到齊了':'還缺哪些資料，一次看清楚'}</h1>
  <div class="row" style="margin-bottom:18px"><span>資料類別</span>${btn('cls','official','正式資料',S.cls==='official')}${btn('cls','synthetic','合成測試資料',S.cls==='synthetic')}</div>
  ${S.warnings.length?`<div class="note">${S.warnings.map(x=>`<p>${E(x)}</p>`).join('')}</div>`:''}
  ${S.sources.length?`<section><h2>來源</h2><div class="scroll"><table><thead><tr><th class="name">資料</th><th>狀態</th><th>取得時間（台北）</th><th>說明頁</th></tr></thead><tbody>${S.sources.map(x=>`<tr><td class="name">${E(x.name)}</td><td><span class="tag ${m[x.state]||'w'}">${E(x.state)}</span></td><td class="n" style="text-align:left">${x.at?tpe(x.at):'—'}</td><td>${A(x.page,'開啟')}</td></tr>`).join('')}</tbody></table></div></section>`:''}
  <section><h2>到檔紀錄</h2><p class="sub">檔案到了但某檔沒列名，記為當日法人無買賣。檔案沒到，記為未取得。兩者分開。</p><div class="scroll"><table><thead><tr><th>市場</th><th>資料</th><th>交易日</th><th>範圍</th><th class="n">檔數</th><th>取得時間（台北）</th></tr></thead><tbody>${S.arrivals.slice(0,12).map(a=>`<tr><td>${VEN[a[0]]}</td><td>${a[1]==='quote'?'行情':'法人'}</td><td class="n" style="text-align:left">${a[2]}</td><td>${{ALL:'全部',EX_BLOCK:'不含鉅額',IN_BLOCK:'含鉅額',TPEX_OPENAPI:'櫃買開放資料',SYN:'合成'}[a[3]]||E(a[3])}</td><td class="n">${a[4]}</td><td class="n" style="text-align:left">${tpe(a[6])}</td></tr>`).join('')}</tbody></table></div></section>
  <section id="imp">${api?importer():`<h2>匯入檔案</h2><div class="note"><p>匯入要在本機版操作。執行 <code>python3 -m twpulse serve</code>，再開 http://127.0.0.1:8787 。</p></div>`}</section>
  <section><h2>怎麼算的</h2><ul><li>逐日收盤：每天的淨股數乘當天收盤價，再加總。預設用這個，不受股票分割影響。</li><li>期末收盤：先加總淨股數，再乘最後一天收盤價。遇到未登錄的分割或減資就停算。</li><li>短長日均差：五日淨額除以 5，減二十日淨額除以 20。二十日包含最近五日。</li><li>視窗內缺任何一格，就不給總額。已涵蓋的部分另外標示檔數。</li><li>營收年增率由當月與去年同月重算。當月或基期為零、負值時不計算。</li></ul><p class="sm mu">公式版本 ${E(S.formula)}　快照 ${E(S.id)}　資料截至 ${tpe(S.as_of)}</p></section>`;
  if(api)wire();
}
function importer(){return `<h2>匯入檔案</h2><p class="sub">可一次選多個檔。支援契約 CSV，以及證交所「三大法人買賣超日報」CSV。先預覽，確認後才寫入。</p>
<div class="drop"><div class="row"><label for="ic">寫入</label><select id="ic"><option value="official">正式資料庫</option><option value="synthetic">合成測試庫</option></select><label for="isc">上市法人版本</label><select id="isc"><option value="">請選擇</option><option value="EX_BLOCK">18 時，不含鉅額</option><option value="IN_BLOCK">20 時，含鉅額</option></select><input type="file" id="if" multiple accept=".csv" aria-label="選擇 CSV"><button type="button" id="ip" class="go">預覽</button></div><p class="sm mu" style="margin:10px 0 0">版本只有匯入證交所日報時才需要選。</p></div><div id="ir" aria-live="polite" style="margin-top:14px"></div><details><summary>匯入批次與隔離區</summary><div id="ib">讀取中…</div></details>`}
const call=async(p,b)=>{const r=await fetch('api/'+p,{method:b?'POST':'GET',headers:{'X-TWP':'1','Content-Type':'application/json'},body:b&&JSON.stringify(b)}),j=await r.json();if(!r.ok)throw Error(j.error||r.status);return j};
const b64=f=>new Promise((ok,no)=>{const r=new FileReader();r.onload=()=>ok(r.result.split(',')[1]||'');r.onerror=no;r.readAsDataURL(f)});
const COD={unreconciled:'與官方合計不符',unknown_ref:'查無代號',dup_conflict:'檔內重複且內容不同',conflict:'與資料庫內容衝突',format:'格式錯誤',blank:'必要欄位空白',price:'價格不合理',class:'資料類別不符',enum:'不在允許值',url:'連結不安全',unit:'單位錯誤',status:'狀態不符',period:'期間錯誤',weight:'權重錯誤',id:'代號含特殊字元',self:'兩端相同',factor:'倍數錯誤'};
function repView(r){return `<div class="scroll"><table><thead><tr><th>資料表</th><th class="n">讀入</th><th class="n">新增</th><th class="n">相同</th><th class="n">更新</th><th class="n">重複</th><th class="n">隔離</th><th>日期範圍</th></tr></thead><tbody>${Object.entries(r.tables).map(([t,x])=>`<tr><td>${t}</td>${['rows','new','identical','updated','duplicate','isolated'].map(k=>`<td class="n">${x[k]||0}</td>`).join('')}<td class="n" style="text-align:left">${x.first?x.first+(x.last!==x.first?' 至 '+x.last:''):'—'}</td></tr>`).join('')}</tbody></table></div>${[...(r.notes||[]),...(r.warnings||[])].map(x=>`<p class="sm">${E(x)}</p>`).join('')}${r.isolated?`<h3>會隔離 ${r.isolated} 列</h3><p>${Object.entries(r.reasons).map(([k,n])=>`${COD[k]||k} ${n} 列`).join('、')}。隔離的列保留原欄位，不進計算。</p><div class="scroll"><table><tbody>${r.samples.slice(0,10).map(s=>`<tr><td>${s.table}</td><td class="n">第 ${s.line} 列</td><td>${E(s.detail)}</td></tr>`).join('')}</tbody></table></div>`:''}`}
function wire(){
  const out=$('ir'),pack=async()=>({cls:$('ic').value,scope:$('isc').value,files:files});
  $('ip').onclick=async()=>{try{out.textContent='檢查中…';files=await Promise.all([...$('if').files].map(async f=>({name:f.name,b64:await b64(f)})));if(!files.length)throw Error('請先選檔案');
    pv=await call('preview',await pack());out.innerHTML=`<h3>預覽結果，尚未寫入</h3>${repView(pv)}<p style="margin-top:12px">${pv.already?'<b>這批內容已匯入過，不需再寫入。</b>':'<button type="button" class="go" id="ico">確認寫入並重新發布</button>'}</p>`;
    if($('ico'))$('ico').onclick=async()=>{$('ico').disabled=true;try{const r=await call('commit',{...await pack(),expect:pv.batch_id});for(const k in DB)delete DB[k];await use(r.cls);api=true;data();$('ir').innerHTML=`<h3>已寫入，批次 ${E(r.batch_id)}</h3>${repView(r)}<p>${E(r.published||'')}</p>`;foot()}catch(e){out.innerHTML=`<p class="err">${E(e.message)}</p>`}}
  }catch(e){out.innerHTML=`<p class="err">${E(e.message)}</p>`}};
  const list=async()=>{try{const r=await call('batches?cls='+S.cls);$('ib').innerHTML=`<div class="scroll"><table><thead><tr><th>時間（台北）</th><th>內容</th><th>批次</th><th></th></tr></thead><tbody>${r.batches.map(b=>`<tr><td class="n" style="text-align:left">${tpe(b.at)}</td><td>${E(b.label)}</td><td class="sm">${E(b.id)}</td><td>${b.status==='committed'?`<button type="button" data-rb="${E(b.id)}">回復</button>`:'已回復'}</td></tr>`).join('')}</tbody></table></div><h3>隔離區　${r.open} 列待處理</h3>${r.quarantine.map(q=>`<p class="sm">${E(q.tbl)}　第 ${q.line} 列　${E(q.detail)}</p>`).join('')||'<p class="mu">沒有</p>'}`;
    $('ib').onclick=async e=>{const b=e.target.closest('[data-rb]');if(!b)return;if(!b.dataset.sure){b.dataset.sure=1;b.textContent='再按一次確認回復';return}try{await call('rollback',{cls:S.cls,batch:b.dataset.rb});const c=S.cls;for(const k in DB)delete DB[k];await use(c);data()}catch(x){b.insertAdjacentHTML('afterend',`<p class="err">${E(x.message)}</p>`)}}}catch(e){$('ib').textContent=e.message}};list();
}
/* ---- 路由 ---- */
function foot(){$('foot').innerHTML=`<p>交易日 ${E(S.trade_day)}　快照 ${E(S.id)}　資料截至 ${tpe(S.as_of)}</p><p>${S.cls==='synthetic'?'合成測試資料。':'行情、上櫃法人、月營收取自證交所與櫃買中心的政府開放資料，依政府資料開放授權條款使用。'}買賣超金額是估計值。內容供研究討論，不是投資建議。</p>`}
function route(){
  const h=decodeURIComponent(location.hash.slice(1))||'market',[v]=h.split('-'),a=h.slice(v.length+1);
  if(v==='theme'&&T[a])st.theme=a;
  if(v==='co'&&a){const s=unhs(a);st.co=s?N[s].iid:I[a]?a:st.co}
  if(v==='chain'&&a&&I[a]&&edgesOf(a).length){if(st.hub!==a){st.trail.push(a);if(st.trail.length>7)st.trail.shift()}st.hub=a}
  if(st._h!==h)st.all=false;
  const same=st._h===h;st._h=h;
  $('nav').innerHTML=NAV.map(([k,t])=>`<a href="#${k}" ${k===(NAV.some(n=>n[0]===v)?v:'market')?'aria-current="page"':''}>${t}</a>`).join('');
  $('tip').hidden=true;
  ({market,theme,co:company,chain,brief,data}[v]||market)();
  if(!same)scrollTo(0,0);
}
const redraw=()=>{const y=scrollY;route();scrollTo(0,y)};
document.addEventListener('click',async e=>{
  const x=e.target.closest('[data-scope],[data-inv],[data-win],[data-val],[data-layer],[data-chart],[data-t],[data-s],[data-hub],[data-tr],[data-deep],[data-sort],[data-rm],[data-all],[data-cls],[data-copy],[data-dl],[data-print],[data-csv]');if(!x)return;const d=x.dataset;
  if(d.scope){st.scope=d.scope;redraw()}else if(d.inv){st.inv=d.inv;redraw()}else if(d.win){st.win=+d.win;redraw()}else if(d.val){st.val=d.val;redraw()}
  else if(d.layer){st.layer=d.layer;st.all=false;redraw()}else if(d.chart){st.chart=d.chart;redraw()}else if(d.sort){st.sort=d.sort;redraw()}else if(d.rm){st.rm=d.rm;redraw()}else if(d.all){st.all=!st.all;redraw()}
  else if(d.t){clear();go('theme-'+d.t)}else if(d.s){clear();go('co-'+hs(d.s))}
  else if(d.hub){clear();if(edgesOf(d.hub).length)go('chain-'+d.hub)}
  else if(d.tr!=null){st.trail=st.trail.slice(0,+d.tr+1);st.hub=st.trail.at(-1);go('chain-'+st.hub)}
  else if(d.deep){st.deep=!st.deep;redraw()}
  else if(d.cls){if(await use(d.cls)){foot();redraw()}else x.insertAdjacentHTML('afterend','<span class="err">沒有這類快照</span>')}
  else if(d.copy){try{await navigator.clipboard.writeText(briefText());$('cp').textContent='已複製'}catch(_){$('cp').textContent='瀏覽器不允許複製，請手動選取'}}
  else if(d.print)print();else if(d.dl)save(briefText(),`TW_Pulse_${S.trade_day}_${st.briefOf||'market'}.txt`,'text/plain');
  else if(d.csv){const q=v=>{v=v??'';if(typeof v==='string'&&/^[=+\-@\t\r]/.test(v))v="'"+v;return '"'+String(v).replaceAll('"','""')+'"'},t=T[st.theme];
    save([['snapshot_id','trade_day','sid','name','net_1d_twd','net_5d_twd','net_20d_twd','revenue_yoy_pct','investor','valuation'],...t.members.map(s=>[S.id,S.trade_day,s,N[s].name,flowOf(s,1),flowOf(s,5),flowOf(s,20),rev(N[s].iid)?.yoy,st.inv,st.val])].map(r=>r.map(q).join(',')).join('\r\n'),`TW_Pulse_${S.id}_${t.id}.csv`,'text/csv')}
});
const save=(t,n,m)=>{const u=URL.createObjectURL(new Blob(['\ufeff'+t],{type:m+';charset=utf-8'})),a=document.createElement('a');a.href=u;a.download=n;a.click();setTimeout(()=>URL.revokeObjectURL(u),2000)};
const clear=()=>{$('hits').innerHTML='';$('q').value=''};
document.addEventListener('keydown',e=>{if(['Enter',' '].includes(e.key)&&e.target.matches?.('g[role=button]')){e.preventDefault();e.target.dispatchEvent(new MouseEvent('click',{bubbles:true}))}if(e.key==='Escape')$('tip').hidden=true});
document.addEventListener('change',e=>{if(e.target.id==='pa'){st.pair[0]=+e.target.value;redraw()}if(e.target.id==='pb'){st.pair[1]=+e.target.value;redraw()}});
const tip=(e,x,y)=>{const g=e.target.closest?.('[data-tip]'),t=$('tip');if(!g){t.hidden=true;return}t.innerHTML=E(g.dataset.tip).replaceAll('\n','<br>');t.hidden=false;if(x==null){const r=g.getBoundingClientRect();x=r.left+r.width/2;y=r.top}t.style.left=Math.max(8,Math.min(innerWidth-t.offsetWidth-8,x+14))+'px';t.style.top=Math.max(8,y-t.offsetHeight-10)+'px'};
document.addEventListener('pointermove',e=>tip(e,e.clientX,e.clientY));document.addEventListener('focusin',e=>tip(e));
$('search').onsubmit=e=>{e.preventDefault();const q=$('q').value.trim().toLowerCase();if(!q){clear();return}
  const c=S.sec.filter(x=>x[1].toLowerCase().startsWith(q)||x[2].toLowerCase().includes(q)).slice(0,12),t=S.themes.filter(x=>x.name.toLowerCase().includes(q)).slice(0,6),
   p=[...new Set(S.edges.filter(x=>((x.product||'')+' '+(x.sku||'')).toLowerCase().includes(q)).flatMap(x=>[x.src,x.dst]))],o=Object.keys(I).filter(k=>!I[k].sids.length&&I[k].name.toLowerCase().includes(q));
  $('hits').innerHTML=t.map(x=>btn('t',x.id,'主題　'+x.name)).join('')+c.map(x=>btn('s',x[0],x[1]+' '+x[2])).join('')+[...new Set([...p,...o])].map(k=>btn('hub',k,'供應鏈　'+I[k].name)).join('')||'<span>找不到。可試代號、公司簡稱、產品型號（如 D9300+）或產業名稱。</span>'};
addEventListener('hashchange',route);
(async()=>{
  if(!window.TWP_DATA)try{const r=await fetch('api/ping',{headers:{'X-TWP':'1'}});api=r.ok&&(await r.json()).ok===true}catch(e){}
  if(await use('official')||await use('synthetic')){foot();route()}
})();
}
