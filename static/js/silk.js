// 动态绸缎背景：WebGL 片元着色器绘制缓慢起伏的丝绸。
//
// 设计约束（按需求逐条对应）：
//   * 低饱和浅紫 + 奶油白，动态集中四周、中央留白 → 着色器里用径向遮罩压暗中心。
//   * 真实丝绸质感 → 多层不同频率/速度的正弦叠加做褶皱法线，再用两盏柔光算高光。
//   * 不跟随鼠标：背景只按固定节奏缓慢流动，避免分散注意力。
//   * 性能 → 单 pass 全屏片元、不需要纹理；像素比封顶 1.5；后台标签页暂停；
//     低端设备降分辨率；prefers-reduced-motion 时渲染一帧静态图就停止。

const VERT = `
attribute vec2 aPos;
void main() { gl_Position = vec4(aPos, 0.0, 1.0); }
`;

const FRAG = `
precision mediump float;

uniform vec2  uRes;
uniform float uTime;
uniform float uIntensity;  // 0..1，用于降级

// 柔和的伪随机，用来让褶皱不规则
float hash(vec2 p) {
  return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453);
}

// 单层丝绸波纹：返回高度
float fold(vec2 p, float t, float freq, float speed, float amp) {
  float a = sin(p.x * freq + t * speed) * cos(p.y * freq * 0.8 - t * speed * 0.7);
  float b = sin((p.x + p.y) * freq * 2.1 + t * speed * 1.3);
  return (a * 0.6 + b * 0.4) * amp;
}

void main() {
  vec2 uv = gl_FragCoord.xy / uRes;
  // 保持长宽比，避免波纹被拉伸
  vec2 p = (gl_FragCoord.xy - uRes * 0.5) / min(uRes.x, uRes.y);

  float t = uTime * 0.18;

  // 三层不同频率的褶皱叠加 → 丝绸的起伏感
  float h = 0.0;
  h += fold(p, t, 2.2, 1.0, 0.30);
  h += fold(p * 1.7, t * 1.3, 3.4, 0.8, 0.16);
  h += fold(p * 2.9 + 1.3, t * 0.7, 4.8, 1.2, 0.08);

  // 由高度推法线。步长要足够小才不会把梯度放大成噪点，
  // 斜率系数也要收敛，否则高光会整片过曝成纯白。
  float e = 0.004;
  float hpx = fold(p + vec2(e, 0.0), t, 2.2, 1.0, 0.30)
            + fold((p + vec2(e, 0.0)) * 1.7, t * 1.3, 3.4, 0.8, 0.16);
  float hmx = fold(p - vec2(e, 0.0), t, 2.2, 1.0, 0.30)
            + fold((p - vec2(e, 0.0)) * 1.7, t * 1.3, 3.4, 0.8, 0.16);
  float hpy = fold(p + vec2(0.0, e), t, 2.2, 1.0, 0.30)
            + fold((p + vec2(0.0, e)) * 1.7, t * 1.3, 3.4, 0.8, 0.16);
  float hmy = fold(p - vec2(0.0, e), t, 2.2, 1.0, 0.30)
            + fold((p - vec2(0.0, e)) * 1.7, t * 1.3, 3.4, 0.8, 0.16);
  // 差分 / (2e) 会把梯度放大到 ±20 以上；乘一个很小的斜率系数，
  // 让法线只轻微倾斜（xy 约 ±0.15），否则高光会整片过曝。
  vec2 grad = vec2(hpx - hmx, hpy - hmy) / (2.0 * e) * 0.008;
  grad = clamp(grad, -0.35, 0.35);
  vec3 normal = normalize(vec3(-grad, 1.0));

  // 两盏固定柔光：左上主光 + 右下辅光，画面稳定不漂移
  vec3 lightA = normalize(vec3(-0.55, 0.75, 0.9));
  vec3 lightB = normalize(vec3(0.5, -0.6, 0.85));
  // 高光只取法线正对光源的极窄区域，强度也压低
  float specA = pow(max(dot(normal, lightA), 0.0), 40.0) * 0.06;
  float specB = pow(max(dot(normal, lightB), 0.0), 60.0) * 0.05;

  // 奶油白 → 薰衣草 → 珍珠粉紫
  vec3 cream     = vec3(0.984, 0.972, 0.953);
  vec3 lavender  = vec3(0.855, 0.826, 0.950);
  vec3 pearlPink = vec3(0.940, 0.880, 0.935);

  // 用褶皱高度在两色之间过渡，形成条纹状的丝缎明暗
  float band = h * 3.6 + 0.5;
  band = clamp(band, 0.0, 1.0);
  vec3 silk = mix(cream, lavender, band);
  silk = mix(silk, pearlPink, clamp(specB * 1.4, 0.0, 0.6));

  // 柔和高光叠加
  silk += vec3(1.0, 0.995, 1.0) * specA;
  silk += vec3(1.0, 0.98, 1.0) * specB;

  // 中央留白：越靠中心越接近奶油白，保证文字可读
  float center = 1.0 - smoothstep(0.02, 0.50, length(p * vec2(0.95, 1.0)));
  silk = mix(silk, cream, center * 0.45);

  // 四周略深，形成空间纵深
  float vignette = smoothstep(1.25, 0.25, length(p));
  silk *= mix(0.94, 1.0, vignette);

  // 整体压低饱和度，保持"低饱和浅紫"
  vec3 grey = vec3(dot(silk, vec3(0.299, 0.587, 0.114)));
  silk = mix(grey, silk, 0.82 + 0.16 * uIntensity);

  gl_FragColor = vec4(silk, 1.0);
}
`;

