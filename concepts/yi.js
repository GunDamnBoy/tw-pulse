'use strict';
/* 乙、兩千顆球：一顆球是一家公司，體積是成交額。同產業聚成一團，團的高低照成交額加權漲跌，零線上方是上漲。 */
async function yi(S,D,mob){
  let seed=7;const rnd=()=>(seed=(seed*16807)%2147483647)/2147483647;
  const K=mob?.0385:.0605,by={};
  for(const c of D.companies)if(c.turnover&&c.ind)(by[c.ind]??=[]).push(c);
  const G=D.industries.filter(i=>by[i.n]&&i.chg!=null).map(i=>({...i,l:by[i.n].map(c=>({c,r:Math.max(.012,K*Math.cbrt(c.turnover))})).sort((a,b)=>b.r-a.r)})).sort((a,b)=>b.turnover-a.turnover);
  // 零線會依當天最強與最弱的幅度上下移，讓整群球留在標題上方。
  const chg=G.map(g=>g.chg),top=Math.max(...chg,.5),bot=Math.min(...chg,-.5),[y0,y1,zz,yy]=mob?[-.55,2.72,.42,.33]:[.15,3.3,1.02,.3],YS=Math.min(yy,(y1-y0)/(top-bot)),Z0=Math.min(y1-top*YS,Math.max(zz,y0-bot*YS));
  // 大球先放，小球找最靠近中心的空位。偏好往後放，前方的大球才看得到。
  for(const g of G){const P=[];for(const b of g.l){if(!P.length){b.p=[0,0,0];P.push(b);continue}let best=1e9;
      for(let k=0;k<90;k++){const u=rnd()*2-1,a=rnd()*Math.PI*2,q=Math.sqrt(1-u*u),d=[q*Math.cos(a),q*Math.sin(a),u];let t=0;
        for(const o of P){const m=o.p[0]*d[0]+o.p[1]*d[1]+o.p[2]*d[2],n=o.p[0]**2+o.p[1]**2+o.p[2]**2,R=(o.r+b.r)*1.012,z=m*m-n+R*R;if(z>0)t=Math.max(t,m+Math.sqrt(z))}
        const e=t+1.1*Math.max(0,d[2]*t);if(e<best){best=e;b.p=d.map(v=>v*t)}}P.push(b)}
    const x0=Math.min(...P.map(b=>b.p[0]-b.r)),x1=Math.max(...P.map(b=>b.p[0]+b.r)),y0=Math.min(...P.map(b=>b.p[1]-b.r)),y1=Math.max(...P.map(b=>b.p[1]+b.r));
    g.R=Math.max(x1-x0,y1-y0)/2;g.c=[(x0+x1)/2,(y0+y1)/2];g.y=Z0+g.chg*YS;g.z=0}
  // 高低由漲跌決定，不可移動；只左右推開，並避開標題。
  const X0=mob?-1.9:-6.75,X1=mob?1.9:6.8,mid=mob?.15:2.2;
  // 依大小輪流往右、往左找第一個不重疊的位置。
  const clear=mob?-9:.62,put=[];for(const [i,g] of G.entries()){const R=g.R;let best=null,cost=1e9;
    for(let x=X0+R;x<=X1-R;x+=.02){let ov=0;if(!mob&&x-R<1.75+(g.y-R>-.2?-1.75:0)&&g.y-R<clear)ov+=3*(clear-g.y+R);if(!mob&&x+R>3.3&&g.y+R>3.55)ov+=2;
      for(const o of put){const pad=.07,q=Math.hypot(x-o.x,(g.y-o.y));ov+=Math.max(0,R+o.R+pad-q)}
      const c=ov*40+Math.abs(x-(i<3?mid:mid-(mob?0:2.2)))*(mob?.1:.12);if(c<cost){cost=c;best=x}}g.x=best;g.ov=cost;put.push(g)}
  const N=G.reduce((s,g)=>s+g.l.length,0),M=new THREE.Matrix4(),mesh=new THREE.InstancedMesh(new THREE.SphereGeometry(1,40,28),new THREE.MeshPhongMaterial({shininess:38,specular:0x2a2a2a}),N);mesh.castShadow=mesh.receiveShadow=true;let k=0;
  for(const g of G)for(const b of g.l){M.makeScale(b.r,b.r,b.r);M.setPosition(g.x+b.p[0]-g.c[0],g.y+b.p[1]-g.c[1],b.p[2]);mesh.setMatrixAt(k,M);mesh.setColorAt(k++,tone(b.c.chg))}
  S.scene.add(mesh);
  const wall=new THREE.Mesh(new THREE.PlaneGeometry(60,60),S.plaster());wall.position.z=mob?-2.6:-4.4;wall.receiveShadow=true;S.scene.add(wall);
  const w=mob?.006:.011,rod=new THREE.Mesh(new THREE.CylinderGeometry(w,w,40,12),new THREE.MeshLambertMaterial({color:0x14181a}));rod.rotation.z=Math.PI/2;rod.position.y=Z0;rod.castShadow=true;S.scene.add(rod);
  const hi=G.reduce((a,b)=>b.chg>a.chg?b:a),lo=G.reduce((a,b)=>b.chg<a.chg?b:a),pick=[...new Set([...G.slice(0,mob?3:4),hi,lo])],sg=v=>(v>0?'<s>＋</s>':v<0?'<s>−</s>':'')+Math.abs(v).toFixed(1)+'%';
  return {view:{pos:[0,1.2,25.5],at:[0,0,0],fov:20,shift:[0,0]},reach:8,samples:128,center:[0,1,0],
    labels:[...pick.map(g=>{const dn=g.chg<0;return{v:new THREE.Vector3(g.x,dn?g.y-g.R:g.y+g.R,0),below:dn,h:`${g.n}<b class="${g.chg>0?'u':'d'}">${sg(g.chg)}</b>`}}),{v:new THREE.Vector3(mob?-1.95:-7,Z0,0),up:3,h:'0%'}]};
}
