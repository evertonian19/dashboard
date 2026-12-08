// 프리미어리그 로고의 사자 머리(assets/lion/lion.svg 의 두 번째 path)를 그대로 3D 로 압출해 보여준다. 새로 그린 모양은 없다.
// 같은 지오메트리를 모든 인스턴스가 공유하고, 인스턴스마다 렌더러 하나(투명 배경 캔버스)를 쓴다.
import * as THREE from '../vendor/three.module.min.js';
import { SVGLoader } from '../vendor/SVGLoader.js';
import { RoomEnvironment } from '../vendor/RoomEnvironment.js';

let geoPromise = null;

/** 사자 path 만 골라 압출. 실패하면 reject → 호출 쪽이 평면 이미지로 폴백. */
export function loadLionGeometry() {
  if (!geoPromise) {
    geoPromise = fetch('assets/lion/lion.svg').then((r) => { if (!r.ok) throw new Error('lion.svg'); return r.text(); }).then((text) => {
      const paths = new SVGLoader().parse(text).paths;
      // 글자 path 는 오른쪽, 사자 path 는 왼쪽: 가장 왼쪽에서 시작하는 path 가 사자
      const minX = (p) => Math.min(...p.subPaths.flatMap((sp) => sp.getPoints().map((q) => q.x)));
      const lion = [...paths].sort((a, b) => minX(a) - minX(b))[0];
      const shapes = SVGLoader.createShapes(lion);
      const box = new THREE.Box2();
      shapes.forEach((s) => s.getPoints().forEach((p) => box.expandByPoint(p)));
      const H = box.max.y - box.min.y;
      const g = new THREE.ExtrudeGeometry(shapes, { depth: H * 0.2, bevelEnabled: true, bevelThickness: H * 0.05, bevelSize: H * 0.03, bevelOffset: -H * 0.03, bevelSegments: 5, curveSegments: 14 });
      g.computeBoundingBox();
      const c = new THREE.Vector3(); g.boundingBox.getCenter(c);
      g.translate(-c.x, -c.y, -c.z);
      g.rotateX(Math.PI);          // SVG 는 y 가 아래로 자란다
      g.scale(1 / H, 1 / H, 1 / H); // 높이 1
      g.computeVertexNormals();
      return g;
    });
  }
  return geoPromise;
}

/** 캔버스 하나에 사자 머리를 올린다. WebGL 이 없으면 throw. */
export async function createLion(canvas, size, dist = 2.7) {
  const geo = await loadLionGeometry();
  const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: true, powerPreference: 'low-power' });
  renderer.setPixelRatio(Math.min(2, window.devicePixelRatio || 1));
  renderer.setSize(size, size, false);
  renderer.setClearColor(0x000000, 0);
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  const scene = new THREE.Scene();
  const pm = new THREE.PMREMGenerator(renderer); const envTex = pm.fromScene(new RoomEnvironment(), 0.04).texture; pm.dispose();   // 텍스처는 렌더러(컨텍스트)별로 따로 만든다
  scene.environment = envTex; scene.environmentIntensity = 0.4;
  const cam = new THREE.PerspectiveCamera(28, 1, 0.1, 20); cam.position.set(0, 0, dist);
  const mat = new THREE.MeshPhysicalMaterial({ color: 0x7a3fc4, metalness: 0.05, roughness: 0.5, clearcoat: 0.5, clearcoatRoughness: 0.35, emissive: 0x9b3dff, emissiveIntensity: 0 });
  const mesh = new THREE.Mesh(geo, mat);
  const pivot = new THREE.Group(); pivot.add(mesh); scene.add(pivot);
  const key = new THREE.DirectionalLight(0xffe2b0, 1.8); key.position.set(-2, 3, 4);
  const rim = new THREE.DirectionalLight(0xff4fa3, 2.4); rim.position.set(3, 1, -3);
  const fill = new THREE.DirectionalLight(0x8a5be0, 0.9); fill.position.set(2, -2, 3);
  const head = new THREE.DirectionalLight(0xffffff, 1.5); head.position.set(0, 0.5, 5);   // 어느 쪽으로 돌아도 어두워지지 않게 카메라 쪽 조명
  scene.add(key, rim, fill, head, new THREE.HemisphereLight(0xb79cf0, 0x3a1766, 1.3));
  const api = {
    /** pose: { rx, ry, rz, s, x, y, glow } (라디안/배율) */
    set(p) {
      pivot.rotation.set(p.rx || 0, p.ry || 0, p.rz || 0);
      pivot.scale.setScalar(p.s || 1);
      pivot.position.set(p.x || 0, p.y || 0, 0);
      mat.emissiveIntensity = (p.glow || 0) * 0.55;
      rim.intensity = 2.4 + (p.glow || 0) * 2.5;
    },
    render() { renderer.render(scene, cam); },
    dispose() { envTex.dispose(); mat.dispose(); renderer.dispose(); renderer.forceContextLoss(); },
  };
  api.set({}); api.render();
  return api;
}