const DEFAULTS = {
  maxDpr: 1.5,
  dprLowEnd: 1.0,
  // 低端设备 / 省电模式下降强度，而不是直接关掉
  intensity: 1.0,
};

function isLowEnd() {
  const cores = navigator.hardwareConcurrency || 4;
  const mem = navigator.deviceMemory || 4;
  return cores <= 4 || mem <= 4;
}

function prefersReducedMotion() {
  return window.matchMedia('(prefers-reduced-motion: reduce)').matches;
}

function compile(gl, type, source) {
  const shader = gl.createShader(type);
  gl.shaderSource(shader, source);
  gl.compileShader(shader);
  if (!gl.getShaderParameter(shader, gl.COMPILE_STATUS)) {
    const log = gl.getShaderInfoLog(shader);
    gl.deleteShader(shader);
    throw new Error(log || 'shader compile failed');
  }
  return shader;
}

/**
 * 挂载动态绸缎背景。
 * @returns {{destroy: () => void, supported: boolean}}
 */
export function mountSilk(canvas, options = {}) {
  const opts = { ...DEFAULTS, ...options };
  const gl = canvas.getContext('webgl', {
    // alpha:true + preserveDrawingBuffer:true 让画面能被合成器稳定取到；
    // 着色器输出 alpha 恒为 1，所以观感仍然是实心背景。
    alpha: true,
    antialias: false,
    depth: false,
    stencil: false,
    premultipliedAlpha: false,
    powerPreference: 'low-power',
    preserveDrawingBuffer: true,
  });
  if (!gl) return { destroy() {}, supported: false };

  let program, uRes, uTime, uIntensity;
  try {
    const vs = compile(gl, gl.VERTEX_SHADER, VERT);
    const fs = compile(gl, gl.FRAGMENT_SHADER, FRAG);
    program = gl.createProgram();
    gl.attachShader(program, vs);
    gl.attachShader(program, fs);
    gl.linkProgram(program);
    if (!gl.getProgramParameter(program, gl.LINK_STATUS)) {
      throw new Error(gl.getProgramInfoLog(program) || 'link failed');
    }
    gl.useProgram(program);

    const buffer = gl.createBuffer();
    gl.bindBuffer(gl.ARRAY_BUFFER, buffer);
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([
      -1, -1, 1, -1, -1, 1,
      -1, 1, 1, -1, 1, 1,
    ]), gl.STATIC_DRAW);
    const aPos = gl.getAttribLocation(program, 'aPos');
    gl.enableVertexAttribArray(aPos);
    gl.vertexAttribPointer(aPos, 2, gl.FLOAT, false, 0, 0);

    uRes = gl.getUniformLocation(program, 'uRes');
    uTime = gl.getUniformLocation(program, 'uTime');
    uIntensity = gl.getUniformLocation(program, 'uIntensity');
  } catch (err) {
    console.warn('[silk] shader unavailable, falling back to CSS gradient', err);
    return { destroy() {}, supported: false };
  }

  const lowEnd = isLowEnd();
  let dprCap = lowEnd ? opts.dprLowEnd : opts.maxDpr;
  let intensity = lowEnd ? 0.6 : opts.intensity;

  function resize() {
    const dpr = Math.min(window.devicePixelRatio || 1, dprCap);
    const w = Math.max(1, Math.round(canvas.clientWidth * dpr));
    const h = Math.max(1, Math.round(canvas.clientHeight * dpr));
    if (canvas.width !== w || canvas.height !== h) {
      canvas.width = w;
      canvas.height = h;
      gl.viewport(0, 0, w, h);
    }
  }

  let raf = 0;
  let running = false;
  let start = -1;       // 用首帧的时间戳做基准，避免负时间

  function frame(now) {
    if (!running) return;
    if (start < 0) start = now;
    resize();
    gl.uniform2f(uRes, canvas.width, canvas.height);
    gl.uniform1f(uTime, (now - start) / 1000);
    gl.uniform1f(uIntensity, intensity);
    gl.drawArrays(gl.TRIANGLES, 0, 6);
    raf = requestAnimationFrame(frame);
  }

  function play() {
    if (running) return;
    running = true;
    raf = requestAnimationFrame(frame);
  }

  function pause() {
    running = false;
    cancelAnimationFrame(raf);
  }

  // 静态一帧：给 reduced-motion 用，画面仍好看但完全不动
  function drawStatic() {
    resize();
    gl.uniform2f(uRes, canvas.width, canvas.height);
    gl.uniform1f(uTime, 12.0);
    gl.uniform1f(uIntensity, intensity);
    gl.drawArrays(gl.TRIANGLES, 0, 6);
  }

  const onVisibility = () => (document.hidden ? pause() : play());
  const onResize = () => { resize(); if (!running) drawStatic(); };

  document.addEventListener('visibilitychange', onVisibility);
  window.addEventListener('resize', onResize);

  if (prefersReducedMotion()) {
    drawStatic();
  } else {
    play();
  }

  return {
    supported: true,
    destroy() {
      pause();
      document.removeEventListener('visibilitychange', onVisibility);
      window.removeEventListener('resize', onResize);
      gl.getExtension('WEBGL_lose_context')?.loseContext();
    },
    pause,
    play,
  };
}
