import{j as g,r as e}from"./react-CBBv5lmN.js";import{C as q,u as H,a as h,b as J,c as K,R as N,U as i}from"./orb3d-C61gs7AJ.js";const Q="/static/perlin-noise.png";function te({colors:o=["#CADCFC","#A0B9D1"],colorsRef:t,resizeDebounce:M=100,seed:x,agentState:R=null,volumeMode:c="auto",manualInput:u,manualOutput:y,inputVolumeRef:b,outputVolumeRef:w,getInputVolume:C,getOutputVolume:E,inputLevelRef:I,className:f}){return g.jsx("div",{className:f??"relative h-full w-full",children:g.jsx(q,{resize:{debounce:M},gl:{alpha:!0,antialias:!0,premultipliedAlpha:!0},children:g.jsx(X,{colors:o,colorsRef:t,seed:x,agentState:R,volumeMode:c,manualInput:u,manualOutput:y,inputVolumeRef:b,outputVolumeRef:w,getInputVolume:C,getOutputVolume:E,inputLevelRef:I})})})}function X({colors:o,colorsRef:t,seed:M,agentState:x,volumeMode:R,manualInput:c,manualOutput:u,inputVolumeRef:y,outputVolumeRef:b,getInputVolume:w,getOutputVolume:C,inputLevelRef:E}){const{gl:I}=H(),f=e.useRef(null),U=e.useRef(o),O=e.useRef(new h(o[0])),S=e.useRef(new h(o[1])),k=e.useRef(.1),T=J(Q),A=e.useRef(x),z=e.useRef(R),W=e.useRef(c??0),G=e.useRef(u??0),j=e.useRef(0),D=e.useRef(0);e.useEffect(()=>{A.current=x},[x]),e.useEffect(()=>{z.current=R},[R]),e.useEffect(()=>{W.current=n(c??y?.current??w?.()??0)},[c,y,w]),e.useEffect(()=>{G.current=n(u??b?.current??C?.()??0)},[u,b,C]);const L=e.useMemo(()=>Y(M??Math.floor(Math.random()*2**32)),[M]),F=e.useMemo(()=>new Float32Array(Array.from({length:7},()=>L()*Math.PI*2)),[L]);e.useEffect(()=>{O.current=new h(o[0]),S.current=new h(o[1])},[o]),e.useEffect(()=>{const s=()=>{if(!f.current)return;const m=document.documentElement.classList.contains("dark");f.current.material.uniforms.uInverted.value=m?1:0};s();const a=new MutationObserver(s);return a.observe(document.documentElement,{attributes:!0,attributeFilter:["class"]}),()=>a.disconnect()},[]),K((s,a)=>{const m=f.current?.material;if(!m)return;const P=t?.current;P&&(P[0]&&O.current.set(P[0]),P[1]&&S.current.set(P[1]));const r=m.uniforms;r.uTime.value+=a*.5,r.uOpacity.value<1&&(r.uOpacity.value=Math.min(1,r.uOpacity.value+a*2));let d=0,v=.3;if(z.current==="manual")d=n(c??y?.current??w?.()??0),v=n(u??b?.current??C?.()??0);else{const l=r.uTime.value*2;if(A.current===null)d=0,v=.3;else if(A.current==="listening"){const p=E?.current;d=p&&p.level>=0&&performance.now()-p.at<400?n(.25+p.level*6):n(.55+Math.sin(l*3.2)*.35),v=.45}else if(A.current==="talking")d=n(.65+Math.sin(l*4.8)*.22),v=n(.75+Math.sin(l*3.6)*.22);else{const p=.38+.07*Math.sin(l*.7),B=.05*Math.sin(l*2.1)*Math.sin(l*.37+1.2);d=n(p+B),v=n(.48+.12*Math.sin(l*1.05+.6))}}j.current+=(d-j.current)*.2,D.current+=(v-D.current)*.2;const _=.1+(1-Math.pow(D.current-1,2))*.9;k.current+=(_-k.current)*.12,r.uAnimation.value+=a*k.current,r.uInputVolume.value=j.current,r.uOutputVolume.value=D.current,r.uColor1.value.lerp(O.current,.08),r.uColor2.value.lerp(S.current,.08)}),e.useEffect(()=>{const s=I.domElement,a=m=>{m.preventDefault(),setTimeout(()=>{I.forceContextRestore()},1)};return s.addEventListener("webglcontextlost",a,!1),()=>s.removeEventListener("webglcontextlost",a,!1)},[I]);const V=e.useMemo(()=>{T.wrapS=N,T.wrapT=N;const s=typeof document<"u"&&document.documentElement.classList.contains("dark");return{uColor1:new i(new h(U.current[0])),uColor2:new i(new h(U.current[1])),uOffsets:{value:F},uPerlinTexture:new i(T),uTime:new i(0),uAnimation:new i(.1),uInverted:new i(s?1:0),uInputVolume:new i(0),uOutputVolume:new i(0),uOpacity:new i(0)}},[T,F]);return g.jsxs("mesh",{ref:f,children:[g.jsx("circleGeometry",{args:[3.5,64]}),g.jsx("shaderMaterial",{uniforms:V,fragmentShader:$,vertexShader:Z,transparent:!0})]})}function Y(o){return function(){o|=0,o=o+2654435769|0;let t=o^o>>>16;return t=Math.imul(t,569420461),t=t^t>>>15,t=Math.imul(t,1935289751),((t=t^t>>>15)>>>0)/4294967296}}function n(o){return Number.isFinite(o)?Math.min(1,Math.max(0,o)):0}const Z=`
uniform float uTime;
uniform sampler2D uPerlinTexture;
varying vec2 vUv;

void main() {
  vUv = uv;
  gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
}
`,$=`
uniform float uTime;
uniform float uAnimation;
uniform float uInverted;
uniform float uOffsets[7];
uniform vec3 uColor1;
uniform vec3 uColor2;
uniform float uInputVolume;
uniform float uOutputVolume;
uniform float uOpacity;
uniform sampler2D uPerlinTexture;
varying vec2 vUv;

const float PI = 3.14159265358979323846;

// Draw a single oval with soft edges and calculate its gradient color
bool drawOval(vec2 polarUv, vec2 polarCenter, float a, float b, bool reverseGradient, float softness, out vec4 color) {
    vec2 p = polarUv - polarCenter;
    float oval = (p.x * p.x) / (a * a) + (p.y * p.y) / (b * b);

    float edge = smoothstep(1.0, 1.0 - softness, oval);

    if (edge > 0.0) {
        float gradient = reverseGradient ? (1.0 - (p.x / a + 1.0) / 2.0) : ((p.x / a + 1.0) / 2.0);
        // Flatten gradient toward middle value for more uniform appearance
        gradient = mix(0.5, gradient, 0.1);
        color = vec4(vec3(gradient), 0.85 * edge);
        return true;
    }
    return false;
}

// Map grayscale value to a 4-color ramp (color1, color2, color3, color4)
vec3 colorRamp(float grayscale, vec3 color1, vec3 color2, vec3 color3, vec3 color4) {
    if (grayscale < 0.33) {
        return mix(color1, color2, grayscale * 3.0);
    } else if (grayscale < 0.66) {
        return mix(color2, color3, (grayscale - 0.33) * 3.0);
    } else {
        return mix(color3, color4, (grayscale - 0.66) * 3.0);
    }
}

vec2 hash2(vec2 p) {
    return fract(sin(vec2(dot(p, vec2(127.1, 311.7)), dot(p, vec2(269.5, 183.3)))) * 43758.5453);
}

// 2D noise for the ring
float noise2D(vec2 p) {
    vec2 i = floor(p);
    vec2 f = fract(p);
    
    vec2 u = f * f * (3.0 - 2.0 * f);
    float n = mix(
        mix(dot(hash2(i + vec2(0.0, 0.0)), f - vec2(0.0, 0.0)),
            dot(hash2(i + vec2(1.0, 0.0)), f - vec2(1.0, 0.0)), u.x),
        mix(dot(hash2(i + vec2(0.0, 1.0)), f - vec2(0.0, 1.0)),
            dot(hash2(i + vec2(1.0, 1.0)), f - vec2(1.0, 1.0)), u.x),
        u.y
    );

    return 0.5 + 0.5 * n;
}

float sharpRing(vec3 decomposed, float time) {
    float ringStart = 1.0;
    float ringWidth = 0.3;
    float noiseScale = 5.0;

    float noise = mix(
        noise2D(vec2(decomposed.x, time) * noiseScale),
        noise2D(vec2(decomposed.y, time) * noiseScale),
        decomposed.z
    );

    noise = (noise - 0.5) * 2.5;

    return ringStart + noise * ringWidth * 1.5;
}

float smoothRing(vec3 decomposed, float time) {
    float ringStart = 0.9;
    float ringWidth = 0.2;
    float noiseScale = 6.0;

    float noise = mix(
        noise2D(vec2(decomposed.x, time) * noiseScale),
        noise2D(vec2(decomposed.y, time) * noiseScale),
        decomposed.z
    );

    noise = (noise - 0.5) * 5.0;

    return ringStart + noise * ringWidth;
}

float flow(vec3 decomposed, float time) {
    return mix(
        texture(uPerlinTexture, vec2(time, decomposed.x / 2.0)).r,
        texture(uPerlinTexture, vec2(time, decomposed.y / 2.0)).r,
        decomposed.z
    );
}

void main() {
    // Normalize vUv to be centered around (0.0, 0.0)
    vec2 uv = vUv * 2.0 - 1.0;

    // Convert uv to polar coordinates
    float radius = length(uv);
    float theta = atan(uv.y, uv.x);
    if (theta < 0.0) theta += 2.0 * PI; // Normalize theta to [0, 2*PI]

    // Decomposed angle is used for sampling noise textures without seams:
    // float noise = mix(sample(decomposed.x), sample(decomposed.y), decomposed.z);
    vec3 decomposed = vec3(
        // angle in the range [0, 1]
        theta / (2.0 * PI),
        // angle offset by 180 degrees in the range [1, 2]
        mod(theta / (2.0 * PI) + 0.5, 1.0) + 1.0,
        // mixing factor between two noises
        abs(theta / PI - 1.0)
    );

    // Add noise to the angle for a flow-like distortion (reduced for flatter look)
    float noise = flow(decomposed, radius * 0.03 - uAnimation * 0.2) - 0.5;
    theta += noise * mix(0.08, 0.25, uOutputVolume);

    // Initialize the base color to white
    vec4 color = vec4(1.0, 1.0, 1.0, 1.0);

    // Original parameters for the ovals in polar coordinates
    float originalCenters[7] = float[7](0.0, 0.5 * PI, 1.0 * PI, 1.5 * PI, 2.0 * PI, 2.5 * PI, 3.0 * PI);

    // Parameters for the animated centers in polar coordinates
    float centers[7];
    for (int i = 0; i < 7; i++) {
        centers[i] = originalCenters[i] + 0.5 * sin(uTime / 20.0 + uOffsets[i]);
    }

    float a, b;
    vec4 ovalColor;

    // Check if the pixel is inside any of the ovals
    for (int i = 0; i < 7; i++) {
        float noise = texture(uPerlinTexture, vec2(mod(centers[i] + uTime * 0.05, 1.0), 0.5)).r;
        a = 0.5 + noise * 0.3; // Increased for more coverage
        b = noise * mix(3.5, 2.5, uInputVolume); // Increased height for fuller appearance
        bool reverseGradient = (i % 2 == 1); // Reverse gradient for every second oval

        // Calculate the distance in polar coordinates
        float distTheta = min(
            abs(theta - centers[i]),
            min(
                abs(theta + 2.0 * PI - centers[i]),
                abs(theta - 2.0 * PI - centers[i])
            )
        );
        float distRadius = radius;

        float softness = 0.6; // Increased softness for flatter, less pronounced edges

        // Check if the pixel is inside the oval in polar coordinates
        if (drawOval(vec2(distTheta, distRadius), vec2(0.0, 0.0), a, b, reverseGradient, softness, ovalColor)) {
            // Blend the oval color with the existing color
            color.rgb = mix(color.rgb, ovalColor.rgb, ovalColor.a);
            color.a = max(color.a, ovalColor.a); // Max alpha
        }
    }
    
    // Calculate both noisy rings
    float ringRadius1 = sharpRing(decomposed, uTime * 0.1);
    float ringRadius2 = smoothRing(decomposed, uTime * 0.1);
    
    // Adjust rings based on input volume (reduced for flatter appearance)
    float inputRadius1 = radius + uInputVolume * 0.2;
    float inputRadius2 = radius + uInputVolume * 0.15;
    float opacity1 = mix(0.2, 0.6, uInputVolume);
    float opacity2 = mix(0.15, 0.45, uInputVolume);

    // Blend both rings
    float ringAlpha1 = (inputRadius2 >= ringRadius1) ? opacity1 : 0.0;
    float ringAlpha2 = smoothstep(ringRadius2 - 0.05, ringRadius2 + 0.05, inputRadius1) * opacity2;
    
    float totalRingAlpha = max(ringAlpha1, ringAlpha2);
    
    // Apply screen blend mode for combined rings
    vec3 ringColor = vec3(1.0); // White ring color
    color.rgb = 1.0 - (1.0 - color.rgb) * (1.0 - ringColor * totalRingAlpha);

    // Define colours to ramp against greyscale (could increase the amount of colours in the ramp)
    vec3 color1 = vec3(0.0, 0.0, 0.0); // Black
    vec3 color2 = uColor1; // Darker Color
    vec3 color3 = uColor2; // Lighter Color
    vec3 color4 = vec3(1.0, 1.0, 1.0); // White

    // Convert grayscale color to the color ramp
    float luminance = mix(color.r, 1.0 - color.r, uInverted);
    color.rgb = colorRamp(luminance, color1, color2, color3, color4); // Apply the color ramp

    // Apply fade-in opacity
    color.a *= uOpacity;

    gl_FragColor = color;
}
`;export{te as Orb};
