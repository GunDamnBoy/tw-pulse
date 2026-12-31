'use strict';
/* 丙、供應線：一條線是一筆有公開原文的供應關係，從台股公司拉到海外客戶。線的顏色是該公司當日漲跌。 */
async function bing(S,D,mob){
  const F=mob?.62:.86,ox=mob?-1.1:-3.3,oy=mob?1.75:2.02,by={},cu={},hold=new THREE.Group();for(const c of D.companies)by[c.t]=c;
  const land=await terrain(S,{step:mob?2:1,ex:3.4,lift:.17});hold.add(land);hold.rotation.x=Math.PI/2;hold.scale.setScalar(F);hold.position.set(ox,oy,0);S.scene.add(hold);
  const wall=new THREE.Mesh(new THREE.PlaneGeometry(60,60),S.plaster());wall.position.z=.002;wall.receiveShadow=true;S.scene.add(wall);
  for(const {supplier:s,customer:c} of D.edges){if(!s.t||c.t||c.country==='政府與國營'||c.country==='台灣')continue;if(!by[s.t])continue;(cu[c.n]??={n:c.n,m:new Map}).m.set(s.t,by[s.t])}
  const L=Object.values(cu).sort((a,b)=>b.m.size-a.m.size||(a.n<b.n?-1:1)),ord=[];L.forEach((c,i)=>i%2?ord.push(c):ord.unshift(c));
  // 弧線排位：間距照家數，家數多的在中段。
  const gap=.7,W=ord.reduce((s,c)=>s+Math.sqrt(c.m.size)+gap,0);let u=0;
  const A=mob?{x:-2.2,y:2.35,r:3.4,a:.27,b:-.78}:{x:-2.5,y:1.45,r:7.8,a:.235,b:-.33};
  const pm=new THREE.MeshLambertMaterial({color:PLASTER}),tm=new Map(),geo=[];
  const mat=c=>{const k=tone(c).getHexString();if(!tm.has(k))tm.set(k,new THREE.MeshLambertMaterial({color:tone(c)}));return tm.get(k)};
  for(const c of ord){const w=Math.sqrt(c.m.size),t=(u+(w+gap)/2)/W;u+=w+gap;const an=A.a+(A.b-A.a)*t;c.x=A.x+A.r*Math.cos(an);c.y=A.y+A.r*Math.sin(an);c.r=(mob?.017:.034)*w;
    const p=new THREE.Mesh(new THREE.CylinderGeometry(c.r,c.r,mob?.3:.5,36),pm);p.rotation.x=Math.PI/2;p.position.set(c.x,c.y,mob?.15:.25);p.castShadow=p.receiveShadow=true;S.scene.add(p);
    const l=[...c.m.values()].filter(s=>s.lo!=null).sort((a,b)=>b.la-a.la);l.forEach((s,i)=>{
      const x=ox+GX(s.lo)*F,y=oy-GZ(s.la)*F,z=land.heightAt(GX(s.lo),GZ(s.la))*F+.01,q=l.length>1?i/(l.length-1)-.5:0,ex=c.x-c.r*Math.sqrt(1-Math.pow(q*1.7,2)),ey=c.y-q*1.7*c.r,ez=(mob?.2:.34)+((i*7)%5)*(mob?.012:.024),d=Math.hypot(ex-x,ey-y);
      const cv=new THREE.CubicBezierCurve3(new THREE.Vector3(x,y,z),new THREE.Vector3(x+d*.22,y+d*.05,z+d*.1),new THREE.Vector3(ex-d*.38,ey,ez+d*.03),new THREE.Vector3(ex,ey,ez));
      const m=new THREE.Mesh(new THREE.TubeGeometry(cv,42,mob?.0055:.0085,6),mat(s.chg));m.castShadow=m.receiveShadow=true;S.scene.add(m)})}
  return {view:{pos:[0,0,25.5],at:[0,0,0],fov:20,shift:[0,0]},reach:8,samples:128,center:[1,1,0],
    labels:L.slice(0,mob?4:6).map(c=>({v:new THREE.Vector3(c.x+c.r,c.y,.5),right:1,h:`${c.n}<b>${c.m.size}</b>`}))};
}
