/* 버튼 클릭 효과: 물결 + 금색 링 + 빛줄기 + 눌림 (이벤트 위임 하나로 모든 버튼에 적용) */
(function () {
  'use strict';
  var reduce = window.matchMedia && matchMedia('(prefers-reduced-motion: reduce)');
  var TARGET = 'button, .btn, .tab, .cat-chip, [role="button"]';

  document.addEventListener('pointerdown', function (e) {
    if (e.button > 0 || (reduce && reduce.matches)) return;
    var el = e.target.closest && e.target.closest(TARGET);
    if (!el || el.disabled || el.getAttribute('aria-disabled') === 'true' || el.classList.contains('fx-off')) return;
    var box = el.getBoundingClientRect();
    if (!box.width || !box.height || box.width > 640 || box.height > 160) return;

    if (getComputedStyle(el).position === 'static') el.style.position = 'relative';
    var layer = document.createElement('span');
    layer.className = 'fx';
    layer.setAttribute('aria-hidden', 'true');
    var x = e.clientX - box.left, y = e.clientY - box.top;
    var r = Math.hypot(Math.max(x, box.width - x), Math.max(y, box.height - y));
    layer.style.cssText = '--fx-x:' + x + 'px;--fx-y:' + y + 'px;--fx-r:' + r * 2 + 'px';
    layer.innerHTML = '<i class="fx-wave"></i><i class="fx-ring"></i><i class="fx-glint"></i>';
    el.appendChild(layer);

    el.classList.add('fx-press');
    var release = function () { el.classList.remove('fx-press'); };
    el.addEventListener('pointerup', release, { once: true });
    el.addEventListener('pointerleave', release, { once: true });
    setTimeout(release, 400);
    setTimeout(function () { if (layer.parentNode) layer.parentNode.removeChild(layer); }, 900);
  }, { passive: true });
})();
