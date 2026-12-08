// 메뉴를 누르면 프리미어리그 사자 로고(assets/lion/badge.png)가 튀어나와 포효한다. 모션은 css/lion.css 의 키프레임.
// 좌측/하단 설정/상단 메뉴 모두 클릭 위임으로 처리하므로 nav.js 가 메뉴를 다시 그려도 그대로 동작한다.
const SRC = 'assets/lion/badge.png';
const MAX = 3;
let live = 0;
new Image().src = SRC;   // 첫 클릭에서 바로 보이도록 미리 불러 둔다

function roar(item) {
  if (live >= MAX) return;
  live += 1;
  const r = item.getBoundingClientRect();
  const el = document.createElement('div');
  el.className = 'lion-fx';
  el.setAttribute('aria-hidden', 'true');
  // 항목 오른쪽 가장자리 부근에서 시작 (사이드바 밖으로 소리가 퍼지도록)
  el.style.setProperty('--x', `${Math.round(Math.min(r.right - 34, window.innerWidth - 110))}px`);
  el.style.setProperty('--y', `${Math.round(r.bottom - 4)}px`);
  el.innerHTML = `<div class="lf-move"><i class="lf-ring"></i><i class="lf-ring r2"></i><i class="lf-ring r3"></i><div class="lf-pose"><img src="${SRC}" alt="" draggable="false"></div></div>`;
  document.body.appendChild(el);
  const done = () => { if (!el.isConnected) return; el.remove(); live = Math.max(0, live - 1); };
  el.querySelector('.lf-move').addEventListener('animationend', done, { once: true });
  setTimeout(done, 1500);   // 애니메이션이 꺼진 환경 대비
}

document.addEventListener('click', (e) => {
  const item = e.target instanceof Element && e.target.closest('.nav-item, .topnav-item');
  if (item) roar(item);
});
