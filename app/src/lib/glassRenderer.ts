// Draws the rounded edge of a rigid pane of glass with WebGL: it bends the picture behind it,
// splits its colours a little and catches the light. The middle stays clear for the frosted
// window below. It draws only when asked, so it costs nothing while the window is still.

export interface Backdrop {
  /** BGRX bytes, top row first. */
  pixels: Uint8Array;
  width: number;
  height: number;
}

const BEVEL = 24; // width of the bent edge in CSS pixels; must stay below the corner radius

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
out vec4 fragColor;

const float IOR = 1.5;
const float DISPERSION = 0.035;
const float THICKNESS = 1.6;  // of the pane below the bevel, in bevel widths
const vec2 LIGHT = normalize(vec2(-0.42, -0.55));  // from the top left

vec3 backdrop(vec2 p, float blur) {
  return textureLod(uBackdrop, (uOffset + p) / vec2(textureSize(uBackdrop, 0)), blur).bgr;
}

// Where a ray falling straight down on the glass lands behind it.
vec2 landing(vec2 p, vec3 normal, float ior) {
  vec3 ray = refract(vec3(0.0, 0.0, -1.0), normal, 1.0 / ior);
  return p + ray.xy / -ray.z * uBevel * (normal.z + THICKNESS);
}

void main() {
  vec2 p = vec2(gl_FragCoord.x, uSize.y - gl_FragCoord.y);
  vec2 fromCenter = p - uSize * 0.5;
  vec2 q = abs(fromCenter) - (uSize * 0.5 - uRadius);
  float inset = uRadius - length(max(q, 0.0)) - min(max(q.x, q.y), 0.0);
  float depth = clamp(inset / uBevel, 0.0, 1.0);
  if (inset <= -0.5 || depth >= 1.0) {
    fragColor = vec4(0.0);
    return;
  }

  // The bevel is a quarter circle: upright at the rim, flat where it meets the pane.
  vec2 corner = max(q, 0.0);
  vec2 outward = sign(fromCenter) *
    (corner == vec2(0.0) ? (q.x > q.y ? vec2(1.0, 0.0) : vec2(0.0, 1.0)) : normalize(corner));
  float lean = 1.0 - depth;
  vec3 normal = vec3(outward * lean, sqrt(1.0 - lean * lean));

  float blur = 1.0 + 4.0 * smoothstep(0.1, 0.8, depth);
  vec3 color = vec3(
    backdrop(landing(p, normal, IOR - DISPERSION), blur).r,
    backdrop(landing(p, normal, IOR), blur).g,
    backdrop(landing(p, normal, IOR + DISPERSION), blur).b
  );

  float grazing = 1.0 - normal.z;
  float fresnel = 0.04 + 0.96 * pow(grazing, 5.0);
  color = mix(color, backdrop(p, 6.0), fresnel * 0.5);
  color *= 1.0 - 0.3 * grazing * max(-dot(outward, LIGHT), 0.0);
  float rim = pow(grazing, 3.0) * (0.25 + 0.75 * abs(dot(outward, LIGHT)));
  color = mix(color, vec3(1.0), rim);

  float alpha = clamp(inset + 0.5, 0.0, 1.0) * (1.0 - smoothstep(0.0, 0.9, depth));
  fragColor = vec4(color * alpha, alpha);
}`;

export class GlassRenderer {
  private readonly uniforms: Record<string, WebGLUniformLocation | null> = {};
  private hasBackdrop = false;

  private constructor(
    private readonly canvas: HTMLCanvasElement,
    private readonly gl: WebGL2RenderingContext,
  ) {
    const program = gl.createProgram();
    for (const [type, source] of [
      [gl.VERTEX_SHADER, VERTEX],
      [gl.FRAGMENT_SHADER, FRAGMENT],
    ] as const) {
      const shader = gl.createShader(type)!;
      gl.shaderSource(shader, source);
      gl.compileShader(shader);
      gl.attachShader(program, shader);
    }
    gl.linkProgram(program);
    if (!gl.getProgramParameter(program, gl.LINK_STATUS)) {
      console.error("glass shader:", gl.getProgramInfoLog(program));
    }
    gl.useProgram(program);
    for (const name of ["uSize", "uOffset", "uRadius", "uBevel"]) {
      this.uniforms[name] = gl.getUniformLocation(program, name);
    }

    gl.bindTexture(gl.TEXTURE_2D, gl.createTexture());
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
  }

  /** Null where WebGL is not available; the window is then plain frosted glass. */
  static create(canvas: HTMLCanvasElement): GlassRenderer | null {
    const gl = canvas.getContext("webgl2", { antialias: false, depth: false });
    return gl && new GlassRenderer(canvas, gl);
  }

  setBackdrop({ pixels, width, height }: Backdrop): void {
    const { gl } = this;
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, width, height, 0, gl.RGBA, gl.UNSIGNED_BYTE, pixels);
    gl.generateMipmap(gl.TEXTURE_2D);
    this.hasBackdrop = true;
  }

  /** Draw for a window whose top left corner is at `x`, `y` in the backdrop. */
  draw(x: number, y: number, radius: number): void {
    if (!this.hasBackdrop) return;
    const { gl, canvas, uniforms } = this;
    const scale = window.devicePixelRatio;
    const width = Math.round(window.innerWidth * scale);
    const height = Math.round(window.innerHeight * scale);
    if (canvas.width !== width || canvas.height !== height) {
      canvas.width = width;
      canvas.height = height;
      gl.viewport(0, 0, width, height);
    }
    gl.uniform2f(uniforms.uSize, width, height);
    gl.uniform2f(uniforms.uOffset, x, y);
    gl.uniform1f(uniforms.uRadius, radius * scale);
    gl.uniform1f(uniforms.uBevel, BEVEL * scale);
    gl.drawArrays(gl.TRIANGLES, 0, 3);
  }
}
