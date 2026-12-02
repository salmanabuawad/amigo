// The AMIGO intelligent sphere, WebGL (three.js through React Three Fiber, custom GLSL; original design).
//   halo      — a soft glow plane behind the sphere; listening pulses travel outward on it
//   core      — a deformed glass shell (fresnel rim, two lights, refraction-bent view ray) with flowing energy inside,
//               raymarched in a few steps through domain-warped noise filaments
//   particles — fine points orbiting around and inside the shell
//   rings     — three thin luminous orbital rings with travelling bright arcs
// All motion comes from sphere/driver.ts (state machine + audio). Adaptive quality: the frame time is measured and the
// pixel ratio, raymarch steps and particle count step down (or back up); rendering stops while the page is hidden.
// This module is loaded lazily (three.js is its own chunk), so the first paint never waits for it.
import { useEffect, useMemo, useRef } from 'react';
import { Canvas, useFrame, useThree } from '@react-three/fiber';
import * as THREE from 'three';
import { driver } from './driver';

// 3D simplex noise: Stefan Gustavson / Ian McEwan (Ashima Arts), "webgl-noise", MIT licence.
const NOISE = /* glsl */ `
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
}`;

// colour treatment shared by all parts: subtle amber for ERROR, calm desaturated blue-grey for OFFLINE
const GRADE = /* glsl */ `
uniform float uAlert, uDesat;
vec3 grade(vec3 c){
  float l=dot(c,vec3(0.299,0.587,0.114));
  c=mix(c, vec3(1.0,0.64,0.24)*(l*1.7+0.04), uAlert*0.55);
  return mix(c, vec3(l)*vec3(0.8,0.88,1.0), uDesat);
}`;

const coreVert = /* glsl */ `
uniform float uTime, uDeform, uScale, uOnset;
varying vec3 vN; varying vec3 vWorld; varying vec3 vObj;
${NOISE}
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
}`;

const coreFrag = /* glsl */ `
uniform float uTime, uEnergy, uSwirl, uGlow, uSteps, uMic, uLevel;
uniform vec3 uColA, uColB, uColC;
varying vec3 vN; varying vec3 vWorld; varying vec3 vObj;
${NOISE}
${GRADE}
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
}`;

const haloVert = /* glsl */ `varying vec2 vP; void main(){ vP=position.xy; gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.0); }`;
const haloFrag = /* glsl */ `
uniform float uTime, uGlow, uMic, uScale, uPulse;
uniform vec3 uColB, uColC;
varying vec2 vP;
${GRADE}
void main(){
  float r=length(vP)/(uScale*1.26);   // the plane sits behind the sphere: its silhouette is 1.26× larger there
  float edge=exp(-max(r-0.98,0.0)*6.5)*smoothstep(0.55,1.0,r);
  float wide=exp(-r*r*2.0)*0.32;
  float ph=fract(r*0.85-uPulse);
  float ripple=smoothstep(0.0,0.05,ph)*smoothstep(0.2,0.05,ph)*uMic*smoothstep(1.0,1.12,r)*exp(-(r-1.0)*1.3);
  vec3 col=mix(uColB,uColC,0.35)*(edge*(0.28+uGlow*0.7)+wide*uGlow*0.8)+uColB*ripple*0.9;
  col*=1.0-smoothstep(1.15,1.48,r);   // nothing left at the canvas edge (no visible box); the wide bloom is CSS
  gl_FragColor=vec4(grade(col),0.0);
}`;

const partVert = /* glsl */ `
uniform float uTime, uFlow, uSwirl, uScale, uPixel, uParticles, uHigh;
attribute vec4 aSeed; attribute vec2 aRand;
varying float vA; varying float vMix;
${NOISE}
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
}`;
const partFrag = /* glsl */ `
uniform vec3 uColB, uColC;
varying float vA; varying float vMix;
${GRADE}
void main(){
  vec2 d=gl_PointCoord-0.5; float a=exp(-dot(d,d)*26.0)*vA;
  vec3 col=mix(uColB,mix(uColC,vec3(0.85,0.97,1.0),0.4),step(0.72,vMix));
  gl_FragColor=vec4(grade(col)*a,0.0);
}`;

const ringVert = /* glsl */ `varying vec3 vL; varying vec3 vW; void main(){ vL=position; vec4 w=modelMatrix*vec4(position,1.0); vW=w.xyz; gl_Position=projectionMatrix*viewMatrix*w; }`;
const ringFrag = /* glsl */ `
uniform float uPhase, uGlow, uR, uW, uScale, uMix;
uniform vec3 uColB, uColC;
varying vec3 vL; varying vec3 vW;
${GRADE}
void main(){
  float a=atan(vL.y,vL.x)/6.28318+0.5;
  float head=fract(a-uPhase);
  float comet=pow(head,10.0)*1.3+pow(head,3.0)*0.25;
  float across=1.0-abs((length(vL.xy)-uR)/uW);
  across=smoothstep(0.0,1.0,across);
  float behind=(vW.z<0.0&&length(vW.xy)<uScale*1.02)?0.3:1.0;
  vec3 col=mix(uColB,uColC,uMix)*(0.16+comet)*uGlow*across*behind;
  gl_FragColor=vec4(grade(col),0.0);
}`;

