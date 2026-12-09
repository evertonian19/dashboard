// 이미지를 크게 띄워 휠/핀치로 확대·축소하고 끌어서 이동하는 창.
let open = null;

export function zoomView(src, title = '') {
  if (open) open.close();
  const wrap = document.createElement('div');
  wrap.className = 'zv';
  wrap.setAttribute('role', 'dialog');
  wrap.setAttribute('aria-modal', 'true');
  wrap.setAttribute('aria-label', title || '이미지 확대');
  wrap.innerHTML = `
    <div class="zv-stage"><img class="zv-img" alt="${title.replace(/"/g, '&quot;')}" draggable="false"></div>
    <div class="zv-bar">
      <span class="zv-title"></span>
      <button type="button" data-a="out" aria-label="축소">−</button>
      <button type="button" data-a="pct" aria-label="맞춤으로 되돌리기" title="클릭하면 화면에 맞춤">100%</button>
      <button type="button" data-a="in" aria-label="확대">+</button>
      <button type="button" data-a="one" title="실제 크기(100%)">1:1</button>
      <button type="button" data-a="close" aria-label="닫기">✕</button>
    </div>
    <p class="zv-hint">휠 · 두 손가락으로 확대/축소 · 끌어서 이동 · 더블클릭 확대 · Esc 닫기</p>`;
  wrap.querySelector('.zv-title').textContent = title;
  const stage = wrap.querySelector('.zv-stage'), img = wrap.querySelector('.zv-img'), pct = wrap.querySelector('[data-a=pct]');
  let s = 1, x = 0, y = 0, fit = 1, nw = 0, nh = 0;
  const MAX = 16;
  const apply = () => { img.style.transform = `translate(-50%, -50%) translate(${x}px, ${y}px) scale(${s})`; pct.textContent = `${Math.round(s * 100)}%`; };
  // 이미지 중심 기준 좌표계: 화면 중앙에 이미지 중심이 오고 translate 로 이동
  const zoomAt = (ns, cx, cy) => {   // (cx, cy): stage 안 기준점
    ns = Math.max(fit * 0.5, Math.min(MAX, ns));
    const W = stage.clientWidth, H = stage.clientHeight;
    const px = cx - W / 2 - x, py = cy - H / 2 - y;   // 기준점의 이미지 중심 상대 위치
    x -= px * (ns / s - 1); y -= py * (ns / s - 1); s = ns; apply();
  };
  const reset = () => { s = fit; x = 0; y = 0; apply(); };
  const setFit = () => { fit = Math.min(1, Math.min(stage.clientWidth / nw, stage.clientHeight / nh) * 0.95) || 1; };
  img.addEventListener('load', () => { nw = img.naturalWidth; nh = img.naturalHeight; img.style.width = nw + 'px'; img.style.height = nh + 'px'; setFit(); if (nw > 0 && nw * fit < stage.clientWidth * 0.5) fit = Math.min(4, Math.min(stage.clientWidth / nw, stage.clientHeight / nh) * 0.8); reset(); });
  img.src = src;

  stage.addEventListener('wheel', (e) => {
    e.preventDefault();
    const r = stage.getBoundingClientRect();
    zoomAt(s * Math.exp(-e.deltaY * (e.ctrlKey ? 0.01 : 0.0018)), e.clientX - r.left, e.clientY - r.top);
  }, { passive: false });
  const ptr = new Map(); let drag = null, pinch = null;
  stage.addEventListener('pointerdown', (e) => {
    stage.setPointerCapture(e.pointerId); ptr.set(e.pointerId, { x: e.clientX, y: e.clientY });
    if (ptr.size === 1) { drag = { px: e.clientX, py: e.clientY, x, y }; stage.classList.add('grab'); }
    if (ptr.size === 2) { const [a, b] = [...ptr.values()]; pinch = { d: Math.hypot(a.x - b.x, a.y - b.y), s }; drag = null; }
  });
  stage.addEventListener('pointermove', (e) => {
    if (!ptr.has(e.pointerId)) return;
    ptr.set(e.pointerId, { x: e.clientX, y: e.clientY });
    if (ptr.size === 2 && pinch) {
      const [a, b] = [...ptr.values()], r = stage.getBoundingClientRect();
      zoomAt(pinch.s * Math.hypot(a.x - b.x, a.y - b.y) / pinch.d, (a.x + b.x) / 2 - r.left, (a.y + b.y) / 2 - r.top);
    } else if (drag) { x = drag.x + e.clientX - drag.px; y = drag.y + e.clientY - drag.py; apply(); }
  });
  const up = (e) => { ptr.delete(e.pointerId); pinch = null; if (!ptr.size) { drag = null; stage.classList.remove('grab'); } else if (ptr.size === 1) { const [p] = [...ptr.values()]; drag = { px: p.x, py: p.y, x, y }; } };
  stage.addEventListener('pointerup', up); stage.addEventListener('pointercancel', up);
  stage.addEventListener('dblclick', (e) => { const r = stage.getBoundingClientRect(); if (s > fit * 1.05) reset(); else zoomAt(Math.max(fit * 2.5, 1), e.clientX - r.left, e.clientY - r.top); });

  const center = () => [stage.clientWidth / 2, stage.clientHeight / 2];
  const onKey = (e) => {
    if (e.key === 'Escape') { e.stopPropagation(); close(); }
    else if (e.key === '+' || e.key === '=') zoomAt(s * 1.25, ...center());
    else if (e.key === '-') zoomAt(s / 1.25, ...center());
    else if (e.key === '0') reset();
    else if (e.key.startsWith('Arrow')) { const d = 60; if (e.key === 'ArrowLeft') x += d; if (e.key === 'ArrowRight') x -= d; if (e.key === 'ArrowUp') y += d; if (e.key === 'ArrowDown') y -= d; apply(); e.preventDefault(); }
  };
  const onResize = () => { const was = s === fit; setFit(); if (was) reset(); };
  wrap.querySelector('.zv-bar').addEventListener('click', (e) => {
    const a = e.target.closest('button')?.dataset.a; if (!a) return;
    if (a === 'in') zoomAt(s * 1.25, ...center()); else if (a === 'out') zoomAt(s / 1.25, ...center());
    else if (a === 'pct') reset(); else if (a === 'one') zoomAt(1, ...center()); else close();
  });
  const prevFocus = document.activeElement;
  function close() { document.removeEventListener('keydown', onKey, true); window.removeEventListener('resize', onResize); wrap.remove(); document.body.classList.remove('zv-open'); open = null; prevFocus?.focus?.(); }
  document.addEventListener('keydown', onKey, true); window.addEventListener('resize', onResize);
  document.body.classList.add('zv-open'); document.body.appendChild(wrap);
  wrap.querySelector('[data-a=close]').focus();
  open = { close };
  return open;
}
