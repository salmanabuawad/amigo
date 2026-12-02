// Amigo's orb: a plain-WebGL port of the Orb from ElevenLabs UI (https://github.com/elevenlabs/ui, MIT licence,
// Copyright (c) ElevenLabs). Same shader and state behaviour, without React or Three.js; the noise texture is served
// from this site (/static/perlin-noise.png), so the page makes no request to ElevenLabs.
//
//   const orb = createOrb({ colors: ['#1B4A78', '#9CC3E8'] });   // returns a <div class="orb"> (or null without WebGL)
//   orb.setState(null | 'listening' | 'thinking' | 'talking'); orb.setInput(0..1); orb.destroy();

const VERT = `#version 300 es
in vec2 aPos;
out vec2 vUv;
void main() { vUv = aPos * 0.5 + 0.5; gl_Position = vec4(aPos, 0.0, 1.0); }`;

const FRAG = `#version 300 es
precision highp float;
uniform float uTime, uAnimation, uInputVolume, uOutputVolume, uOpacity;
uniform float uOffsets[7];
uniform vec3 uColor1, uColor2;
uniform sampler2D uPerlinTexture;
in vec2 vUv;
out vec4 fragColor;
const float PI = 3.14159265358979323846;

bool drawOval(vec2 polarUv, vec2 polarCenter, float a, float b, bool reverseGradient, float softness, out vec4 color) {
  vec2 p = polarUv - polarCenter;
  float oval = (p.x * p.x) / (a * a) + (p.y * p.y) / (b * b);
  float edge = smoothstep(1.0, 1.0 - softness, oval);
  if (edge > 0.0) {
    float gradient = reverseGradient ? (1.0 - (p.x / a + 1.0) / 2.0) : ((p.x / a + 1.0) / 2.0);
    gradient = mix(0.5, gradient, 0.1);
    color = vec4(vec3(gradient), 0.85 * edge);
    return true;
  }
  color = vec4(0.0);
  return false;
}
vec3 colorRamp(float g, vec3 c1, vec3 c2, vec3 c3, vec3 c4) {
  if (g < 0.33) return mix(c1, c2, g * 3.0);
  if (g < 0.66) return mix(c2, c3, (g - 0.33) * 3.0);
  return mix(c3, c4, (g - 0.66) * 3.0);
}
vec2 hash2(vec2 p) { return fract(sin(vec2(dot(p, vec2(127.1, 311.7)), dot(p, vec2(269.5, 183.3)))) * 43758.5453); }
float noise2D(vec2 p) {
  vec2 i = floor(p); vec2 f = fract(p); vec2 u = f * f * (3.0 - 2.0 * f);
  float n = mix(mix(dot(hash2(i), f), dot(hash2(i + vec2(1.0, 0.0)), f - vec2(1.0, 0.0)), u.x),
                mix(dot(hash2(i + vec2(0.0, 1.0)), f - vec2(0.0, 1.0)), dot(hash2(i + vec2(1.0, 1.0)), f - vec2(1.0, 1.0)), u.x), u.y);
  return 0.5 + 0.5 * n;
}
float sharpRing(vec3 d, float time) {
  float n = mix(noise2D(vec2(d.x, time) * 5.0), noise2D(vec2(d.y, time) * 5.0), d.z);
  n = (n - 0.5) * 2.5;
  return 1.0 + n * 0.3 * 1.5;
}
float smoothRing(vec3 d, float time) {
  float n = mix(noise2D(vec2(d.x, time) * 6.0), noise2D(vec2(d.y, time) * 6.0), d.z);
  n = (n - 0.5) * 5.0;
  return 0.9 + n * 0.2;
}
float flow(vec3 d, float time) {
  return mix(texture(uPerlinTexture, vec2(time, d.x / 2.0)).r, texture(uPerlinTexture, vec2(time, d.y / 2.0)).r, d.z);
}
void main() {
  vec2 uv = vUv * 2.0 - 1.0;
  float radius = length(uv);
  if (radius > 1.0) { fragColor = vec4(0.0); return; }
  float edgeAA = 1.0 - smoothstep(0.985, 1.0, radius);
  float theta = atan(uv.y, uv.x);
  if (theta < 0.0) theta += 2.0 * PI;
  vec3 decomposed = vec3(theta / (2.0 * PI), mod(theta / (2.0 * PI) + 0.5, 1.0) + 1.0, abs(theta / PI - 1.0));
  float noise = flow(decomposed, radius * 0.03 - uAnimation * 0.2) - 0.5;
  theta += noise * mix(0.08, 0.25, uOutputVolume);
  vec4 color = vec4(1.0);
  float centers[7];
  for (int i = 0; i < 7; i++) centers[i] = float(i) * 0.5 * PI + 0.5 * sin(uTime / 20.0 + uOffsets[i]);
  vec4 ovalColor;
  for (int i = 0; i < 7; i++) {
    float nz = texture(uPerlinTexture, vec2(mod(centers[i] + uTime * 0.05, 1.0), 0.5)).r;
    float a = 0.5 + nz * 0.3;
    float b = nz * mix(3.5, 2.5, uInputVolume);
    float distTheta = min(abs(theta - centers[i]), min(abs(theta + 2.0 * PI - centers[i]), abs(theta - 2.0 * PI - centers[i])));
    if (drawOval(vec2(distTheta, radius), vec2(0.0), a, b, (i % 2 == 1), 0.6, ovalColor)) {
      color.rgb = mix(color.rgb, ovalColor.rgb, ovalColor.a);
      color.a = max(color.a, ovalColor.a);
    }
  }
  float r1 = sharpRing(decomposed, uTime * 0.1), r2 = smoothRing(decomposed, uTime * 0.1);
  float in1 = radius + uInputVolume * 0.2, in2 = radius + uInputVolume * 0.15;
  float a1 = (in2 >= r1) ? mix(0.2, 0.6, uInputVolume) : 0.0;
  float a2 = smoothstep(r2 - 0.05, r2 + 0.05, in1) * mix(0.15, 0.45, uInputVolume);
  float ring = max(a1, a2);
  color.rgb = 1.0 - (1.0 - color.rgb) * (1.0 - vec3(ring));
  color.rgb = colorRamp(color.r, vec3(0.0), uColor1, uColor2, vec3(1.0));
  color.a *= uOpacity * edgeAA;
  fragColor = vec4(color.rgb * color.a, color.a);
}`;

