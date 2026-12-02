import{j as n,r as l}from"./react-CBBv5lmN.js";import{C as V,u as q,V as h,S as M,I as T,O as E,Z as H,a as I,B as $,b as j,c as k,R as X,D as Y,d as Z}from"./orb3d-CUJTmXks.js";import{d as f}from"./index-D8PHn4z1.js";const _=`
vec3 mod289(vec3 x){return x-floor(x*(1.0/289.0))*289.0;}
vec4 mod289(vec4 x){return x-floor(x*(1.0/289.0))*289.0;}
vec4 permute(vec4 x){return mod289(((x*34.0)+10.0)*x);}
vec4 taylorInvSqrt(vec4 r){return 1.79284291400159-0.85373472095314*r;}
float snoise(vec3 v){
  const vec2 C=vec2(1.0/6.0,1.0/3.0); const vec4 D=vec4(0.0,0.5,1.0,2.0);
  vec3 i=floor(v+dot(v,C.yyy)); vec3 x0=v-i+dot(i,C.xxx);
  vec3 g=step(x0.yzx,x0.xyz); vec3 l=1.0-g; vec3 i1=min(g.xyz,l.zxy); vec3 i2=max(g.xyz,l.zxy);
  vec3 x1=x0-i1+C.xxx; vec3 x2=x0-i2+C.yyy; vec3 x3=x0-D.yyy;
  i=mod289(i);
  vec4 p=permute(permute(permute(i.z+vec4(0.0,i1.z,i2.z,1.0))+i.y+vec4(0.0,i1.y,i2.y,1.0))+i.x+vec4(0.0,i1.x,i2.x,1.0));
  float n_=0.142857142857; vec3 ns=n_*D.wyz-D.xzx;
  vec4 j=p-49.0*floor(p*ns.z*ns.z); vec4 x_=floor(j*ns.z); vec4 y_=floor(j-7.0*x_);
  vec4 x=x_*ns.x+ns.yyyy; vec4 y=y_*ns.x+ns.yyyy; vec4 h=1.0-abs(x)-abs(y);
  vec4 b0=vec4(x.xy,y.xy); vec4 b1=vec4(x.zw,y.zw);
  vec4 s0=floor(b0)*2.0+1.0; vec4 s1=floor(b1)*2.0+1.0; vec4 sh=-step(h,vec4(0.0));
  vec4 a0=b0.xzyw+s0.xzyw*sh.xxyy; vec4 a1=b1.xzyw+s1.xzyw*sh.zzww;
  vec3 p0=vec3(a0.xy,h.x); vec3 p1=vec3(a0.zw,h.y); vec3 p2=vec3(a1.xy,h.z); vec3 p3=vec3(a1.zw,h.w);
  vec4 norm=taylorInvSqrt(vec4(dot(p0,p0),dot(p1,p1),dot(p2,p2),dot(p3,p3)));
  p0*=norm.x; p1*=norm.y; p2*=norm.z; p3*=norm.w;
  vec4 m=max(0.5-vec4(dot(x0,x0),dot(x1,x1),dot(x2,x2),dot(x3,x3)),0.0); m=m*m;
  return 105.0*dot(m*m,vec4(dot(p0,x0),dot(p1,x1),dot(p2,x2),dot(p3,x3)));
}`,b=`
uniform float uAlert, uDesat;
vec3 grade(vec3 c){
  float l=dot(c,vec3(0.299,0.587,0.114));
  c=mix(c, vec3(1.0,0.64,0.24)*(l*1.7+0.04), uAlert*0.55);
  return mix(c, vec3(l)*vec3(0.8,0.88,1.0), uDesat);
}`,Q=`
uniform float uTime, uDeform, uScale, uOnset;
varying vec3 vN; varying vec3 vWorld; varying vec3 vObj;
${_}
float disp(vec3 p){
  float t=uTime;
  float n=snoise(p*1.25+vec3(0.0,t*0.21,t*0.13))*0.62+snoise(p*2.6+vec3(t*0.31,-t*0.17,t*0.09))*0.3;
  float ripple=sin(p.y*7.0+p.x*3.0-t*5.0)*uOnset*0.28;
  return (n+ripple)*uDeform*0.11;
}
void main(){
  vec3 p=normalize(position);
  vec3 tA=normalize(cross(p, abs(p.y)<0.99?vec3(0.0,1.0,0.0):vec3(1.0,0.0,0.0)));
  vec3 tB=cross(p,tA);
  float e=0.025;
  vec3 P0=p*(1.0+disp(p));
  vec3 pa=normalize(p+tA*e); vec3 P1=pa*(1.0+disp(pa));
  vec3 pb=normalize(p+tB*e); vec3 P2=pb*(1.0+disp(pb));
  vec3 n=normalize(cross(P1-P0,P2-P0)); if(dot(n,p)<0.0) n=-n;
  vObj=P0;
  vec4 w=modelMatrix*vec4(P0*uScale,1.0);
  vWorld=w.xyz; vN=normalize(mat3(modelMatrix)*n);
  gl_Position=projectionMatrix*viewMatrix*w;
}`,J=`
uniform float uTime, uEnergy, uSwirl, uGlow, uSteps, uMic, uLevel;
uniform vec3 uColA, uColB, uColC;
varying vec3 vN; varying vec3 vWorld; varying vec3 vObj;
${_}
${b}
mat3 rotY(float a){float c=cos(a),s=sin(a);return mat3(c,0.0,-s,0.0,1.0,0.0,s,0.0,c);}
mat3 rotX(float a){float c=cos(a),s=sin(a);return mat3(1.0,0.0,0.0,0.0,c,s,0.0,-s,c);}
void main(){
  vec3 N=normalize(vN); vec3 V=normalize(cameraPosition-vWorld);
  float ndv=clamp(dot(N,V),0.0,1.0);
  float fres=pow(1.0-ndv,2.6);
  // inside: the view ray, bent as by glass, crosses the unit sphere; a few samples of flowing filaments along it
  vec3 ro=normalize(vObj)*0.99; vec3 rd=normalize(refract(-V,N,0.8));
  float tExit=max(-2.0*dot(ro,rd),0.05);
  mat3 R=rotY(uSwirl)*rotX(uSwirl*0.37);
  vec3 acc=vec3(0.0);
  for(int i=0;i<8;i++){
    if(float(i)>=uSteps) break;
    float f=(float(i)+0.5)/uSteps;
    vec3 q=R*(ro+rd*tExit*f);
    float r=length(q);
    vec2 w=vec2(snoise(q*1.1+vec3(0.0,uTime*0.12,0.0)), snoise(q*1.1+vec3(5.2,uTime*0.1,1.3)));
    float fil=1.0-abs(snoise(q*2.1+vec3(w*0.9,uTime*0.17)));
    fil=fil*fil; fil=fil*fil*fil;
    float core=exp(-r*r*3.4);
    float dens=fil*(0.5+uEnergy*0.95)*(1.05-r*0.55)+core*(0.16+uEnergy*0.42);
    vec3 col=mix(uColA*1.6,uColB,clamp(fil*1.5,0.0,1.0));
    col=mix(col,uColC,clamp(w.x*0.7+0.35,0.0,1.0)*0.55);
    acc+=col*dens;
  }
  acc*=1.5/uSteps;
  vec3 L1=normalize(vec3(-0.45,0.75,0.55)); vec3 H=normalize(L1+V);
  float nh=max(dot(N,H),0.0);
  float spec=pow(nh,90.0)*0.6+pow(nh,14.0)*0.05;
  float back=pow(max(dot(N,normalize(vec3(0.75,-0.45,0.25))),0.0),3.0)*0.18;
  vec3 rimCol=mix(uColB,uColC,smoothstep(-0.7,0.9,-N.y+N.x*0.35));
  vec3 glass=uColA*(0.16+0.22*ndv);
  vec3 col=glass+acc+rimCol*fres*(0.55+uGlow*0.85)+vec3(spec)*vec3(0.85,0.95,1.0)+uColC*back;
  col+=uColB*fres*uMic*0.9;
  col=grade(col);
  float lum=dot(col,vec3(0.299,0.587,0.114));
  gl_FragColor=vec4(col,clamp(0.6+fres*0.4+lum*0.25,0.0,1.0));
}`,K="varying vec2 vP; void main(){ vP=position.xy; gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.0); }",U=`
uniform float uTime, uGlow, uMic, uScale, uPulse;
uniform vec3 uColB, uColC;
varying vec2 vP;
${b}
void main(){
  float r=length(vP)/(uScale*1.26);   // the plane sits behind the sphere: its silhouette is 1.26× larger there
  float edge=exp(-max(r-0.98,0.0)*6.5)*smoothstep(0.55,1.0,r);
  float wide=exp(-r*r*2.0)*0.32;
  float ph=fract(r*0.85-uPulse);
  float ripple=smoothstep(0.0,0.05,ph)*smoothstep(0.2,0.05,ph)*uMic*smoothstep(1.0,1.12,r)*exp(-(r-1.0)*1.3);
  vec3 col=mix(uColB,uColC,0.35)*(edge*(0.28+uGlow*0.7)+wide*uGlow*0.8)+uColB*ripple*0.9;
  col*=1.0-smoothstep(1.15,1.48,r);   // nothing left at the canvas edge (no visible box); the wide bloom is CSS
  gl_FragColor=vec4(grade(col),0.0);
}`,ee=`
uniform float uTime, uFlow, uSwirl, uScale, uPixel, uParticles, uHigh;
attribute vec4 aSeed; attribute vec2 aRand;
varying float vA; varying float vMix;
${_}
void main(){
  float r=aSeed.x; bool inside=r<1.0;
  float ang=aSeed.y+(inside?uSwirl*1.6:uFlow)*aSeed.w*(1.5-min(r,1.9)*0.45);
  float inc=aSeed.z+0.15*sin(uTime*0.2+aRand.x*6.28);
  vec3 p=vec3(cos(ang)*sin(inc),cos(inc),sin(ang)*sin(inc))*r;
  p+=0.05*vec3(snoise(p*0.9+uTime*0.08),snoise(p*0.9+vec3(3.1,uTime*0.08,0.0)),0.0);
  p*=uScale;
  vec4 mv=modelViewMatrix*vec4(p,1.0);
  gl_Position=projectionMatrix*mv;
  float tw=0.55+0.45*sin(uTime*(0.8+aRand.y*2.2)+aRand.x*40.0);
  gl_PointSize=(1.0+aRand.y*2.0)*(1.0+uHigh*0.9)*uPixel*(5.4/-mv.z);
  float behind=(p.z<0.0&&length(p.xy)<uScale*1.02)?0.35:1.0;
  vA=tw*uParticles*behind*(inside?0.55:smoothstep(1.78,1.2,r));
  vMix=aRand.x;
}`,oe=`
uniform vec3 uColB, uColC;
varying float vA; varying float vMix;
${b}
void main(){
  vec2 d=gl_PointCoord-0.5; float a=exp(-dot(d,d)*26.0)*vA;
  vec3 col=mix(uColB,mix(uColC,vec3(0.85,0.97,1.0),0.4),step(0.72,vMix));
  gl_FragColor=vec4(grade(col)*a,0.0);
}`,ae="varying vec3 vL; varying vec3 vW; void main(){ vL=position; vec4 w=modelMatrix*vec4(position,1.0); vW=w.xyz; gl_Position=projectionMatrix*viewMatrix*w; }",te=`
uniform float uPhase, uGlow, uR, uW, uScale, uMix;
uniform vec3 uColB, uColC;
varying vec3 vL; varying vec3 vW;
${b}
void main(){
  float a=atan(vL.y,vL.x)/6.28318+0.5;
  float head=fract(a-uPhase);
  float comet=pow(head,10.0)*1.3+pow(head,3.0)*0.25;
  float across=1.0-abs((length(vL.xy)-uR)/uW);
  across=smoothstep(0.0,1.0,across);
  float behind=(vW.z<0.0&&length(vW.xy)<uScale*1.02)?0.3:1.0;
  vec3 col=mix(uColB,uColC,uMix)*(0.16+comet)*uGlow*across*behind;
  gl_FragColor=vec4(grade(col),0.0);
}`,B={transparent:!0,depthWrite:!1,blending:I,blendSrc:E,blendDst:E,blendSrcAlpha:H,blendDstAlpha:E},W=[{name:"high",dpr:1.5,steps:6,particles:1,detail:1},{name:"medium",dpr:1.15,steps:4,particles:.6,detail:1},{name:"low",dpr:.85,steps:3,particles:.35,detail:0},{name:"min",dpr:.6,steps:2,particles:.22,detail:0}],g=2200,L=c=>new h(c[0],c[1],c[2]);function re(){const{gl:c,setDpr:P,size:w,set:z}=q(),m=l.useRef(0),N=l.useRef({acc:0,n:0,good:0}),a=l.useMemo(()=>({uTime:{value:0},uScale:{value:1},uAlert:{value:0},uDesat:{value:0},uColA:{value:new h},uColB:{value:new h},uColC:{value:new h},uGlow:{value:.4},uMic:{value:0}}),[]),x=l.useMemo(()=>new M({vertexShader:Q,fragmentShader:J,transparent:!0,depthWrite:!1,uniforms:{...a,uDeform:{value:.2},uOnset:{value:0},uEnergy:{value:.5},uSwirl:{value:0},uSteps:{value:6},uLevel:{value:0}}}),[a]),y=l.useMemo(()=>new T(1,40),[]),A=l.useMemo(()=>new T(1,22),[]),R=l.useRef(null),C=l.useMemo(()=>new M({vertexShader:K,fragmentShader:U,...B,uniforms:{...a,uPulse:{value:0}}}),[a]),u=l.useMemo(()=>{const e=new $,r=new Float32Array(g*4),d=new Float32Array(g*2),i=new Float32Array(g*3);for(let o=0;o<g;o++){const v=o%4===3?.25+Math.random()*.65:1.1+Math.pow(Math.random(),1.8)*.62;r.set([v,Math.random()*Math.PI*2,Math.acos(2*Math.random()-1),(.4+Math.random())*(Math.random()<.5?-1:1)],o*4),d.set([Math.random(),Math.random()],o*2)}e.setAttribute("position",new j(i,3)),e.setAttribute("aSeed",new j(r,4)),e.setAttribute("aRand",new j(d,2)),e.boundingSphere=new k(new h,3);const t=new M({vertexShader:ee,fragmentShader:oe,...B,uniforms:{...a,uFlow:{value:0},uSwirl:{value:0},uPixel:{value:1},uParticles:{value:.5},uHigh:{value:0}}});return{g:e,m:t}},[a]),S=l.useMemo(()=>[{r:1.3,w:.006,tilt:[1.22,.18,0],speed:1,mix:.15},{r:1.45,w:.005,tilt:[1.38,-.42,.3],speed:-.7,mix:.6},{r:1.62,w:.0045,tilt:[1.05,.55,-.2],speed:.45,mix:.35}].map(e=>({d:e,g:new X(e.r-e.w,e.r+e.w,256,1),m:new M({vertexShader:ae,fragmentShader:te,...B,side:Y,uniforms:{...a,uPhase:{value:0},uR:{value:e.r},uW:{value:e.w},uMix:{value:e.mix}}})})),[a]),G=l.useRef([]),D=e=>{const r=W[e];P(Math.min(window.devicePixelRatio||1,r.dpr)),x.uniforms.uSteps.value=r.steps,u.g.setDrawRange(0,Math.round(g*r.particles)),R.current&&(R.current.geometry=r.detail?y:A),f.stats.quality=r.name};return l.useEffect(()=>{D(0),f.stats.renderer="webgl";const e=()=>z({frameloop:document.hidden?"never":"always"});return document.addEventListener("visibilitychange",e),()=>{document.removeEventListener("visibilitychange",e),f.stats.renderer="none"}},[]),l.useEffect(()=>()=>{y.dispose(),A.dispose(),x.dispose(),C.dispose(),u.g.dispose(),u.m.dispose(),S.forEach(e=>{e.g.dispose(),e.m.dispose()})},[y,A,x,C,u,S]),Z((e,r)=>{const d=r*1e3,i=N.current;if(i.acc+=d,i.n++,i.acc>1500){const s=i.acc/i.n;f.stats.frameMs=+s.toFixed(1),f.stats.fps=+(1e3/s).toFixed(1),s>21&&m.current<W.length-1?(m.current++,D(m.current),i.good=0):s<13.5?++i.good>=4&&m.current>0&&(m.current--,D(m.current),i.good=0):i.good=0,i.acc=0,i.n=0}const t=f.step(r),o=t.v;a.uTime.value=t.time,a.uScale.value=o.scale,a.uAlert.value=o.alert,a.uDesat.value=o.desat,a.uColA.value.copy(L(o.colA)),a.uColB.value.copy(L(o.colB)),a.uColC.value.copy(L(o.colC)),a.uGlow.value=o.glow,a.uMic.value=t.mic*o.micGain;const p=x.uniforms;p.uDeform.value=o.deform,p.uOnset.value=t.aOnset*o.voice,p.uEnergy.value=o.energy,p.uSwirl.value=t.swirlPhase,p.uLevel.value=t.aLevel,C.uniforms.uPulse.value=t.time*.55;const v=u.m.uniforms;v.uFlow.value=t.flowPhase,v.uSwirl.value=t.swirlPhase,v.uParticles.value=o.particles,v.uHigh.value=t.aHigh*o.voice,v.uPixel.value=c.getPixelRatio()*w.height/900,S.forEach((s,O)=>{s.m.uniforms.uPhase.value=t.ringPhase*s.d.speed,s.m.uniforms.uGlow.value=o.ringGlow;const F=G.current[O];F&&(F.rotation.set(s.d.tilt[0]+Math.sin(t.ringPhase*.21+O)*.05,s.d.tilt[1]+t.ringPhase*.05*s.d.speed,s.d.tilt[2]),F.scale.setScalar(o.scale))})}),n.jsxs(n.Fragment,{children:[n.jsx("mesh",{position:[0,0,-1.4],renderOrder:0,material:C,children:n.jsx("planeGeometry",{args:[8.5,8.5]})}),n.jsx("mesh",{ref:R,geometry:y,material:x,renderOrder:1}),n.jsx("points",{geometry:u.g,material:u.m,renderOrder:2,frustumCulled:!1}),S.map((e,r)=>n.jsx("mesh",{ref:d=>{G.current[r]=d},geometry:e.g,material:e.m,renderOrder:3,frustumCulled:!1},r))]})}function ne({onReady:c,onLost:P}){return n.jsx(V,{className:"sphere-gl",dpr:Math.min(window.devicePixelRatio||1,1.5),camera:{position:[0,0,5.4],fov:35,near:.1,far:30},gl:{alpha:!0,antialias:!1,premultipliedAlpha:!0,powerPreference:"default",preserveDrawingBuffer:!1},onCreated:({gl:w})=>{w.setClearColor(0,0),w.domElement.addEventListener("webglcontextlost",z=>{z.preventDefault(),P()}),requestAnimationFrame(()=>requestAnimationFrame(c))},"aria-hidden":"true",children:n.jsx(re,{})})}export{ne as default};
