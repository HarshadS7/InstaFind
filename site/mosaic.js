// The pearly tiles behind the page: a plain WebGL version of the HoloMosaic React component in its light
// mode, with its settings fixed. Light follows the pointer, and a click flips the tiles outwards. It draws
// one still frame with reduced motion, and leaves the plain background without WebGL 2.
(() => {
  const canvas = document.querySelector(".mosaic");
  const gl = canvas.getContext("webgl2", { antialias: false, depth: false });
  if (!gl) return;

  const MAX_WAVES = 4;
  const WAVE_SECONDS = 4;
  const INTRO_SECONDS = 2.4;
  const TILE_PX = 64;
  const MAX_DPR = 1; // with FRAME_MS, keeps integrated graphics cool
  const FRAME_MS = 1000 / 30;
  const EYE = 1.15;
  const SPEED = 0.5;

  const VERTEX = `#version 300 es
void main() {
  gl_Position = vec4(vec2((gl_VertexID << 1) & 2, gl_VertexID & 2) * 2.0 - 1.0, 0.0, 1.0);
}`;

  const FRAGMENT = `#version 300 es
precision highp float;
uniform vec2 uRes;
uniform float uPixel;
uniform float uTime;
uniform float uClock;
uniform float uIntro;
uniform vec2 uLight;
uniform vec3 uHover;
uniform vec4 uWaves[${MAX_WAVES}];
out vec4 outColor;

const float HALF = 0.46;
const float ROUND = 0.069;
const float BEVEL = 0.35;
const float SCATTER = 0.3;
const float TILT = 0.35;
const float RIPPLE = 0.6;
const float BANDS = 1.3;
const float SOFT = 0.12;
const float INTENSITY = 1.25;
const float SATURATION = 1.0;
const float SHEEN = 0.8;
const float HOVER_RADIUS = 0.25;
const float EYE = ${EYE};
const vec3 COLOR = vec3(0.965, 0.975, 1.0);
const vec3 METAL = vec3(0.86, 0.90, 1.0);
const vec3 PEARL = vec3(0.62, 0.74, 1.0); // cools the rainbow down
const float DENSITY = 0.78; // how strongly the colours cover the white

float h21(vec2 p) {
  vec3 q = fract(p.xyx * vec3(0.1031, 0.1030, 0.0973));
  q += dot(q, q.yzx + 33.33);
  return fract((q.x + q.y) * q.z);
}

float h31(vec3 p) {
  p = fract(p * vec3(0.1031, 0.1030, 0.0973));
  p += dot(p, p.yxz + 33.33);
  return fract((p.x + p.y) * p.z);
}

float noise(vec3 p) {
  vec3 i = floor(p);
  vec3 f = fract(p);
  f = f * f * (3.0 - 2.0 * f);
  return mix(
    mix(mix(h31(i), h31(i + vec3(1, 0, 0)), f.x), mix(h31(i + vec3(0, 1, 0)), h31(i + vec3(1, 1, 0)), f.x), f.y),
    mix(mix(h31(i + vec3(0, 0, 1)), h31(i + vec3(1, 0, 1)), f.x), mix(h31(i + vec3(0, 1, 1)), h31(i + vec3(1, 1, 1)), f.x), f.y),
    f.z
  );
}

vec3 bump(vec3 x, vec3 yo) {
  return clamp(1.0 - x * x - yo, 0.0, 1.0);
}

vec3 spectral(float w) {
  float x = clamp((w - 400.0) / 300.0, 0.0, 1.0);
  return bump(vec3(3.54585104, 2.93225262, 2.41593945) * (x - vec3(0.69549072, 0.49228336, 0.27699880)), vec3(0.02312639, 0.15225084, 0.52607955))
    + bump(vec3(3.90307140, 3.21182957, 3.96587128) * (x - vec3(0.11748627, 0.86755042, 0.66077860)), vec3(0.84897130, 0.88445281, 0.73949448));
}

vec3 band(float lam) {
  float window = smoothstep(380.0, 425.0, lam) * (1.0 - smoothstep(680.0, 780.0, lam));
  return window <= 0.0 ? vec3(0.0) : spectral(mix(400.0, 700.0, clamp((lam - 380.0) / 400.0, 0.0, 1.0))) * window;
}

float boxDist(vec2 p, out vec2 grad) {
  vec2 q = abs(p) - HALF + ROUND;
  vec2 m = max(q, 0.0);
  float outside = length(m);
  vec2 sg = vec2(p.x < 0.0 ? -1.0 : 1.0, p.y < 0.0 ? -1.0 : 1.0);
  grad = outside > 0.0 ? sg * m / outside : sg * (q.x > q.y ? vec2(1.0, 0.0) : vec2(0.0, 1.0));
  return outside + min(max(q.x, q.y), 0.0) - ROUND;
}

void main() {
  vec2 frag = gl_FragCoord.xy;
  float tile = ${TILE_PX.toFixed(1)} * uPixel;
  vec2 c = frag - 0.5 * uRes;
  vec2 s = c / uRes.y;
  vec2 g = c / tile;
  vec2 id = floor(g);
  vec2 f = g - id - 0.5;
  vec2 cell = (id + 0.5) * tile / uRes.y;
  float h1 = h21(id);
  float h2 = h21(id + 19.7);
  float h3 = h21(id + 41.3);

  // Tiles turn over as the intro and each click's wave reach them.
  float k = clamp((uIntro - length(cell) * 0.85 - h1 * 0.22) / 0.75, 0.0, 1.0);
  float presence = uIntro >= ${INTRO_SECONDS} ? 1.0 : k * k * k * (k * (k * 6.0 - 15.0) + 10.0);
  float flip = (1.0 - presence) * 1.5707963;
  for (int i = 0; i < ${MAX_WAVES}; i++) {
    vec4 w = uWaves[i];
    if (w.w <= 0.0) continue;
    float turned = clamp(((uClock - w.z) * 0.95 - length(cell - w.xy)) / 0.2, 0.0, 1.0);
    flip += turned * turned * (3.0 - 2.0 * turned) * 3.1415927;
  }
  float ca = cos(flip);
  float sa = sin(flip);
  float squash = max(abs(ca), 0.02);
  vec2 grad;
  float d = boxDist(vec2(f.x / squash, f.y), grad);
  float aa = 1.2 / tile;
  aa = mix(aa, aa / squash, abs(grad.x));
  float alpha = (1.0 - smoothstep(-aa, aa, d)) * smoothstep(0.02, 0.08, abs(ca));
  if (alpha <= 0.002) {
    outColor = vec4(0.0);
    return;
  }

  // The tile's surface: a random tilt, a bevelled edge, and a dent under the pointer.
  float edge = smoothstep(-0.02 - 0.07 * BEVEL, 0.0, d) * BEVEL;
  float inner = smoothstep(0.0, -0.09, d);
  vec3 n = normalize(vec3((vec2(h2, h3) - 0.5) * (0.5 * TILT) + grad * edge * 0.55, 1.0));
  vec3 N = vec3(n.x * ca + n.z * sa, n.y, abs(n.z * ca - n.x * sa));
  vec2 hv = cell - uHover.xy;
  float hw = exp(-dot(hv, hv) / (HOVER_RADIUS * HOVER_RADIUS)) * uHover.z;
  N = normalize(N + vec3(-hv / HOVER_RADIUS * hw * 1.3, 0.0));

  // Diffraction: colour depends on the angle between the light and the grooves of each tile.
  float flow = noise(vec3(s * 1.4, uTime * 0.05));
  vec2 rc = vec2(0.15 + 0.22 * sin(uTime * 0.07), -0.05 + 0.16 * cos(uTime * 0.053));
  float rings = sin(length(s - rc) * 26.0 - uTime * 1.2) * 0.5 + 0.5;
  float phi = 6.2831853 * mix(flow, h1, SCATTER) + RIPPLE * 0.9 * rings;
  vec3 T = vec3(cos(phi), sin(phi), 0.0);
  T = normalize(T - dot(T, N) * N);
  vec3 V = normalize(vec3(-s, EYE));
  vec3 L = normalize(vec3(uLight, 1.0));
  vec3 sh = vec3(0.0);
  for (int i = 0; i < 3; i++) {
    float a = float(i) * 2.39996 + 0.7;
    vec3 Li = normalize(vec3(uLight + vec2(cos(a), sin(a)) * sqrt((float(i) + 0.5) / 3.0) * SOFT, 1.0));
    float x = abs(dot(Li + V, T)) * 1450.0 * BANDS;
    sh += band(x) + 0.6 * band(x * 0.5);
  }
  sh *= presence * (0.62 + 0.38 * inner) / 3.0;
  sh = mix(vec3(dot(sh, vec3(0.2126, 0.7152, 0.0722))), sh, SATURATION);

  vec3 H = normalize(L + V);
  float ndh = max(dot(N, H), 0.0);
  float pool = pow(max(1.0 - length(s - uLight * EYE) * 2.1, 0.0), 2.5) * SHEEN;

  float top = max(max(sh.r, sh.g), sh.b);
  float chroma = (top - min(min(sh.r, sh.g), sh.b)) / max(top, 1e-3);
  vec3 hue = sh / max(top, 1e-3);
  hue = clamp(mix(vec3(dot(hue, vec3(0.2126, 0.7152, 0.0722))), hue, 1.35), 0.0, 1.0);
  hue = mix(METAL, mix(PEARL, hue, 0.45), smoothstep(0.08, 0.45, chroma));
  vec3 col = COLOR * (1.0 - 0.035 * (1.0 - pow(ndh, 34.0)) - 0.12 * edge) + METAL * 0.08 * pow(ndh, 700.0);
  hue = 1.0 - 0.7 * (1.0 - hue);
  col = mix(col, hue, DENSITY * smoothstep(0.0, 0.85, top * INTENSITY));
  col = mix(col, vec3(1.0), 0.35 * pool);
  col -= 0.04 * sa * sa;
  outColor = vec4(clamp(col, 0.0, 1.0) * alpha, alpha);
}`;

  const program = gl.createProgram();
  for (const [type, source] of [[gl.VERTEX_SHADER, VERTEX], [gl.FRAGMENT_SHADER, FRAGMENT]]) {
    const shader = gl.createShader(type);
    gl.shaderSource(shader, source);
    gl.compileShader(shader);
    gl.attachShader(program, shader);
  }
  gl.linkProgram(program);
  if (!gl.getProgramParameter(program, gl.LINK_STATUS)) {
    console.error(gl.getProgramInfoLog(program));
    return;
  }
  gl.useProgram(program);
  const uniform = Object.fromEntries(
    ["uRes", "uPixel", "uTime", "uClock", "uIntro", "uLight", "uHover", "uWaves"].map((name) => [name, gl.getUniformLocation(program, name)]),
  );

  const still = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const light = { x: 0, y: 0, vx: 0, vy: 0 };
  const hover = { x: 0, y: 0, vx: 0, vy: 0, presence: 0 };
  let width = 1;
  let height = 1;
  let ratio = 1;
  let time = 17;
  let clock = still ? INTRO_SECONDS : 0;
  let pointer = null;
  let waves = [];
  let frameId = 0;
  let last = 0;

  // Screen position to shader space: the centre is 0 and the height is 1.
  const locate = (event) => {
    const rect = canvas.getBoundingClientRect();
    const x = event.clientX - rect.left;
    const y = event.clientY - rect.top;
    const inside = x >= 0 && y >= 0 && x <= rect.width && y <= rect.height;
    return inside ? { x: (x - width / 2) / height, y: (height / 2 - y) / height } : null;
  };
  const wander = () => ({
    x: 0.46 * (width / height) * Math.cos(time * 0.29 + 0.4),
    y: 0.36 * Math.sin(time * 0.41 + 1.1),
  });
  const spring = (body, target, stiffness, damping, dt) => {
    for (const [axis, speed] of [["x", "vx"], ["y", "vy"]]) {
      body[speed] += (stiffness * (target[axis] - body[axis]) - damping * body[speed]) * dt;
      body[axis] += body[speed] * dt;
    }
  };

  const draw = () => {
    const waveData = new Float32Array(MAX_WAVES * 4);
    waves.forEach((wave, i) => waveData.set([wave.x, wave.y, wave.start, 1], i * 4));
    gl.uniform2f(uniform.uRes, canvas.width, canvas.height);
    gl.uniform1f(uniform.uPixel, ratio);
    gl.uniform1f(uniform.uTime, time);
    gl.uniform1f(uniform.uClock, clock);
    gl.uniform1f(uniform.uIntro, clock);
    gl.uniform2f(uniform.uLight, light.x / EYE, light.y / EYE);
    gl.uniform3f(uniform.uHover, hover.x, hover.y, hover.presence * 0.8);
    gl.uniform4fv(uniform.uWaves, waveData);
    gl.drawArrays(gl.TRIANGLES, 0, 3);
  };

  const frame = (now) => {
    frameId = requestAnimationFrame(frame);
    if (now - last < FRAME_MS - 4) return;
    const dt = Math.min(0.05, (now - last) / 1000);
    last = now;
    clock += dt;
    time += dt * SPEED;
    waves = waves.filter((wave) => clock - wave.start < WAVE_SECONDS);
    spring(light, pointer ?? wander(), pointer ? 38 : 8, pointer ? 11 : 6, dt);
    if (pointer) spring(hover, pointer, 90, 18, dt);
    hover.presence += ((pointer ? 1 : 0) - hover.presence) * (1 - Math.exp(-dt / 0.4));
    draw();
  };

  Object.assign(light, wander());
  new ResizeObserver(() => {
    width = canvas.clientWidth;
    height = canvas.clientHeight;
    ratio = Math.min(devicePixelRatio, MAX_DPR);
    canvas.width = Math.round(width * ratio);
    canvas.height = Math.round(height * ratio);
    gl.viewport(0, 0, canvas.width, canvas.height);
    draw();
  }).observe(canvas);
  if (still) return;
  canvas.addEventListener("webglcontextlost", () => cancelAnimationFrame(frameId));
  frameId = requestAnimationFrame(frame);

  addEventListener("pointermove", (event) => {
    const spot = locate(event);
    if (spot && !pointer) Object.assign(hover, spot, { vx: 0, vy: 0 });
    pointer = spot;
  }, { passive: true });
  document.documentElement.addEventListener("pointerleave", () => (pointer = null));
  addEventListener("pointerdown", (event) => {
    const spot = locate(event);
    if (!spot || event.button !== 0 || event.target.closest("a, button")) return;
    waves = [...waves, { ...spot, start: clock }].slice(-MAX_WAVES);
  });
})();
