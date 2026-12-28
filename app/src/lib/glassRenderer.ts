// Draws a rigid pane of glass with WebGL: it blurs and tints the picture behind it, and its
// rounded edge bends that picture, splits its colours a little and catches the light. It draws
// only when asked, so it costs nothing while the window is still.
import type { Appearance } from "./appearance";
import { parseHex, type Rgb } from "./color";

export interface Backdrop {
  /** BGRX bytes, top row first. */
  pixels: Uint8Array;
  width: number;
  height: number;
}

export const MOST_BLUR = 48; // radius in CSS pixels at full frost

const VERTEX = `#version 300 es
const vec2 corners[3] = vec2[3](vec2(-1.0, -1.0), vec2(3.0, -1.0), vec2(-1.0, 3.0));
void main() {
  gl_Position = vec4(corners[gl_VertexID], 0.0, 1.0);
}`;

const FRAGMENT = `#version 300 es
precision highp float;
uniform sampler2D uBackdrop;
uniform vec2 uSize;    // of the window, in device pixels like everything below
uniform vec2 uOffset;  // of the window inside the backdrop
uniform float uRadius;
uniform float uBevel;
uniform float uBlur;
uniform vec4 uTint;    // colour and strength
uniform vec4 uGuard;   // the plain glass the text is made for, and how much to hold on to it
uniform float uVividness;
uniform float uBend;
uniform float uRainbow;
uniform float uShine;
out vec4 fragColor;

const float IOR = 1.5;
const float DISPERSION = 0.1;
const float GUARD = 1.8;  // pull towards the plain glass at full text protection
const float THICKNESS = 1.6;  // of the pane below the bevel, in bevel widths
const vec2 LIGHT = normalize(vec2(-0.42, -0.55));  // from the top left
const int TAPS = 64;
const vec3 LUMA = vec3(0.2126, 0.7152, 0.0722);

vec3 backdrop(vec2 p, float blur) {
  vec2 texel = 1.0 / vec2(textureSize(uBackdrop, 0));
  p += uOffset;
  if (blur < 0.5) return textureLod(uBackdrop, p * texel, 0.0).bgr;
  // A spiral of samples, each already averaged over about the gap to the next one.
  float level = log2(max(blur * 0.25, 1.0));
  vec3 sum = vec3(0.0);
  float total = 0.0;
  for (int i = 0; i < TAPS; i++) {
    float r = sqrt((float(i) + 0.5) / float(TAPS));
    float angle = float(i) * 2.399963;
    float weight = exp(-2.0 * r * r);
    sum += textureLod(uBackdrop, (p + vec2(cos(angle), sin(angle)) * r * blur) * texel, level).bgr * weight;
    total += weight;
  }
  return sum / total;
}

// Where a ray falling straight down on the glass lands behind it.
vec2 landing(vec2 p, vec3 normal, float ior) {
  vec3 ray = refract(vec3(0.0, 0.0, -1.0), normal, 1.0 / ior);
  return p + ray.xy / -ray.z * uBevel * uBend * (normal.z + THICKNESS);
}

void main() {
  vec2 p = vec2(gl_FragCoord.x, uSize.y - gl_FragCoord.y);
  vec2 fromCenter = p - uSize * 0.5;
  vec2 q = abs(fromCenter) - (uSize * 0.5 - uRadius);
  float inset = uRadius - length(max(q, 0.0)) - min(max(q.x, q.y), 0.0);
  float cover = clamp(inset + 0.5, 0.0, 1.0);
  if (cover <= 0.0) {
    fragColor = vec4(0.0);
    return;
  }

  // The bevel is a quarter circle: upright at the rim, flat where it meets the pane.
  float depth = clamp(inset / max(uBevel, 0.001), 0.0, 1.0);
  vec2 corner = max(q, 0.0);
  vec2 outward = sign(fromCenter) *
    (corner == vec2(0.0) ? (q.x > q.y ? vec2(1.0, 0.0) : vec2(0.0, 1.0)) : normalize(corner));
  float lean = 1.0 - depth;
  vec3 normal = vec3(outward * lean, sqrt(1.0 - lean * lean));

  float settled = smoothstep(0.0, 0.9, depth);  // 0 at the rim, 1 on the flat pane
  float blur = uBlur * mix(0.15, 1.0, settled);
  vec3 color;
  if (depth < 1.0 && uRainbow > 0.0) {
    float spread = DISPERSION * uRainbow;
    color = vec3(
      backdrop(landing(p, normal, IOR - spread), blur).r,
      backdrop(landing(p, normal, IOR), blur).g,
      backdrop(landing(p, normal, IOR + spread), blur).b
    );
  } else {
    color = backdrop(landing(p, normal, IOR), blur);
  }
  color = clamp(mix(vec3(dot(color, LUMA)), color, uVividness), 0.0, 1.0);
  color = mix(color, uTint.rgb, uTint.a * mix(0.35, 1.0, settled));
  // The further from the plain glass, so the closer to the text, the more it is pulled back.
  float clash = abs(dot(color, LUMA) - dot(uGuard.rgb, LUMA));
  color = mix(uGuard.rgb, color, 1.0 / (1.0 + GUARD * uGuard.a * clash * settled));

  float grazing = 1.0 - normal.z;
  float facing = dot(outward, LIGHT);
  color *= 1.0 - 0.3 * grazing * max(-facing, 0.0);
  float rim = pow(grazing, 3.0) * (0.25 + 0.75 * abs(facing));
  color = mix(color, vec3(1.0), clamp(rim * uShine, 0.0, 1.0));
  fragColor = vec4(color * cover, cover);
}`;

