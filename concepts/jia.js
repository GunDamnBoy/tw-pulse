'use strict';
/* 甲、石膏台灣：每個鄉鎮市區一疊圓片，一片是一家公司。體積是成交額，顏色是漲跌。 */
async function jia(S,D,mob){
  floor(S);const land=await terrain(S,{step:mob?2:1});S.scene.add(land);
  const T={};for(const c of D.companies){if(!c.turnover||c.lo==null)continue;const t=T[c.place]??={n:c.place,a:0,x:0,z:0,l:[]};t.a+=c.turnover;t.x+=GX(c.lo)*c.turnover;t.z+=GZ(c.la)*c.turnover;t.l.push(c)}
  const L=Object.values(T).sort((a,b)=>b.a-a.a),K=.000036;
  for(const t of L){t.x/=t.a;t.z/=t.a;t.hx=t.x;t.hz=t.z;t.r=.017*Math.pow(t.a,.27)+.006;t.h=K*t.a/(Math.PI*t.r*t.r)}
  // 相鄰的疊會互相碰到，往外推開到剛好不重疊。
  for(let k=0;k<260;k++)for(let i=0;i<L.length;i++){const a=L[i];a.x+=(a.hx-a.x)*.02;a.z+=(a.hz-a.z)*.02;for(let j=i+1;j<L.length;j++){const b=L[j];let dx=b.x-a.x,dz=b.z-a.z,q=Math.hypot(dx,dz)||1e-4,o=(a.r+b.r)*1.05-q;if(o>0){const w=b.a/(a.a+b.a);dx/=q;dz/=q;a.x-=dx*o*w;a.z-=dz*o*w;b.x+=dx*o*(1-w);b.z+=dz*o*(1-w)}}}
  const N=L.reduce((s,t)=>s+t.l.length,0),mesh=new THREE.InstancedMesh(new THREE.CylinderGeometry(1,1,1,40,1),new THREE.MeshLambertMaterial(),N),M=new THREE.Matrix4(),q=new THREE.Quaternion();
  mesh.castShadow=mesh.receiveShadow=true;let k=0;
  for(const t of L){t.l.sort((a,b)=>b.turnover-a.turnover);let y=land.heightAt(t.x,t.z);t.y0=y;y-=.02;
    t.l.forEach((c,i)=>{const h=t.h*c.turnover/t.a+(i?0:.02),s=i%2&&h>.004?.965:1;M.compose(new THREE.Vector3(t.x,y+h/2,t.z),q,new THREE.Vector3(t.r*s,h,t.r*s));mesh.setMatrixAt(k,M);mesh.setColorAt(k++,tone(c.chg));y+=h});t.top=y}
  S.scene.add(mesh);
  const tot=D.companies.reduce((s,c)=>s+(c.turnover||0),0);
  return {view:mob?{pos:[-6,9.4,7.4],at:[0,.12,-.12],fov:26,shift:[-.03,.15]}:{pos:[-8.7,8.3,.55],at:[0,.1,0],fov:17.8,shift:[-.08,.135]},reach:3,samples:96,
    side:mob?{x:.6,y:.135,dir:1}:{x:.262,y:.135,dir:-1},
    labels:L.slice(0,mob?3:5).map(t=>({v:new THREE.Vector3(t.x,t.top,t.z),h:`${t.n}<b>${Math.round(t.a/tot*100)}%</b>`}))};
}
