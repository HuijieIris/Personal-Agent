// 启动绸缎背景。放在独立文件里，这样 silk.js 的失败不会连累主应用。
import { mountSilk } from "./silk.js?v=__APP_VERSION__";

const canvas = document.getElementById('silkCanvas');
const fallback = document.querySelector('.silk-fallback');

if (canvas) {
  try {
    const result = mountSilk(canvas);
    if (!result.supported) {
      // 没有 WebGL：用 CSS 渐变兜底，观感接近但完全静态
      canvas.remove();
      if (fallback) fallback.hidden = false;
      document.body.classList.add('silk-static');
    } else {
      if (fallback) fallback.hidden = true;
      document.body.classList.add('silk-live');
    }
  } catch {
    canvas.remove();
    if (fallback) fallback.hidden = false;
    document.body.classList.add('silk-static');
  }
}
