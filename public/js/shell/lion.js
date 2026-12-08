// 프리미어리그 사자 머리(assets/lion/lion.svg 를 3D 로 압출, js/shell/lion3d.js)로
//  1) 헤더/사이드바 로고를 마우스를 따라 돌아보는 3D 로 바꾸고  2) 메뉴를 누르면 사자 머리가 튀어나와 포효한다.
// WebGL 이 안 되면 평면 아이콘(assets/lion/icon.png)을 CSS 로 흔드는 것으로 폴백한다.
// 클릭 위임으로 처리하므로 nav.js 가 메뉴를 다시 그려도 그대로 동작한다.
const FLAT = 'assets/lion/icon.png';
const MAX = 3;
const SIZE = 150;
let live = 0;
let mod = null;
const load = () => (mod ||= import('./lion3d.js'));

export function mountLogos() {
  load().then((m) => {
    document.querySelectorAll('.brand-mark').forEach((host) => {
      const size = host.clientWidth || 36;
      m.mountLogo(host, size, (e, h) => roarAt(h.getBoundingClientRect().left + size / 2, h.getBoundingClientRect().bottom)).catch(() => {});
    });
  }).catch(() => {});
}

function stage(x, y) {
  const el = document.createElement('div');
  el.className = 'lion-fx';
  el.setAttribute('aria-hidden', 'true');
  el.style.setProperty('--x', `${Math.round(x)}px`);
  el.style.setProperty('--y', `${Math.round(y)}px`);
  el.innerHTML = '<div class="lf-move"><i class="lf-ring"></i><i class="lf-ring r2"></i><i class="lf-ring r3"></i></div>';
  document.body.appendChild(el);
  return el;
}

function roarAt(x, y) {
  if (live >= MAX) return;
  live += 1;
  const el = stage(Math.max(SIZE / 2, Math.min(x, window.innerWidth - SIZE / 2)), y);
  let stop = () => {};
  let finished = false;
  const done = () => { if (finished) return; finished = true; stop(); el.remove(); live = Math.max(0, live - 1); };
  setTimeout(done, 1600);   // 어떤 경우에도 정리
  load().then(async (m) => {
    const canvas = document.createElement('canvas');
    canvas.style.cssText = `width:${SIZE}px;height:${SIZE}px;display:block`;
    const lion = await m.createLion(canvas, SIZE, 3.1);
    if (finished) { lion.dispose(); return; }
    el.querySelector('.lf-move').appendChild(canvas);
    const t0 = performance.now();
    let raf = 0;
    stop = () => { cancelAnimationFrame(raf); lion.dispose(); };
    const tick = () => {
      const t = (performance.now() - t0) / 1000;
      if (t >= 1.2) return done();
      lion.set(m.roarPose(t)); lion.render();
      el.style.opacity = t > 0.95 ? String(Math.max(0, (1.2 - t) / 0.25)) : '1';
      raf = requestAnimationFrame(tick);
    };
    tick();
  }).catch(() => {   // WebGL 불가: 평면 아이콘 흔들기
    if (finished) return;
    el.classList.add('flat');
    el.querySelector('.lf-move').insertAdjacentHTML('beforeend', `<div class="lf-pose"><img src="${FLAT}" alt="" draggable="false"></div>`);
    el.querySelector('.lf-move').addEventListener('animationend', done, { once: true });
  });
}

document.addEventListener('click', (e) => {
  const item = e.target instanceof Element && e.target.closest('.nav-item, .topnav-item');
  if (!item) return;
  const r = item.getBoundingClientRect();
  roarAt(Math.min(r.right - 34, window.innerWidth - 110), r.bottom - 4);
});
