'use strict';
/* 攝影棚：同一個場景用許多盞燈各打一次，逐次平均。結果是柔和的陰影與真實的明暗，靜止後不再耗電。 */
const UP=new THREE.Color('#c8322b').convertSRGBToLinear(),DN=new THREE.Color('#17805a').convertSRGBToLinear(),
  FLAT=new THREE.Color('#a9adae').convertSRGBToLinear(),PLASTER=new THREE.Color(.90,.905,.90);
// 漲跌顏色：紅漲綠跌，幅度愈大愈深。缺值與平盤是灰色。
const LU=new THREE.Color('#eeb7b0').convertSRGBToLinear(),LD=new THREE.Color('#a9d3c0').convertSRGBToLinear();
function tone(c){if(!c)return FLAT.clone();const t=Math.min(1,Math.pow(Math.abs(c)/3.5,.8));return (c>0?LU:LD).clone().lerp(c>0?UP:DN,t)}
function studio(canvas,{sun=[-.55,.75,.6],reach=4,cone=.16,skyShare=.55,front=0,map=2048}={}){
  const r=new THREE.WebGLRenderer({canvas,antialias:false,alpha:false,powerPreference:'low-power'});
  r.shadowMap.enabled=true;r.shadowMap.type=THREE.PCFShadowMap;r.autoClear=true;
  const scene=new THREE.Scene(),cam=new THREE.PerspectiveCamera(24,1,.1,100);
  scene.background=new THREE.Color(.86,.866,.86);
  const lamp=new THREE.DirectionalLight(0xffffff,1);lamp.castShadow=true;lamp.shadow.mapSize.set(map,map);
  const s=lamp.shadow.camera;s.left=s.bottom=-reach;s.right=s.top=reach;s.near=.1;s.far=reach*5;lamp.shadow.bias=-.0006;lamp.shadow.normalBias=.006;
  scene.add(lamp,lamp.target);
  const Q=new THREE.OrthographicCamera(-1,1,1,-1,0,1),quad=new THREE.Mesh(new THREE.PlaneGeometry(2,2)),qs=new THREE.Scene();qs.add(quad);quad.frustumCulled=false;
  const vs='varying vec2 u;void main(){u=uv;gl_Position=vec4(position.xy,0.,1.);}';
  const mixM=new THREE.ShaderMaterial({vertexShader:vs,fragmentShader:'varying vec2 u;uniform sampler2D a,b;uniform float k;void main(){gl_FragColor=mix(texture2D(a,u),texture2D(b,u),k);}',uniforms:{a:{},b:{},k:{value:1}},depthTest:false});
  const outM=new THREE.ShaderMaterial({vertexShader:vs,fragmentShader:`varying vec2 u;uniform sampler2D a;uniform float gain;
    float h(vec2 p){return fract(sin(dot(p,vec2(12.9898,78.233)))*43758.5453);}
    void main(){vec3 c=texture2D(a,u).rgb*gain;
      // 環境漸層：左上亮、右下深，偏冷。
      float g=smoothstep(-.1,1.25,.62*(1.-u.y)+.42*u.x);
      c*=mix(vec3(1.045,1.045,1.03),vec3(.735,.757,.765),g);
      c=min(c,vec3(1.));c=mix(c*12.92,1.055*pow(max(c,vec3(.0031308)),vec3(1./2.4))-.055,step(.0031308,c));
      gl_FragColor=vec4(c+(h(gl_FragCoord.xy)-.5)/200.,1.);}`,uniforms:{a:{},gain:{value:1}},depthTest:false});
  let shot,A,B,W,H,n=0;const center=new THREE.Vector3();
  function size(w,h,dpr){if(shot){shot.dispose();A.dispose();B.dispose()}W=Math.round(w*dpr);H=Math.round(h*dpr);r.setSize(W,H,false);
    const o={minFilter:THREE.LinearFilter,magFilter:THREE.LinearFilter};
    shot=new THREE.WebGLRenderTarget(W,H,{...o,type:THREE.HalfFloatType});A=new THREE.WebGLRenderTarget(W,H,{...o,type:THREE.HalfFloatType,depthBuffer:false});B=A.clone();n=0}
  const frac=x=>x-Math.floor(x),key=new THREE.Vector3(...sun).normalize(),tx=new THREE.Vector3(),ty=new THREE.Vector3(),dir=new THREE.Vector3();
  tx.crossVectors(key,new THREE.Vector3(0,1,0)).normalize();ty.crossVectors(tx,key);
  function sample(shift){
    const a=frac(.5+n*.7548776662),b=frac(.5+n*.5698402910),sky=frac(.5+n*.6180339887)<skyShare,ph=a*Math.PI*2;
    if(sky){const y=.06+.94*b,q=Math.sqrt(1-y*y);if(front)dir.set(q*Math.cos(ph),q*Math.sin(ph)*.8+.22,y).normalize();else dir.set(q*Math.cos(ph),y,q*Math.sin(ph));lamp.intensity=1.35}
    else{const q=cone*Math.sqrt(b);dir.copy(key).addScaledVector(tx,q*Math.cos(ph)).addScaledVector(ty,q*Math.sin(ph)).normalize();lamp.intensity=1.6}
    lamp.position.copy(center).addScaledVector(dir,reach*2.4);lamp.target.position.copy(center);
    const jx=frac(n*.7548776662+.3)-.5,jy=frac(n*.5698402910+.7)-.5;cam.setViewOffset(W,H,shift[0]*W+jx,shift[1]*H+jy,W,H);
    r.setRenderTarget(shot);r.render(scene,cam);
    mixM.uniforms.a.value=A.texture;mixM.uniforms.b.value=shot.texture;mixM.uniforms.k.value=1/(n+1);quad.material=mixM;r.setRenderTarget(B);r.render(qs,Q);[A,B]=[B,A];
    outM.uniforms.a.value=A.texture;quad.material=outM;r.setRenderTarget(null);r.render(qs,Q);n++;
  }
  function spot(v,shift,w,h){cam.setViewOffset(W,H,shift[0]*W,shift[1]*H,W,H);cam.updateMatrixWorld();const p=v.clone().project(cam);return [(p.x+1)/2*w,(1-p.y)/2*h]}
  return {r,scene,cam,center,size,sample,spot,reset(){n=0},plaster:(o={})=>new THREE.MeshLambertMaterial({color:PLASTER,...o}),get n(){return n}};
}
const floor=(S,y=0,size=60)=>{const m=new THREE.Mesh(new THREE.PlaneGeometry(size,size),S.plaster());m.rotation.x=-Math.PI/2;m.position.y=y;m.receiveShadow=true;S.scene.add(m);return m};
const KM=1/100,GX=lo=>(lo-120.95)*Math.cos(23.7*Math.PI/180)*111.3*KM,GZ=la=>-(la-23.72)*110.9*KM;
// 真實高程：高度圖 R、G 兩個色版合成 0–4000 公尺，B 是海岸遮罩。
async function terrain(S,{step=1,lift=.055,ex=2.6}={}){
  const im=new Image();im.src='height.png';await im.decode();const c=document.createElement('canvas');c.width=im.width;c.height=im.height;const g=c.getContext('2d');g.drawImage(im,0,0);
  const d=g.getImageData(0,0,c.width,c.height).data,w=Math.floor(c.width/step),h=Math.floor(c.height/step),pos=new Float32Array(w*h*3),hs=new Float32Array(w*h);
  const at=(i,j)=>{const o=(j*step*c.width+i*step)*4,m=d[o+2]/255,e=(d[o]*256+d[o+1])/65535*4000;const k=Math.max(0,Math.min(1,(m-.3)/.4));return m<.22?-.02:k*k*(3-2*k)*lift-.004+k*e/1000*KM*ex};
  for(let j=0;j<h;j++)for(let i=0;i<w;i++){const k=j*w+i;hs[k]=at(i,j);pos[k*3]=GX(119.85+(i*step+.5)/c.width*2.3);pos[k*3+1]=hs[k];pos[k*3+2]=GZ(25.45-(j*step+.5)/c.height*3.7)}
  const ix=[];for(let j=0;j<h-1;j++)for(let i=0;i<w-1;i++){const a=j*w+i,b=a+1,e=a+w,f=e+1;if(hs[a]<0&&hs[b]<0&&hs[e]<0&&hs[f]<0)continue;ix.push(a,e,b,b,e,f)}
  const geo=new THREE.BufferGeometry();geo.setAttribute('position',new THREE.BufferAttribute(pos,3));geo.setIndex(ix);geo.computeVertexNormals();
  const m=new THREE.Mesh(geo,S.plaster());m.castShadow=m.receiveShadow=true;
  m.heightAt=(x,z)=>{const i=Math.round(((x/KM/111.3/Math.cos(23.7*Math.PI/180)+120.95-119.85)/2.3*c.width-.5)/step),j=Math.round(((25.45-(23.72-z/KM/110.9))/3.7*c.height-.5)/step);return hs[Math.max(0,Math.min(h-1,j))*w+Math.max(0,Math.min(w-1,i))]||0};
  return m;
}