const hex = (c) => { const n = parseInt(c.replace('#', ''), 16); return [(n >> 16 & 255) / 255, (n >> 8 & 255) / 255, (n & 255) / 255]; };
const clamp01 = (n) => (Number.isFinite(n) ? Math.min(1, Math.max(0, n)) : 0);
let texImg = null;

export function createOrb({ colors = ['#CADCFC', '#A0B9D1'], cls = '' } = {}) {
  const box = document.createElement('div');
  box.className = `orb ${cls}`.trim();
  box.setAttribute('aria-hidden', 'true');
  const canvas = document.createElement('canvas');
  box.append(canvas);
  const gl = canvas.getContext('webgl2', { alpha: true, antialias: true, premultipliedAlpha: true });
  if (!gl) return null;

  const sh = (type, src) => { const s = gl.createShader(type); gl.shaderSource(s, src); gl.compileShader(s);
    if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(s)); return s; };
  const prog = gl.createProgram();
  try { gl.attachShader(prog, sh(gl.VERTEX_SHADER, VERT)); gl.attachShader(prog, sh(gl.FRAGMENT_SHADER, FRAG)); }
  catch (e) { console.warn('orb shader', e); return null; }
  gl.linkProgram(prog);
  if (!gl.getProgramParameter(prog, gl.LINK_STATUS)) { console.warn('orb link', gl.getProgramInfoLog(prog)); return null; }
  gl.useProgram(prog);
  const buf = gl.createBuffer();
  gl.bindBuffer(gl.ARRAY_BUFFER, buf);
  gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 1, -1, -1, 1, 1, 1]), gl.STATIC_DRAW);
  const loc = gl.getAttribLocation(prog, 'aPos');
  gl.enableVertexAttribArray(loc); gl.vertexAttribPointer(loc, 2, gl.FLOAT, false, 0, 0);
  const U = (n) => gl.getUniformLocation(prog, n);
  const u = { time: U('uTime'), anim: U('uAnimation'), inV: U('uInputVolume'), outV: U('uOutputVolume'), op: U('uOpacity'),
    offs: U('uOffsets'), c1: U('uColor1'), c2: U('uColor2'), tex: U('uPerlinTexture') };
  gl.uniform1fv(u.offs, Float32Array.from({ length: 7 }, () => Math.random() * Math.PI * 2));
  const [c1, c2] = colors.map(hex);
  gl.uniform3fv(u.c1, c1); gl.uniform3fv(u.c2, c2);
  gl.enable(gl.BLEND); gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA);

  const tex = gl.createTexture();
  gl.activeTexture(gl.TEXTURE0); gl.bindTexture(gl.TEXTURE_2D, tex);
  gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, 1, 1, 0, gl.RGBA, gl.UNSIGNED_BYTE, new Uint8Array([128, 128, 128, 255]));
  for (const [k, v] of [[gl.TEXTURE_WRAP_S, gl.REPEAT], [gl.TEXTURE_WRAP_T, gl.REPEAT], [gl.TEXTURE_MIN_FILTER, gl.LINEAR], [gl.TEXTURE_MAG_FILTER, gl.LINEAR]])
    gl.texParameteri(gl.TEXTURE_2D, k, v);
  gl.uniform1i(u.tex, 0);
  let ready = false;
  const upload = (img) => { gl.bindTexture(gl.TEXTURE_2D, tex); gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, img); ready = true; };
  if (!texImg) { texImg = new Image(); texImg.src = '/static/perlin-noise.png'; }
  if (texImg.complete && texImg.naturalWidth) upload(texImg); else texImg.addEventListener('load', () => upload(texImg), { once: true });

  let state = null, level = -1, levelAt = 0, time = 0, anim = 0.1, speed = 0.1, curIn = 0, curOut = 0, opacity = 0;
  let last = performance.now(), raf = 0, alive = true;
  const reduce = matchMedia('(prefers-reduced-motion: reduce)').matches;

  function size() {
    const dpr = Math.min(2, window.devicePixelRatio || 1);
    const w = Math.max(1, Math.round(canvas.clientWidth * dpr)), hgt = Math.max(1, Math.round(canvas.clientHeight * dpr));
    if (canvas.width !== w || canvas.height !== hgt) { canvas.width = w; canvas.height = hgt; gl.viewport(0, 0, w, hgt); }
  }
  function frame(now) {
    if (!alive) return;
    if (!box.isConnected) { if (now - last > 2000) { destroy(); return; } raf = requestAnimationFrame(frame); return; }
    const dt = Math.min(0.1, (now - last) / 1000) * (reduce ? 0.25 : 1); last = now;
    time += dt * 0.5;
    if (ready) opacity = Math.min(1, opacity + dt * 2);
    const t = time * 2;
    let tin = 0, tout = 0.3;
    if (state === 'listening') {
      tin = now - levelAt < 400 && level >= 0 ? clamp01(0.25 + level * 6) : clamp01(0.55 + Math.sin(t * 3.2) * 0.35);
      tout = 0.45;
    } else if (state === 'talking') {
      tin = clamp01(0.65 + Math.sin(t * 4.8) * 0.22); tout = clamp01(0.75 + Math.sin(t * 3.6) * 0.22);
    } else if (state === 'thinking') {
      tin = clamp01(0.38 + 0.07 * Math.sin(t * 0.7) + 0.05 * Math.sin(t * 2.1) * Math.sin(t * 0.37 + 1.2));
      tout = clamp01(0.48 + 0.12 * Math.sin(t * 1.05 + 0.6));
    }
    curIn += (tin - curIn) * 0.2; curOut += (tout - curOut) * 0.2;
    speed += (0.1 + (1 - Math.pow(curOut - 1, 2)) * 0.9 - speed) * 0.12;
    anim += dt * speed;
    size();
    gl.clearColor(0, 0, 0, 0); gl.clear(gl.COLOR_BUFFER_BIT);
    gl.uniform1f(u.time, time); gl.uniform1f(u.anim, anim); gl.uniform1f(u.inV, curIn); gl.uniform1f(u.outV, curOut);
    gl.uniform1f(u.op, opacity);
    gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
    raf = requestAnimationFrame(frame);
  }
  function destroy() { alive = false; cancelAnimationFrame(raf); gl.getExtension('WEBGL_lose_context')?.loseContext(); }
  canvas.addEventListener('webglcontextlost', (e) => e.preventDefault());
  raf = requestAnimationFrame(frame);

  box.orb = {
    setState(s) { state = s; },
    setInput(l) { level = l; levelAt = performance.now(); },
    destroy,
  };
  return box;
}