type Uniform =
  | "uSize" | "uOffset" | "uRadius" | "uBevel" | "uBlur" | "uTint" | "uGuard"
  | "uVividness" | "uBend" | "uRainbow" | "uShine";

export class GlassRenderer {
  private readonly program: WebGLProgram;

  private constructor(
    private readonly canvas: HTMLCanvasElement,
    private readonly gl: WebGL2RenderingContext,
  ) {
    this.program = gl.createProgram();
    for (const [type, source] of [
      [gl.VERTEX_SHADER, VERTEX],
      [gl.FRAGMENT_SHADER, FRAGMENT],
    ] as const) {
      const shader = gl.createShader(type)!;
      gl.shaderSource(shader, source);
      gl.compileShader(shader);
      gl.attachShader(this.program, shader);
    }
    gl.linkProgram(this.program);
    if (!gl.getProgramParameter(this.program, gl.LINK_STATUS)) {
      console.error("glass shader:", gl.getProgramInfoLog(this.program));
    }
    gl.useProgram(this.program);

    gl.bindTexture(gl.TEXTURE_2D, gl.createTexture());
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
  }

  /** Null where WebGL is not available. */
  static create(canvas: HTMLCanvasElement): GlassRenderer | null {
    const gl = canvas.getContext("webgl2", { antialias: false, depth: false });
    return gl && new GlassRenderer(canvas, gl);
  }

  setBackdrop({ pixels, width, height }: Backdrop): void {
    const { gl } = this;
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, width, height, 0, gl.RGBA, gl.UNSIGNED_BYTE, pixels);
    gl.generateMipmap(gl.TEXTURE_2D);
  }

  /**
   * Draw for a window whose top left corner is at `x`, `y` in the backdrop. `plain` is the glass
   * that suits the text; it is also the tint when the user chose no colour.
   */
  draw(x: number, y: number, look: Appearance, plain: Rgb): void {
    const { gl, canvas } = this;
    const scale = window.devicePixelRatio;
    const width = Math.round(window.innerWidth * scale);
    const height = Math.round(window.innerHeight * scale);
    if (canvas.width !== width || canvas.height !== height) {
      canvas.width = width;
      canvas.height = height;
      gl.viewport(0, 0, width, height);
    }
    this.set("uSize", width, height);
    this.set("uOffset", x, y);
    this.set("uRadius", look.corners * scale);
    this.set("uBevel", look.edge * scale);
    this.set("uBlur", (look.frost / 100) * MOST_BLUR * scale);
    this.set("uTint", ...(look.color ? parseHex(look.color) : plain), look.tint / 100);
    this.set("uGuard", ...plain, look.guard / 100);
    this.set("uVividness", look.vividness / 100);
    this.set("uBend", look.bend / 100);
    this.set("uRainbow", look.rainbow / 100);
    this.set("uShine", look.shine / 100);
    gl.drawArrays(gl.TRIANGLES, 0, 3);
  }

  private set(name: Uniform, ...values: number[]): void {
    const { gl } = this;
    const place = gl.getUniformLocation(this.program, name);
    if (values.length === 1) gl.uniform1fv(place, values);
    else if (values.length === 2) gl.uniform2fv(place, values);
    else gl.uniform4fv(place, values);
  }
}
