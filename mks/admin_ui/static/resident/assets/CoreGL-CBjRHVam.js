import{j as b,r as v}from"./react-CBBv5lmN.js";import{C as U,u as X,O as J,S as $,a as T,b as Y,c as Z,V as O,d as ee,B as z,e as C,f as E}from"./orb3d-_NGUJuvj.js";import{Q as D,L as u,W as G,C as x}from"./index-cNbhtJ8H.js";const y=e=>new O(parseInt(e.slice(1,3),16)/255,parseInt(e.slice(3,5),16)/255,parseInt(e.slice(5,7),16)/255),q=`
uniform vec3 cDiscIn, cDiscOut, cRing, cHalo, cCyan, cIce, cBlue, cViolet, cMagenta, cPed, cAmber;
uniform float uAlert;
vec4 over(vec4 s, vec4 d){ return s + d*(1.0-s.a); }
vec3 tint(vec3 c){ float l=dot(c,vec3(0.3,0.59,0.11)); return mix(c, cAmber*(l*1.6+0.03), uAlert*0.55); }
`,H="varying vec2 vP; void main(){ vP=position.xy; gl_Position=projectionMatrix*viewMatrix*modelMatrix*vec4(position,1.0); }",te=`
${q}
uniform float uRing, uArc, uPed, uRipple, uRipPh, uPulse;
varying vec2 vP;
void main(){
  vec2 p=vP; float r=length(p); float aa=max(fwidth(r),0.0015)*1.2;
  vec4 acc=vec4(0.0);
  // soft blue halo on the light page
  float h=exp(-max(r-0.96,0.0)*3.4)*0.3*(1.0+uPulse*0.5)*smoothstep(0.9,1.0,r)*(1.0-smoothstep(1.12,1.38,r));
  acc=over(vec4(cHalo*h,h),acc);
  // the disc
  float inside=1.0-smoothstep(1.0-aa,1.0+aa,r);
  vec3 dc=mix(cDiscIn,cDiscOut,pow(clamp(r,0.0,1.0),1.4));
  float rr=abs(fract(r/0.105)-0.5)*0.105;
  dc+=cRing*(1.0-smoothstep(0.0,aa*1.4+0.0015,rr))*smoothstep(0.42,0.85,r)*0.16;
  float rip=0.0;
  for(int i=0;i<3;i++){ float ph=fract(uRipPh+float(i)/3.0); float rad=0.6+ph*0.42; rip+=exp(-pow((r-rad)/0.016,2.0))*(1.0-ph); }
  dc+=cCyan*rip*uRipple*0.7;
  dc+=mix(cCyan,cViolet,0.5+0.5*p.x)*exp(-(1.0-min(r,1.0))*15.0)*(0.35+uPulse*0.4+uArc*0.2);
  // the globe's body: a translucent blue-violet sphere, lighter towards its rim, so the dotted globe reads as a sphere
  vec2 gp=(p-vec2(0.0,${u.globe.y.toFixed(3)}))/${u.globe.r.toFixed(3)};
  float gd=length(gp); float gaa=max(fwidth(gd),0.002)*1.5;
  float gin=1.0-smoothstep(1.0-gaa,1.0+gaa,gd);
  vec3 gb=mix(cBlue*0.32,mix(cViolet,cBlue,0.4)*0.75,pow(gd,2.2))+cCyan*exp(-(1.0-min(gd,1.0))*22.0)*0.55;
  gb+=cBlue*0.25*(1.0-gd)*(0.6+0.4*gp.y);
  dc=mix(dc,gb,gin*0.85);
  dc+=cBlue*exp(-max(gd-1.0,0.0)*9.0)*(1.0-gin)*0.35;   // soft glow around the globe
  acc=over(vec4(tint(dc),1.0)*inside,acc);
  // holographic arcs just outside the edge
  float ang=atan(p.y,p.x)/6.28318+0.5;
  for(int i=0;i<3;i++){
    float R=i==0?${u.arcs[0].toFixed(3)}:(i==1?${u.arcs[1].toFixed(3)}:${u.arcs[2].toFixed(3)});
    float line=1.0-smoothstep(0.003,0.003+aa,abs(r-R));
    float sp=i==1?-1.0:1.0;
    float a=fract(ang*(i==2?2.0:1.0)+uRing*sp*(1.0+float(i)*0.4)+float(i)*0.37);
    float mask=smoothstep(0.0,0.05,a)*(1.0-smoothstep(0.3,0.42,a));
    float I=(line+exp(-pow((r-R)/0.012,2.0))*0.25)*mask*uArc*(0.95-float(i)*0.18);
    acc=over(vec4(tint(mix(cCyan,cViolet,float(i)*0.5))*I,I*0.8),acc);
  }
  // pedestal: a dark platform with glowing elliptical rings
  float py=${u.pedestal.y.toFixed(3)}, sq=${u.pedestal.squash.toFixed(3)}, pr=${u.pedestal.r.toFixed(3)}, th=0.06;
  float er=length(vec2(p.x,(p.y-py)/sq)), er2=length(vec2(p.x,(p.y-py+th)/sq));
  float eaa=max(fwidth(er),0.002)*1.5;
  float wall=max(1.0-smoothstep(pr-eaa,pr+eaa,er2), step(abs(p.x),pr)*step(p.y,py)*step(py-th,p.y));
  vec3 wc=mix(cPed,cViolet*0.55,smoothstep(pr-0.2,pr,er2)*0.8);
  acc=over(vec4(tint(wc),1.0)*wall,acc);
  float topm=1.0-smoothstep(pr-eaa,pr+eaa,er);
  vec3 tc=mix(cPed*1.6,cPed,er/pr);
  float rings=0.0;
  for(int i=0;i<4;i++){ float R=0.17+float(i)*0.155+fract(uRipPh)*0.03*uRipple; rings+=(1.0-smoothstep(0.0,0.012+eaa,abs(er-R)))*(1.0-float(i)*0.12); }
  tc+=cCyan*rings*uPed*0.9;
  tc+=cViolet*(1.0-smoothstep(0.0,0.02+eaa,abs(er-(pr-0.03))))*uPed*1.1;
  tc+=cIce*exp(-er*er*38.0)*(0.6+uPed*0.6);
  acc=over(vec4(tint(tc),1.0)*topm,acc);
  // glow spilling from the pedestal onto the page
  float pg=exp(-max(er-pr,0.0)*5.0)*smoothstep(pr-0.05,pr+0.02,er)*0.35*uPed;
  acc=over(vec4(tint(mix(cCyan,cViolet,0.5))*pg,pg*0.6),acc);
  gl_FragColor=acc;
}`,ae=`
${q}
uniform float uWaveAmp, uWaveFreq, uWavePh, uBeam, uBeamPh, uCore, uCyanBias, uLines;
uniform vec3 uW[3]; uniform float uWPh[3];
varying vec2 vP;
void main(){
  vec2 p=vP; vec4 acc=vec4(0.0);
  float y0=${u.globe.y.toFixed(3)};
  // ribbon waves across the equator
  float env=1.0-smoothstep(0.5,1.12,abs(p.x));
  float A=uWaveAmp;
  if(abs(p.y-y0)<0.62*A+0.2){
    float w=max(fwidth(p.y),0.001)*1.5;
    float sum=0.0;
    for(int b=0;b<3;b++){
      for(int j=0;j<8;j++){
        if(float(j)>=uLines) break;
        float fj=float(j)/max(uLines-1.0,1.0)-0.5;
        float ph=uW[b].z*uWavePh+uWPh[b]+fj*0.8;
        float y=y0+uW[b].x*A*env*sin(uW[b].y*uWaveFreq*p.x+ph)+fj*0.07*env*(0.5+A*0.6);
        float d=abs(p.y-y);
        sum+=(1.0-smoothstep(0.0,w,d))*(1.0-abs(fj)*0.6)+exp(-pow(d/0.045,2.0))*0.28;
      }
    }
    vec3 col=mix(cCyan,mix(cViolet,cMagenta,0.45),smoothstep(-0.75+uCyanBias*0.7,0.85+uCyanBias*0.7,p.x));
    float I=clamp(sum*env*1.15,0.0,2.2)*(0.85+0.15*step(0.5,fract(p.x*80.0)));
    acc=over(vec4(tint(col)*I,clamp(I*0.65,0.0,1.0)),acc);
  }
  // the vertical beam: from above the disc down through the centre to the pedestal
  float bx=abs(p.x);
  float inY=(1.0-smoothstep(${(u.canvas.top-.5).toFixed(2)},${u.canvas.top.toFixed(2)},p.y))*smoothstep(${(u.pedestal.y-.01).toFixed(3)},${(u.pedestal.y+.06).toFixed(3)},p.y);
  float puls=0.78+0.22*sin(p.y*11.0-uBeamPh*6.0);
  float cb=exp(-pow(bx/0.006,2.0))+exp(-pow(bx/0.028,2.0))*0.45+exp(-pow(bx/0.11,2.0))*0.12;
  float I=cb*inY*puls*uBeam;
  acc=over(vec4(tint(mix(cBlue,cIce,clamp(cb,0.0,1.0)))*I,clamp(I*0.55,0.0,1.0)),acc);
  // the energy core
  float dc=length(p-vec2(0.0,y0));
  float cg=(exp(-dc*dc*70.0)*0.9+exp(-dc*dc*8.0)*0.22)*uCore;
  acc=over(vec4(tint(mix(cCyan,cIce,0.6))*cg,clamp(cg*0.5,0.0,1.0)),acc);
  gl_FragColor=acc;
}`,K=`
mat3 rotY(float a){float c=cos(a),s=sin(a);return mat3(c,0.0,-s,0.0,1.0,0.0,s,0.0,c);}
mat3 rotX(float a){float c=cos(a),s=sin(a);return mat3(1.0,0.0,0.0,0.0,c,s,0.0,-s,c);}
uniform float uRot, uInner, uTime, uPx, uDots, uScale;
vec3 place(vec3 dir, float r, float kind, float rnd){
  float a=kind>1.5?uInner*(1.0+rnd)+rnd*6.28:uRot;
  vec3 d=rotX(0.32)*rotY(a)*(dir*r);
  return d;
}
vec2 toDisc(vec3 d){ return vec2(0.0,${u.globe.y.toFixed(3)})+d.xy*${u.globe.r.toFixed(3)}*uScale; }
`,oe=`
${K}
attribute vec3 aDir; attribute vec3 aK;   // radius, kind (0 surface, 1 neural, 2 inner), random
uniform vec3 cCyan, cIce, cBlue;
varying float vA; varying vec3 vC;
void main(){
  vec3 d=place(aDir,aK.x,aK.y,aK.z);
  gl_Position=projectionMatrix*viewMatrix*vec4(toDisc(d),0.0,1.0);
  float f=clamp(d.z*0.5+0.5,0.0,1.0);
  float size=aK.y>0.5&&aK.y<1.5?4.0:(aK.y>1.5?2.2:2.5);
  gl_PointSize=size*(0.55+0.75*f)*uPx;
  float tw=0.75+0.25*sin(uTime*(1.0+aK.z*3.0)+aK.z*50.0);
  vA=(aK.y>1.5?0.65:(0.22+0.78*f))*tw*uDots*1.4;
  vC=aK.y>0.5&&aK.y<1.5?cIce:mix(cBlue,mix(cCyan,cIce,0.35),f);
}`,N=`
${q}
varying float vA; varying vec3 vC;
void main(){ vec2 d=gl_PointCoord-0.5; float a=min(exp(-dot(d,d)*14.0)*vA,1.0); gl_FragColor=vec4(tint(vC)*a,a*0.45); }`,re=`
${K}
attribute vec3 aDir;
uniform vec3 cCyan, cBlue;
varying float vA; varying vec3 vC;
void main(){
  vec3 d=place(aDir,1.0,0.0,0.0);
  gl_Position=projectionMatrix*viewMatrix*vec4(toDisc(d),0.0,1.0);
  float f=clamp(d.z*0.5+0.5,0.0,1.0);
  vA=(0.05+0.3*f)*uDots; vC=mix(cBlue,cCyan,f);
}`,se=`
${q}
varying float vA; varying vec3 vC;
void main(){ gl_FragColor=vec4(tint(vC)*vA,vA*0.6); }`,ie=`
${K}
attribute vec3 aDir; attribute float aSeed;
uniform float uStream;
uniform vec3 cCyan, cIce;
varying float vA; varying vec3 vC;
void main(){
  float s=fract(aSeed+uTime*0.42);
  float r=mix(1.65,0.03,s);
  vec3 d=rotY(s*1.8+aSeed*6.28)*aDir*r;
  gl_Position=projectionMatrix*viewMatrix*vec4(toDisc(d),0.0,1.0);
  gl_PointSize=(1.4+s*1.6)*uPx;
  vA=uStream*sin(3.14159*s)*0.95; vC=mix(cCyan,cIce,s);
}`,k={transparent:!0,depthTest:!1,depthWrite:!1,blending:Z,blendSrc:Y,blendDst:T,blendSrcAlpha:Y,blendDstAlpha:T};function ne(e){const r=new Float32Array(e*3),i=Math.PI*(3-Math.sqrt(5));for(let m=0;m<e;m++){const p=1-(m+.5)*2/e,h=Math.sqrt(1-p*p),t=i*m;r.set([Math.cos(t)*h,p,Math.sin(t)*h],m*3)}return r}const Q=()=>{const e=Math.random()*2-1,r=Math.random()*Math.PI*2,i=Math.sqrt(1-e*e);return[Math.cos(r)*i,e,Math.sin(r)*i]};function ce(e){const r=e.globe,i=ne(r),m=r+e.inner,p=new Float32Array(m*3),h=new Float32Array(m*3);p.set(i);for(let o=0;o<r;o++)h.set([1,Math.random()<.05?1:0,Math.random()],o*3);for(let o=r;o<m;o++)p.set(Q(),o*3),h.set([.15+Math.random()*.75,2,Math.random()],o*3);const t=new z;t.setAttribute("position",new C(new Float32Array(m*3),3)),t.setAttribute("aDir",new C(p,3)),t.setAttribute("aK",new C(h,3)),t.boundingSphere=new E(new O,10);let A=null;if(e.links>0){const o=[],P=new Set,F=2.6/Math.sqrt(r);for(let n=0;n<r;n++){const f=[];for(let c=0;c<r;c++){if(c===n)continue;const w=i[n*3]-i[c*3],j=i[n*3+1]-i[c*3+1],W=i[n*3+2]-i[c*3+2],l=w*w+j*j+W*W;l<F*F&&f.push([l,c])}f.sort((c,w)=>c[0]-w[0]);for(const[,c]of f.slice(0,e.links)){const w=Math.min(n,c)*r+Math.max(n,c);P.has(w)||(P.add(w),o.push(n,c))}}const S=new Float32Array(o.length*3);o.forEach((n,f)=>S.set(i.subarray(n*3,n*3+3),f*3)),A=new z,A.setAttribute("position",new C(new Float32Array(o.length*3),3)),A.setAttribute("aDir",new C(S,3)),A.boundingSphere=new E(new O,10)}const d=e.stream,B=new Float32Array(d*3),L=new Float32Array(d);for(let o=0;o<d;o++)B.set(Q(),o*3),L[o]=Math.random();const a=new z;return a.setAttribute("position",new C(new Float32Array(d*3),3)),a.setAttribute("aDir",new C(B,3)),a.setAttribute("aSeed",new C(L,1)),a.boundingSphere=new E(new O,10),{dots:t,links:A,stream:a}}function le({driver:e,startLevel:r}){const{gl:i,size:m,set:p,setDpr:h}=X(),t=u.canvas,A=v.useMemo(()=>{const l=new J(t.left,t.right,t.top,t.bottom,-10,10);return l.position.z=5,l.manual=!0,l},[t]);v.useLayoutEffect(()=>{p({camera:A})},[A,p]);const[d,B]=v.useState(r),L=v.useRef({acc:0,n:0,good:0}),a=v.useMemo(()=>({cDiscIn:{value:y(x.discInner)},cDiscOut:{value:y(x.discOuter)},cRing:{value:y(x.discRing)},cHalo:{value:y(x.halo)},cCyan:{value:y(x.cyan)},cIce:{value:y(x.ice)},cBlue:{value:y(x.blue)},cViolet:{value:y(x.violet)},cMagenta:{value:y(x.magenta)},cPed:{value:y(x.pedestal)},cAmber:{value:y(x.amber)},uAlert:{value:0},uTime:{value:0},uRot:{value:0},uInner:{value:0},uPx:{value:1},uDots:{value:1},uScale:{value:1}}),[]),o=v.useMemo(()=>new $({vertexShader:H,fragmentShader:te,...k,uniforms:{...a,uRing:{value:0},uArc:{value:.5},uPed:{value:.5},uRipple:{value:0},uRipPh:{value:0},uPulse:{value:0}}}),[a]),P=v.useMemo(()=>new $({vertexShader:H,fragmentShader:ae,...k,uniforms:{...a,uWaveAmp:{value:.5},uWaveFreq:{value:1},uWavePh:{value:0},uBeam:{value:.5},uBeamPh:{value:0},uCore:{value:.5},uCyanBias:{value:.5},uLines:{value:6},uW:{value:G.map(l=>new O(l.amp,l.k,l.speed))},uWPh:{value:G.map(l=>l.phase)}}}),[a]),F=v.useMemo(()=>new $({vertexShader:oe,fragmentShader:N,...k,uniforms:a}),[a]),S=v.useMemo(()=>new $({vertexShader:re,fragmentShader:se,...k,uniforms:a}),[a]),n=v.useMemo(()=>new $({vertexShader:ie,fragmentShader:N,...k,uniforms:{...a,uStream:{value:0}}}),[a]),f=v.useMemo(()=>ce(D[d]),[d]);v.useEffect(()=>()=>{f.dots.dispose(),f.links?.dispose(),f.stream.dispose()},[f]),v.useEffect(()=>()=>{o.dispose(),P.dispose(),F.dispose(),S.dispose(),n.dispose()},[o,P,F,S,n]),v.useEffect(()=>{h(Math.min(window.devicePixelRatio||1,D[d].dpr)),P.uniforms.uLines.value=D[d].waveLines,e.stats.quality=D[d].name},[d,h,P,e]),v.useEffect(()=>{e.stats.renderer="webgl";const l=()=>p({frameloop:document.hidden?"never":"always"});return document.addEventListener("visibilitychange",l),()=>{document.removeEventListener("visibilitychange",l),e.stats.renderer="none"}},[e,p]),ee((l,_)=>{const g=L.current;if(g.acc+=_*1e3,g.n++,g.acc>1500){const V=g.acc/g.n;e.stats.frameMs=+V.toFixed(1),e.stats.fps=+(1e3/V).toFixed(1),V>21&&d<D.length-1?(B(d+1),g.good=0):V<13.5&&d>r?++g.good>=4&&(B(d-1),g.good=0):g.good=0,g.acc=0,g.n=0}const s=e.step(_),R=s.p;a.uTime.value=s.time,a.uRot.value=s.rot,a.uInner.value=s.innerRot,a.uAlert.value=R.alert,a.uDots.value=R.dots,a.uScale.value=1+s.breathe+s.aLow*R.voice*.03,a.uPx.value=i.getPixelRatio()*(m.height/(t.top-t.bottom))/115;const I=o.uniforms;I.uRing.value=s.ringPhase,I.uArc.value=s.arcGlow,I.uPed.value=s.pedestal,I.uRipple.value=s.mic*R.mic,I.uRipPh.value=s.ripplePhase,I.uPulse.value=s.pulse;const M=P.uniforms;M.uWaveAmp.value=s.waveAmp,M.uWaveFreq.value=s.waveFreq,M.uWavePh.value=s.wavePhase,M.uBeam.value=s.beam,M.uBeamPh.value=s.beamPhase,M.uCore.value=s.core,M.uCyanBias.value=R.cyanBias,n.uniforms.uStream.value=R.stream});const c=t.right-t.left,w=t.top-t.bottom,j=(t.right+t.left)/2,W=(t.top+t.bottom)/2;return b.jsxs(b.Fragment,{children:[b.jsx("mesh",{material:o,position:[j,W,0],renderOrder:0,children:b.jsx("planeGeometry",{args:[c,w]})}),f.links?b.jsx("lineSegments",{geometry:f.links,material:S,renderOrder:1,frustumCulled:!1}):null,b.jsx("points",{geometry:f.dots,material:F,renderOrder:2,frustumCulled:!1}),b.jsx("points",{geometry:f.stream,material:n,renderOrder:3,frustumCulled:!1}),b.jsx("mesh",{material:P,position:[j,W,0],renderOrder:4,children:b.jsx("planeGeometry",{args:[c,w]})})]})}function ve({driver:e,lite:r,onReady:i,onLost:m}){const p=r?2:0;return b.jsx(U,{className:"core-gl",dpr:Math.min(window.devicePixelRatio||1,D[p].dpr),gl:{alpha:!0,antialias:!1,premultipliedAlpha:!0,powerPreference:"default"},onCreated:({gl:h})=>{h.setClearColor(0,0),h.domElement.addEventListener("webglcontextlost",t=>{t.preventDefault(),m()}),requestAnimationFrame(()=>requestAnimationFrame(i))},"aria-hidden":"true",children:b.jsx(le,{driver:e,startLevel:p})})}export{ve as default};
