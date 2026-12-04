// AmigoIntelligenceCore — WebGL (three.js through React Three Fiber, custom GLSL). Loaded lazily (its own chunk).
// Layers, back to front, in "disc radii" (disc radius 1, see config.ts):
//   back   — soft blue halo on the page, the dark navy disc with faint concentric rings, mic ripples, inner rim light,
//            thin holographic arcs outside the edge, the pedestal (elliptical glowing rings, bright landing spot)
//   globe  — a dotted particle globe (fibonacci points, brighter "neural" points, faint links between neighbours),
//            inner neural particles, and particle streams flowing into the core while searching
//   front  — layered ribbon waves across the equator (cyan → violet, driven by the real audio), the vertical beam,
//            the core glow
// Output is premultiplied with partial alpha, so glows read both on the dark disc and on the light page around it.
import { useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react';
import { Canvas, useFrame, useThree } from '@react-three/fiber';
import * as THREE from 'three';
import { COLORS, LAYOUT, QUALITY, WAVES } from './config';
import type { CoreDriver } from './driver';

const v3 = (h: string) => new THREE.Vector3(parseInt(h.slice(1, 3), 16) / 255, parseInt(h.slice(3, 5), 16) / 255, parseInt(h.slice(5, 7), 16) / 255);

const COMMON = /* glsl */ `
uniform vec3 cDiscIn, cDiscOut, cRing, cHalo, cCyan, cIce, cBlue, cViolet, cMagenta, cPed, cAmber;
uniform float uAlert;
vec4 over(vec4 s, vec4 d){ return s + d*(1.0-s.a); }
vec3 tint(vec3 c){ float l=dot(c,vec3(0.3,0.59,0.11)); return mix(c, cAmber*(l*1.6+0.03), uAlert*0.55); }
`;
const quadVert = /* glsl */ `varying vec2 vP; void main(){ vP=position.xy; gl_Position=projectionMatrix*viewMatrix*modelMatrix*vec4(position,1.0); }`;

const backFrag = /* glsl */ `
${COMMON}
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
  vec2 gp=(p-vec2(0.0,${LAYOUT.globe.y.toFixed(3)}))/${LAYOUT.globe.r.toFixed(3)};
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
    float R=i==0?${LAYOUT.arcs[0].toFixed(3)}:(i==1?${LAYOUT.arcs[1].toFixed(3)}:${LAYOUT.arcs[2].toFixed(3)});
    float line=1.0-smoothstep(0.003,0.003+aa,abs(r-R));
    float sp=i==1?-1.0:1.0;
    float a=fract(ang*(i==2?2.0:1.0)+uRing*sp*(1.0+float(i)*0.4)+float(i)*0.37);
    float mask=smoothstep(0.0,0.05,a)*(1.0-smoothstep(0.3,0.42,a));
    float I=(line+exp(-pow((r-R)/0.012,2.0))*0.25)*mask*uArc*(0.95-float(i)*0.18);
    acc=over(vec4(tint(mix(cCyan,cViolet,float(i)*0.5))*I,I*0.8),acc);
  }
  // pedestal: a dark platform with glowing elliptical rings
  float py=${LAYOUT.pedestal.y.toFixed(3)}, sq=${LAYOUT.pedestal.squash.toFixed(3)}, pr=${LAYOUT.pedestal.r.toFixed(3)}, th=0.06;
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
}`;

const frontFrag = /* glsl */ `
${COMMON}
uniform float uWaveAmp, uWaveFreq, uWavePh, uBeam, uBeamPh, uCore, uCyanBias, uLines;
uniform vec3 uW[3]; uniform float uWPh[3];
varying vec2 vP;
void main(){
  vec2 p=vP; vec4 acc=vec4(0.0);
  float y0=${LAYOUT.globe.y.toFixed(3)};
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
  float inY=(1.0-smoothstep(${(LAYOUT.canvas.top - 0.5).toFixed(2)},${LAYOUT.canvas.top.toFixed(2)},p.y))*smoothstep(${(LAYOUT.pedestal.y - 0.01).toFixed(3)},${(LAYOUT.pedestal.y + 0.06).toFixed(3)},p.y);
  float puls=0.78+0.22*sin(p.y*11.0-uBeamPh*6.0);
  float cb=exp(-pow(bx/0.006,2.0))+exp(-pow(bx/0.028,2.0))*0.45+exp(-pow(bx/0.11,2.0))*0.12;
  float I=cb*inY*puls*uBeam;
  acc=over(vec4(tint(mix(cBlue,cIce,clamp(cb,0.0,1.0)))*I,clamp(I*0.55,0.0,1.0)),acc);
  // the energy core
  float dc=length(p-vec2(0.0,y0));
  float cg=(exp(-dc*dc*70.0)*0.9+exp(-dc*dc*8.0)*0.22)*uCore;
  acc=over(vec4(tint(mix(cCyan,cIce,0.6))*cg,clamp(cg*0.5,0.0,1.0)),acc);
  gl_FragColor=acc;
}`;

const ROT = /* glsl */ `
mat3 rotY(float a){float c=cos(a),s=sin(a);return mat3(c,0.0,-s,0.0,1.0,0.0,s,0.0,c);}
mat3 rotX(float a){float c=cos(a),s=sin(a);return mat3(1.0,0.0,0.0,0.0,c,s,0.0,-s,c);}
uniform float uRot, uInner, uTime, uPx, uDots, uScale;
vec3 place(vec3 dir, float r, float kind, float rnd){
  float a=kind>1.5?uInner*(1.0+rnd)+rnd*6.28:uRot;
  vec3 d=rotX(0.32)*rotY(a)*(dir*r);
  return d;
}
vec2 toDisc(vec3 d){ return vec2(0.0,${LAYOUT.globe.y.toFixed(3)})+d.xy*${LAYOUT.globe.r.toFixed(3)}*uScale; }
`;
const dotsVert = /* glsl */ `
${ROT}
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
}`;
const dotsFrag = /* glsl */ `
${COMMON}
varying float vA; varying vec3 vC;
void main(){ vec2 d=gl_PointCoord-0.5; float a=min(exp(-dot(d,d)*14.0)*vA,1.0); gl_FragColor=vec4(tint(vC)*a,a*0.45); }`;
const linkVert = /* glsl */ `
${ROT}
attribute vec3 aDir;
uniform vec3 cCyan, cBlue;
varying float vA; varying vec3 vC;
void main(){
  vec3 d=place(aDir,1.0,0.0,0.0);
  gl_Position=projectionMatrix*viewMatrix*vec4(toDisc(d),0.0,1.0);
  float f=clamp(d.z*0.5+0.5,0.0,1.0);
  vA=(0.05+0.3*f)*uDots; vC=mix(cBlue,cCyan,f);
}`;
const linkFrag = /* glsl */ `
${COMMON}
varying float vA; varying vec3 vC;
void main(){ gl_FragColor=vec4(tint(vC)*vA,vA*0.6); }`;
const streamVert = /* glsl */ `
${ROT}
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
}`;

const PM: Partial<THREE.ShaderMaterialParameters> = {
  transparent: true, depthTest: false, depthWrite: false, blending: THREE.CustomBlending,
  blendSrc: THREE.OneFactor, blendDst: THREE.OneMinusSrcAlphaFactor, blendSrcAlpha: THREE.OneFactor, blendDstAlpha: THREE.OneMinusSrcAlphaFactor,
};

function fibonacci(n: number) {
  const out = new Float32Array(n * 3); const g = Math.PI * (3 - Math.sqrt(5));
  for (let i = 0; i < n; i++) {
    const y = 1 - (i + 0.5) * 2 / n, r = Math.sqrt(1 - y * y), a = g * i;
    out.set([Math.cos(a) * r, y, Math.sin(a) * r], i * 3);
  }
  return out;
}
const rndDir = () => { const y = Math.random() * 2 - 1, a = Math.random() * Math.PI * 2, r = Math.sqrt(1 - y * y); return [Math.cos(a) * r, y, Math.sin(a) * r]; };

/** the point clouds for one quality level (rebuilt when the level changes) */
function buildClouds(q: (typeof QUALITY)[number]) {
  const n = q.globe, fib = fibonacci(n);
  const total = n + q.inner;
  const dir = new Float32Array(total * 3), k = new Float32Array(total * 3);
  dir.set(fib);
  for (let i = 0; i < n; i++) k.set([1, Math.random() < 0.05 ? 1 : 0, Math.random()], i * 3);
  for (let i = n; i < total; i++) { dir.set(rndDir(), i * 3); k.set([0.15 + Math.random() * 0.75, 2, Math.random()], i * 3); }
  const dots = new THREE.BufferGeometry();
  dots.setAttribute('position', new THREE.BufferAttribute(new Float32Array(total * 3), 3));
  dots.setAttribute('aDir', new THREE.BufferAttribute(dir, 3));
  dots.setAttribute('aK', new THREE.BufferAttribute(k, 3));
  dots.boundingSphere = new THREE.Sphere(new THREE.Vector3(), 10);
  // links: each surface point to its nearest neighbours (a neural mesh)
  let links: THREE.BufferGeometry | null = null;
  if (q.links > 0) {
    const pairs: number[] = []; const seen = new Set<number>();
    const maxD = 2.6 / Math.sqrt(n);
    for (let i = 0; i < n; i++) {
      const best: [number, number][] = [];
      for (let j = 0; j < n; j++) {
        if (j === i) continue;
        const dx = fib[i * 3] - fib[j * 3], dy = fib[i * 3 + 1] - fib[j * 3 + 1], dz = fib[i * 3 + 2] - fib[j * 3 + 2];
        const d = dx * dx + dy * dy + dz * dz;
        if (d < maxD * maxD) best.push([d, j]);
      }
      best.sort((a, b) => a[0] - b[0]);
      for (const [, j] of best.slice(0, q.links)) { const key = Math.min(i, j) * n + Math.max(i, j); if (!seen.has(key)) { seen.add(key); pairs.push(i, j); } }
    }
    const ld = new Float32Array(pairs.length * 3);
    pairs.forEach((idx, m) => ld.set(fib.subarray(idx * 3, idx * 3 + 3), m * 3));
    links = new THREE.BufferGeometry();
    links.setAttribute('position', new THREE.BufferAttribute(new Float32Array(pairs.length * 3), 3));
    links.setAttribute('aDir', new THREE.BufferAttribute(ld, 3));
    links.boundingSphere = new THREE.Sphere(new THREE.Vector3(), 10);
  }
  const s = q.stream, sd = new Float32Array(s * 3), ss = new Float32Array(s);
  for (let i = 0; i < s; i++) { sd.set(rndDir(), i * 3); ss[i] = Math.random(); }
  const stream = new THREE.BufferGeometry();
  stream.setAttribute('position', new THREE.BufferAttribute(new Float32Array(s * 3), 3));
  stream.setAttribute('aDir', new THREE.BufferAttribute(sd, 3));
  stream.setAttribute('aSeed', new THREE.BufferAttribute(ss, 1));
  stream.boundingSphere = new THREE.Sphere(new THREE.Vector3(), 10);
  return { dots, links, stream };
}

function Scene({ driver, startLevel }: { driver: CoreDriver; startLevel: number }) {
  const { gl, size, set, setDpr } = useThree();
  const L = LAYOUT.canvas;
  const cam = useMemo(() => { const c = new THREE.OrthographicCamera(L.left, L.right, L.top, L.bottom, -10, 10); c.position.z = 5; (c as unknown as { manual: boolean }).manual = true; return c; }, [L]);
  useLayoutEffect(() => { set({ camera: cam }); }, [cam, set]);
  const [level, setLevel] = useState(startLevel);
  const meas = useRef({ acc: 0, n: 0, good: 0 });

  const uni = useMemo(() => ({
    cDiscIn: { value: v3(COLORS.discInner) }, cDiscOut: { value: v3(COLORS.discOuter) }, cRing: { value: v3(COLORS.discRing) },
    cHalo: { value: v3(COLORS.halo) }, cCyan: { value: v3(COLORS.cyan) }, cIce: { value: v3(COLORS.ice) }, cBlue: { value: v3(COLORS.blue) },
    cViolet: { value: v3(COLORS.violet) }, cMagenta: { value: v3(COLORS.magenta) }, cPed: { value: v3(COLORS.pedestal) }, cAmber: { value: v3(COLORS.amber) },
    uAlert: { value: 0 }, uTime: { value: 0 }, uRot: { value: 0 }, uInner: { value: 0 }, uPx: { value: 1 }, uDots: { value: 1 }, uScale: { value: 1 },
  }), []);
  const back = useMemo(() => new THREE.ShaderMaterial({ vertexShader: quadVert, fragmentShader: backFrag, ...PM,
    uniforms: { ...uni, uRing: { value: 0 }, uArc: { value: 0.5 }, uPed: { value: 0.5 }, uRipple: { value: 0 }, uRipPh: { value: 0 }, uPulse: { value: 0 } } }), [uni]);
  const front = useMemo(() => new THREE.ShaderMaterial({ vertexShader: quadVert, fragmentShader: frontFrag, ...PM,
    uniforms: { ...uni, uWaveAmp: { value: 0.5 }, uWaveFreq: { value: 1 }, uWavePh: { value: 0 }, uBeam: { value: 0.5 }, uBeamPh: { value: 0 }, uCore: { value: 0.5 },
      uCyanBias: { value: 0.5 }, uLines: { value: 6 }, uW: { value: WAVES.map((w) => new THREE.Vector3(w.amp, w.k, w.speed)) }, uWPh: { value: WAVES.map((w) => w.phase) } } }), [uni]);
  const dotsM = useMemo(() => new THREE.ShaderMaterial({ vertexShader: dotsVert, fragmentShader: dotsFrag, ...PM, uniforms: uni }), [uni]);
  const linkM = useMemo(() => new THREE.ShaderMaterial({ vertexShader: linkVert, fragmentShader: linkFrag, ...PM, uniforms: uni }), [uni]);
  const streamM = useMemo(() => new THREE.ShaderMaterial({ vertexShader: streamVert, fragmentShader: dotsFrag, ...PM, uniforms: { ...uni, uStream: { value: 0 } } }), [uni]);
  const clouds = useMemo(() => buildClouds(QUALITY[level]), [level]);
  useEffect(() => () => { clouds.dots.dispose(); clouds.links?.dispose(); clouds.stream.dispose(); }, [clouds]);
  useEffect(() => () => { back.dispose(); front.dispose(); dotsM.dispose(); linkM.dispose(); streamM.dispose(); }, [back, front, dotsM, linkM, streamM]);
  useEffect(() => {
    setDpr(Math.min(window.devicePixelRatio || 1, QUALITY[level].dpr));
    front.uniforms.uLines.value = QUALITY[level].waveLines;
    driver.stats.quality = QUALITY[level].name;
  }, [level, setDpr, front, driver]);
  useEffect(() => {
    driver.stats.renderer = 'webgl';
    const vis = () => set({ frameloop: document.hidden ? 'never' : 'always' });
    document.addEventListener('visibilitychange', vis);
    return () => { document.removeEventListener('visibilitychange', vis); driver.stats.renderer = 'none'; };
  }, [driver, set]);

  useFrame((_, delta) => {
    const M = meas.current; M.acc += delta * 1000; M.n++;
    if (M.acc > 1500) {   // adaptive quality from the average frame time
      const avg = M.acc / M.n; driver.stats.frameMs = +avg.toFixed(1); driver.stats.fps = +(1000 / avg).toFixed(1);
      if (avg > 21 && level < QUALITY.length - 1) { setLevel(level + 1); M.good = 0; }
      else if (avg < 13.5 && level > startLevel) { if (++M.good >= 4) { setLevel(level - 1); M.good = 0; } }
      else M.good = 0;
      M.acc = 0; M.n = 0;
    }
    const f = driver.step(delta), p = f.p;
    uni.uTime.value = f.time; uni.uRot.value = f.rot; uni.uInner.value = f.innerRot; uni.uAlert.value = p.alert;
    uni.uDots.value = p.dots; uni.uScale.value = 1 + f.breathe + f.aLow * p.voice * 0.03;
    uni.uPx.value = gl.getPixelRatio() * (size.height / (L.top - L.bottom)) / 115;
    const b = back.uniforms;
    b.uRing.value = f.ringPhase; b.uArc.value = f.arcGlow; b.uPed.value = f.pedestal; b.uRipple.value = f.mic * p.mic; b.uRipPh.value = f.ripplePhase; b.uPulse.value = f.pulse;
    const fr = front.uniforms;
    fr.uWaveAmp.value = f.waveAmp; fr.uWaveFreq.value = f.waveFreq; fr.uWavePh.value = f.wavePhase; fr.uBeam.value = f.beam; fr.uBeamPh.value = f.beamPhase;
    fr.uCore.value = f.core; fr.uCyanBias.value = p.cyanBias;
    streamM.uniforms.uStream.value = p.stream;
  });

  const w = L.right - L.left, h = L.top - L.bottom, cx = (L.right + L.left) / 2, cy = (L.top + L.bottom) / 2;
  return (
    <>
      <mesh material={back} position={[cx, cy, 0]} renderOrder={0}><planeGeometry args={[w, h]} /></mesh>
      {clouds.links ? <lineSegments geometry={clouds.links} material={linkM} renderOrder={1} frustumCulled={false} /> : null}
      <points geometry={clouds.dots} material={dotsM} renderOrder={2} frustumCulled={false} />
      <points geometry={clouds.stream} material={streamM} renderOrder={3} frustumCulled={false} />
      <mesh material={front} position={[cx, cy, 0]} renderOrder={4}><planeGeometry args={[w, h]} /></mesh>
    </>
  );
}

export default function CoreGL({ driver, lite, onReady, onLost }: { driver: CoreDriver; lite: boolean; onReady: () => void; onLost: () => void }) {
  const start = lite ? 2 : 0;
  return (
    <Canvas
      className="core-gl"
      dpr={Math.min(window.devicePixelRatio || 1, QUALITY[start].dpr)}
      gl={{ alpha: true, antialias: false, premultipliedAlpha: true, powerPreference: 'default' }}
      onCreated={({ gl }) => {
        gl.setClearColor(0x000000, 0);
        gl.domElement.addEventListener('webglcontextlost', (e) => { e.preventDefault(); onLost(); });
        requestAnimationFrame(() => requestAnimationFrame(onReady));
      }}
      aria-hidden="true"
    >
      <Scene driver={driver} startLevel={start} />
    </Canvas>
  );
}