const ease = (t) => t * t * (3 - 2 * t);
const lerp = (a, b, t) => a + (b - a) * t;
const clamp01 = (t) => Math.max(0, Math.min(1, t));

/** 클릭 포효: t 초 시점의 자세. 1.2초 동안 — 튀어나옴 → 머리 젖힘 → 떨며 포효 → 가라앉음 */
export function roarPose(t) {
  const D = 1.2;
  if (t >= D) return { s: 0.001, glow: 0 };
  let ry, rx = 0, rz = 0, s, y, glow = 0;
  if (t < 0.18) { const k = ease(t / 0.18); ry = lerp(-1.1, 0, k); s = lerp(0.35, 1, k); y = lerp(-0.45, 0, k); }
  else if (t < 0.35) { const k = ease((t - 0.18) / 0.17); ry = 0; rx = lerp(0, -0.38, k); s = lerp(1, 1.28, k); y = lerp(0, 0.05, k); glow = k * 0.25; }
  else if (t < 0.85) {
    const u = t - 0.35;
    rx = -0.38 + Math.sin(u * 62) * 0.035;
    ry = Math.sin(u * 41) * 0.16;
    rz = Math.sin(u * 53) * 0.07;
    s = 1.28 + Math.sin(u * 36) * 0.045;
    y = 0.05 + Math.sin(u * 70) * 0.012;
    glow = 0.3 + 0.35 * (0.5 + 0.5 * Math.sin(u * 30));
  } else { const k = ease((t - 0.85) / 0.35); rx = lerp(-0.38, 0, k); ry = 0; s = lerp(1.28, 0.9, k); y = lerp(0.05, -0.1, k); glow = lerp(0.3, 0, k); }
  return { rx, ry, rz, s, x: 0, y, glow };
}

/** 헤더 로고: 마우스 쪽을 3D 로 돌아보고, 가만히 있어도 숨 쉬듯 움직인다. 호버/클릭하면 으르렁 흔들림. */
export async function mountLogo(host, size, onClick) {
  const canvas = document.createElement('canvas');
  canvas.className = 'lion3d';
  canvas.style.cssText = `width:${size}px;height:${size}px;display:block`;
  const lion = await createLion(canvas, size);
  host.appendChild(canvas); host.classList.add('has-3d');
  const reduce = matchMedia('(prefers-reduced-motion: reduce)').matches;
  let mx = 0, my = 0, ry = 0, rx = 0, vry = 0, vrx = 0, hover = 0, hoverAt = -9, visible = true, raf = 0;
  window.addEventListener('pointermove', (e) => {
    const r = canvas.getBoundingClientRect();
    mx = Math.max(-1, Math.min(1, (e.clientX - (r.left + r.width / 2)) / 400));
    my = Math.max(-1, Math.min(1, (e.clientY - (r.top + r.height / 2)) / 300));
  }, { passive: true });
  host.addEventListener('pointerenter', () => { hoverAt = performance.now() / 1000; hover = 1; });
  if (onClick) { host.style.cursor = 'pointer'; host.addEventListener('click', (e) => onClick(e, host)); }
  new IntersectionObserver((es) => { visible = es[0].isIntersecting; }).observe(canvas);
  let last = performance.now();
  const frame = (now) => {
    raf = requestAnimationFrame(frame);
    if (document.hidden || !visible) return;
    const dt = Math.min(0.05, (now - last) / 1000); last = now;
    const t = now / 1000;
    if (reduce) { lion.set({ ry: 0.25 }); lion.render(); return; }
    // 스프링으로 마우스 방향을 따라간다 (좌우 ±25°, 상하 ±15°)
    const tx = mx * 0.44, tyx = my * 0.26;
    vry += ((tx - ry) * 60 - vry * 9) * dt; ry += vry * dt;
    vrx += ((tyx - rx) * 60 - vrx * 9) * dt; rx += vrx * dt;
    const sinceHover = t - hoverAt;
    const shake = sinceHover < 0.6 ? Math.sin(sinceHover * 55) * 0.05 * (1 - sinceHover / 0.6) : 0;
    const swell = sinceHover < 0.6 ? 0.14 * Math.sin((sinceHover / 0.6) * Math.PI) : 0;
    lion.set({ rx: rx + Math.sin(t * 0.9) * 0.03, ry: ry + 0.22 + Math.sin(t * 0.6) * 0.07 + shake, rz: Math.sin(t * 0.7) * 0.025 + shake * 0.6, s: 1 + Math.sin(t * 1.6) * 0.025 + swell, y: Math.sin(t * 1.1) * 0.015, glow: sinceHover < 0.6 ? 0.35 * Math.sin((sinceHover / 0.6) * Math.PI) : 0 });
    lion.render();
  };
  raf = requestAnimationFrame(frame);
  return { dispose() { cancelAnimationFrame(raf); lion.dispose(); canvas.remove(); host.classList.remove('has-3d'); } };
}
