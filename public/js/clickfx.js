/* 버튼 클릭 효과: 물결 + 금색 링 + 빛줄기 + 눌림 (이벤트 위임 하나로 모든 버튼에 적용) */
(function () {
  'use strict';
  var reduce = window.matchMedia && matchMedia('(prefers-reduced-motion: reduce)');
  var TARGET = 'button, .btn, .tab, .cat-chip, [role="button"]';

  /* 에버튼 엠블럼이 금이 가다 파편으로 깨져 흩어지는 효과 (화면 위 덮개, 버튼 밖으로도 날아감) */
  var alive = 0, W = 64, H = 66, N = 8;
  function rnd(a, b) { return a + Math.random() * (b - a); }
  function px(v) { return v.toFixed(1) + 'px'; }

  function split(x, y) {
    if (alive > 3) return;
    alive++;
    var cx = W / 2 + rnd(-4, 4), cy = H / 2 + rnd(-4, 4);   // 충격 지점
    var ang = [], rad = [[0], [], [], []], i, r;
    for (i = 0; i < N; i++) ang.push((i + rnd(-0.28, 0.28)) * Math.PI * 2 / N);
    for (i = 0; i < N; i++) { rad[1].push(rnd(8, 14)); rad[2].push(rnd(21, 31)); rad[3].push(60); }
    function V(ring, k) {
      k = (k + N) % N;
      var rr = ring === 0 ? 0 : rad[ring][k];
      return [cx + rr * Math.cos(ang[k]), cy + rr * Math.sin(ang[k])];
    }
    var polys = [];   // [ring, 꼭짓점들]
    for (i = 0; i < N; i++) {
      polys.push([0, [V(0, i), V(1, i), V(1, i + 1)]]);
      polys.push([1, [V(1, i), V(2, i), V(2, i + 1), V(1, i + 1)]]);
      polys.push([2, [V(2, i), V(3, i), V(3, i + 1), V(2, i + 1)]]);
    }
    var lines = '';
    for (i = 0; i < N; i++) {
      var q = [V(0, i), V(1, i), V(2, i), V(3, i)];
      lines += '<path d="M' + q.map(function (p) { return p[0].toFixed(1) + ' ' + p[1].toFixed(1); }).join('L') + '"/>';
    }
    for (r = 1; r <= 2; r++) {
      lines += '<path d="M' + [0, 1, 2, 3, 4, 5, 6, 7, 0].map(function (k) { var p = V(r, k); return p[0].toFixed(1) + ' ' + p[1].toFixed(1); }).join('L') + '"/>';
    }

    var sparks = '';
    for (i = 0; i < 16; i++) {
      var a = rnd(0, Math.PI * 2), d = rnd(40, 96);
      sparks += '<b style="--dx:' + Math.round(Math.cos(a) * d) + 'px;--dy:' + Math.round(Math.sin(a) * d - 14) + 'px;--s:' + rnd(1.6, 4.4).toFixed(1) + 'px"></b>';
    }
    var dust = '';
    for (i = 0; i < 6; i++) {
      var da = rnd(0, Math.PI * 2);
      dust += '<s style="--dx:' + Math.round(Math.cos(da) * rnd(14, 34)) + 'px;--dy:' + Math.round(Math.sin(da) * rnd(10, 28)) + 'px;--d:' + rnd(20, 34).toFixed(0) + 'px"></s>';
    }

    var box = document.createElement('div');
    box.className = 'fxs';
    box.style.left = x + 'px';
    box.style.top = y + 'px';
    box.innerHTML = '<i class="fxs-flash"></i><i class="fxs-ring"></i>' + dust +
      '<div class="fxs-stage"><svg class="fxs-crk" viewBox="0 0 ' + W + ' ' + H + '" width="' + W + '" height="' + H + '">' + lines + '</svg></div>' + sparks;
    var stage = box.querySelector('.fxs-stage');
    var shards = [];
    polys.forEach(function (pl) {
      var pts = pl[1], gx = 0, gy = 0;
      pts.forEach(function (p) { gx += p[0]; gy += p[1]; });
      gx /= pts.length; gy /= pts.length;
      var sh = document.createElement('i');
      sh.className = 'fxs-sh';
      sh.style.transformOrigin = px(gx) + ' ' + px(gy);
      var inner = document.createElement('u');
      inner.className = 'fxs-in';
      inner.style.clipPath = 'polygon(' + pts.map(function (p) { return px(p[0]) + ' ' + px(p[1]); }).join(',') + ')';
      sh.appendChild(inner);
      stage.insertBefore(sh, stage.firstChild);
      shards.push({ el: sh, gx: gx - cx, gy: gy - cy, ring: pl[0] });
    });
    document.body.appendChild(box);

    // 1) 엠블럼이 스프링처럼 팡 튀어나오며 금이 간다 (감쇠 진동을 촘촘히 샘플링)
    if (stage.animate) {
      var pop = [], n;
      for (n = 0; n <= 12; n++) {
        var t = n / 12, sc = 1 - Math.exp(-6 * t) * Math.cos(9 * t) * 0.45;
        pop.push({ transform: 'scale(' + sc.toFixed(3) + ')', opacity: Math.min(1, t * 6).toFixed(2), offset: t });
      }
      stage.animate(pop, { duration: 150, easing: 'linear', fill: 'both' });

      // 2) 조각마다 속도·중력·공기저항·회전 감쇠를 시뮬레이션해 40프레임으로 쪼갠 궤적을 만든다
      var STEPS = 40, DUR = 1.0, dt = DUR / STEPS, G = 760, DRAG = 2.5;
      shards.forEach(function (sd) {
        var len = Math.hypot(sd.gx, sd.gy) || 1, ux = sd.gx / len, uy = sd.gy / len;
        var spd = rnd(280, 540) - sd.ring * 45;
        var vx = ux * spd + rnd(-30, 30), vy = uy * spd - rnd(40, 140), vz = rnd(40, 240);
        var wz = rnd(-520, 520), wx = rnd(-420, 420), wy = rnd(-420, 420);
        var x = 0, y = 0, z = 0, rz = 0, rx = 0, ry = 0, frames = [];
        for (var k = 0; k <= STEPS; k++) {
          var u = k / STEPS, fade = u < 0.5 ? 1 : 1 - Math.pow((u - 0.5) / 0.5, 1.6), sc = 1 - 0.38 * Math.pow(Math.max(0, (u - 0.35) / 0.65), 1.4);
          frames.push({ transform: 'translate3d(' + x.toFixed(1) + 'px,' + y.toFixed(1) + 'px,' + z.toFixed(1) + 'px) rotateZ(' + rz.toFixed(1) + 'deg) rotateX(' + rx.toFixed(1) + 'deg) rotateY(' + ry.toFixed(1) + 'deg) scale(' + sc.toFixed(3) + ')',
            opacity: Math.max(0, fade).toFixed(3), offset: u });
          vy += G * dt;
          var damp = Math.exp(-DRAG * dt), wd = Math.exp(-1.1 * dt);
          vx *= damp; vy *= damp; vz *= damp; wz *= wd; wx *= wd; wy *= wd;
          x += vx * dt; y += vy * dt; z += vz * dt; rz += wz * dt; rx += wx * dt; ry += wy * dt;
        }
        sd.el.animate(frames, { delay: 150 + sd.ring * 14 + rnd(0, 20), duration: DUR * 1000, easing: 'linear', fill: 'both' });
      });
    }
    setTimeout(function () { alive--; if (box.parentNode) box.parentNode.removeChild(box); }, 1300);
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