// additive into a transparent canvas: colour adds, alpha untouched (the page's navy background shows through)
const ADD: Partial<THREE.ShaderMaterialParameters> = {
  transparent: true, depthWrite: false, blending: THREE.CustomBlending,
  blendSrc: THREE.OneFactor, blendDst: THREE.OneFactor, blendSrcAlpha: THREE.ZeroFactor, blendDstAlpha: THREE.OneFactor,
};

const LEVELS = [
  { name: 'high', dpr: 1.5, steps: 6, particles: 1, detail: 1 },
  { name: 'medium', dpr: 1.15, steps: 4, particles: 0.6, detail: 1 },
  { name: 'low', dpr: 0.85, steps: 3, particles: 0.35, detail: 0 },
  { name: 'min', dpr: 0.6, steps: 2, particles: 0.22, detail: 0 },
];
const MAX_PARTICLES = 2200;

const col3 = (c: [number, number, number]) => new THREE.Vector3(c[0], c[1], c[2]);

function Scene() {
  const { gl, setDpr, size, set } = useThree();
  const quality = useRef(0);
  const meas = useRef({ acc: 0, n: 0, good: 0 });

  const shared = useMemo(() => ({
    uTime: { value: 0 }, uScale: { value: 1 }, uAlert: { value: 0 }, uDesat: { value: 0 },
    uColA: { value: new THREE.Vector3() }, uColB: { value: new THREE.Vector3() }, uColC: { value: new THREE.Vector3() },
    uGlow: { value: 0.4 }, uMic: { value: 0 },
  }), []);

  const core = useMemo(() => new THREE.ShaderMaterial({
    vertexShader: coreVert, fragmentShader: coreFrag, transparent: true, depthWrite: false,
    uniforms: { ...shared, uDeform: { value: 0.2 }, uOnset: { value: 0 }, uEnergy: { value: 0.5 }, uSwirl: { value: 0 }, uSteps: { value: 6 }, uLevel: { value: 0 } },
  }), [shared]);
  const geoHi = useMemo(() => new THREE.IcosahedronGeometry(1, 40), []);
  const geoLo = useMemo(() => new THREE.IcosahedronGeometry(1, 22), []);
  const coreMesh = useRef<THREE.Mesh>(null);

  const halo = useMemo(() => new THREE.ShaderMaterial({ vertexShader: haloVert, fragmentShader: haloFrag, ...ADD, uniforms: { ...shared, uPulse: { value: 0 } } }), [shared]);

  const parts = useMemo(() => {
    const g = new THREE.BufferGeometry();
    const seed = new Float32Array(MAX_PARTICLES * 4), rnd = new Float32Array(MAX_PARTICLES * 2), pos = new Float32Array(MAX_PARTICLES * 3);
    for (let i = 0; i < MAX_PARTICLES; i++) {
      const inside = i % 4 === 3;
      const r = inside ? 0.25 + Math.random() * 0.65 : 1.1 + Math.pow(Math.random(), 1.8) * 0.62;
      seed.set([r, Math.random() * Math.PI * 2, Math.acos(2 * Math.random() - 1), (0.4 + Math.random()) * (Math.random() < 0.5 ? -1 : 1)], i * 4);
      rnd.set([Math.random(), Math.random()], i * 2);
    }
    // shuffle-free: draw range cuts evenly because inside/outside particles alternate
    g.setAttribute('position', new THREE.BufferAttribute(pos, 3));
    g.setAttribute('aSeed', new THREE.BufferAttribute(seed, 4));
    g.setAttribute('aRand', new THREE.BufferAttribute(rnd, 2));
    g.boundingSphere = new THREE.Sphere(new THREE.Vector3(), 3);
    const m = new THREE.ShaderMaterial({ vertexShader: partVert, fragmentShader: partFrag, ...ADD,
      uniforms: { ...shared, uFlow: { value: 0 }, uSwirl: { value: 0 }, uPixel: { value: 1 }, uParticles: { value: 0.5 }, uHigh: { value: 0 } } });
    return { g, m };
  }, [shared]);

  const rings = useMemo(() => [
    { r: 1.3, w: 0.006, tilt: [1.22, 0.18, 0], speed: 1, mix: 0.15 },
    { r: 1.45, w: 0.005, tilt: [1.38, -0.42, 0.3], speed: -0.7, mix: 0.6 },
    { r: 1.62, w: 0.0045, tilt: [1.05, 0.55, -0.2], speed: 0.45, mix: 0.35 },
  ].map((d) => ({
    d, g: new THREE.RingGeometry(d.r - d.w, d.r + d.w, 256, 1),
    m: new THREE.ShaderMaterial({ vertexShader: ringVert, fragmentShader: ringFrag, ...ADD, side: THREE.DoubleSide,
      uniforms: { ...shared, uPhase: { value: 0 }, uR: { value: d.r }, uW: { value: d.w }, uMix: { value: d.mix } } }),
  })), [shared]);
  const ringRefs = useRef<(THREE.Mesh | null)[]>([]);

  const applyQuality = (q: number) => {
    const L = LEVELS[q];
    setDpr(Math.min(window.devicePixelRatio || 1, L.dpr));
    core.uniforms.uSteps.value = L.steps;
    parts.g.setDrawRange(0, Math.round(MAX_PARTICLES * L.particles));
    if (coreMesh.current) coreMesh.current.geometry = L.detail ? geoHi : geoLo;
    driver.stats.quality = L.name;
  };
  useEffect(() => {
    applyQuality(0);
    driver.stats.renderer = 'webgl';
    // pause while the page is hidden
    const vis = () => set({ frameloop: document.hidden ? 'never' : 'always' });
    document.addEventListener('visibilitychange', vis);
    return () => { document.removeEventListener('visibilitychange', vis); driver.stats.renderer = 'none'; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  useEffect(() => () => { geoHi.dispose(); geoLo.dispose(); core.dispose(); halo.dispose(); parts.g.dispose(); parts.m.dispose(); rings.forEach((r) => { r.g.dispose(); r.m.dispose(); }); }, [geoHi, geoLo, core, halo, parts, rings]);

  useFrame((_, delta) => {
    // adaptive quality: average frame time over ~1.5 s
    const ms = delta * 1000, M = meas.current;
    M.acc += ms; M.n++;
    if (M.acc > 1500) {
      const avg = M.acc / M.n;
      driver.stats.frameMs = +avg.toFixed(1); driver.stats.fps = +(1000 / avg).toFixed(1);
      if (avg > 21 && quality.current < LEVELS.length - 1) { quality.current++; applyQuality(quality.current); M.good = 0; }
      else if (avg < 13.5) { if (++M.good >= 4 && quality.current > 0) { quality.current--; applyQuality(quality.current); M.good = 0; } }
      else M.good = 0;
      M.acc = 0; M.n = 0;
    }
    const f = driver.step(delta), v = f.v;
    shared.uTime.value = f.time; shared.uScale.value = v.scale; shared.uAlert.value = v.alert; shared.uDesat.value = v.desat;
    shared.uColA.value.copy(col3(v.colA)); shared.uColB.value.copy(col3(v.colB)); shared.uColC.value.copy(col3(v.colC));
    shared.uGlow.value = v.glow; shared.uMic.value = f.mic * v.micGain;
    const cu = core.uniforms;
    cu.uDeform.value = v.deform; cu.uOnset.value = f.aOnset * v.voice; cu.uEnergy.value = v.energy; cu.uSwirl.value = f.swirlPhase; cu.uLevel.value = f.aLevel;
    halo.uniforms.uPulse.value = f.time * 0.55;
    const pu = parts.m.uniforms;
    pu.uFlow.value = f.flowPhase; pu.uSwirl.value = f.swirlPhase; pu.uParticles.value = v.particles; pu.uHigh.value = f.aHigh * v.voice;
    pu.uPixel.value = gl.getPixelRatio() * size.height / 900;
    rings.forEach((r, i) => {
      r.m.uniforms.uPhase.value = f.ringPhase * r.d.speed;
      r.m.uniforms.uGlow.value = v.ringGlow;
      const mesh = ringRefs.current[i];
      if (mesh) {
        mesh.rotation.set(r.d.tilt[0] + Math.sin(f.ringPhase * 0.21 + i) * 0.05, r.d.tilt[1] + f.ringPhase * 0.05 * r.d.speed, r.d.tilt[2]);
        mesh.scale.setScalar(v.scale);
      }
    });
  });

  return (
    <>
      <mesh position={[0, 0, -1.4]} renderOrder={0} material={halo}><planeGeometry args={[8.5, 8.5]} /></mesh>
      <mesh ref={coreMesh} geometry={geoHi} material={core} renderOrder={1} />
      <points geometry={parts.g} material={parts.m} renderOrder={2} frustumCulled={false} />
      {rings.map((r, i) => <mesh key={i} ref={(m) => { ringRefs.current[i] = m; }} geometry={r.g} material={r.m} renderOrder={3} frustumCulled={false} />)}
    </>
  );
}

export default function Sphere3D({ onReady, onLost }: { onReady: () => void; onLost: () => void }) {
  return (
    <Canvas
      className="sphere-gl"
      dpr={Math.min(window.devicePixelRatio || 1, 1.5)}
      camera={{ position: [0, 0, 5.4], fov: 35, near: 0.1, far: 30 }}
      gl={{ alpha: true, antialias: false, premultipliedAlpha: true, powerPreference: 'default', preserveDrawingBuffer: false }}
      onCreated={({ gl }) => {
        gl.setClearColor(0x000000, 0);
        gl.domElement.addEventListener('webglcontextlost', (e) => { e.preventDefault(); onLost(); });
        requestAnimationFrame(() => requestAnimationFrame(onReady));
      }}
      aria-hidden="true"
    >
      <Scene />
    </Canvas>
  );
}
