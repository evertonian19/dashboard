/* 버튼 클릭 효과: 물결 + 금색 링 + 빛줄기 + 눌림 (이벤트 위임 하나로 모든 버튼에 적용) */
(function () {
  'use strict';
  var reduce = window.matchMedia && matchMedia('(prefers-reduced-motion: reduce)');
  var TARGET = 'button, .btn, .tab, .cat-chip, [role="button"]';

  /* 에버튼 크레스트가 누른 자리에서 반으로 쪼개져 날아가는 효과 (화면 위 덮개, 버튼 밖으로도 나감) */
  var alive = 0;
  function split(x, y) {
    if (alive > 5) return;
    alive++;
    var box = document.createElement('div');
    box.className = 'fxs';
    box.style.left = x + 'px';
    box.style.top = y + 'px';
    var sparks = '';
    for (var i = 0; i < 12; i++) {
      var a = (Math.random() * 2 - 1) * 1.15 + (i % 2 ? 0 : Math.PI);   // 갈라진 선 양옆으로 튀어 나감
      var d = 34 + Math.random() * 46;
      sparks += '<b style="--dx:' + Math.round(Math.cos(a) * d) + 'px;--dy:' + Math.round(Math.sin(a) * d - 10) + 'px;--s:' + (2 + Math.random() * 3).toFixed(1) + 'px"></b>';
    }
    box.innerHTML = '<i class="fxs-flash"></i><i class="fxs-ring"></i><i class="fxs-half fxs-l"><u class="fxs-in"></u></i><i class="fxs-half fxs-r"><u class="fxs-in"></u></i><i class="fxs-crack"></i>' + sparks;
    document.body.appendChild(box);
    setTimeout(function () { alive--; if (box.parentNode) box.parentNode.removeChild(box); }, 1150);
  }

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
    layer.innerHTML = '<i class="fx-wave"></i><i class="fx-glint"></i>';
    el.appendChild(layer);

    split(e.clientX, e.clientY);
    if (box.width < 360) {   // 누른 쪽으로 살짝 기울어지는 3D 눌림
      el.style.setProperty('--fx-rx', ((0.5 - y / box.height) * 14).toFixed(1) + 'deg');
      el.style.setProperty('--fx-ry', ((x / box.width - 0.5) * 14).toFixed(1) + 'deg');
    }
    el.classList.add('fx-press');
    var release = function () { el.classList.remove('fx-press'); };
    el.addEventListener('pointerup', release, { once: true });
    el.addEventListener('pointerleave', release, { once: true });
    setTimeout(release, 400);
    setTimeout(function () { if (layer.parentNode) layer.parentNode.removeChild(layer); }, 900);
  }, { passive: true });
})();
