const form = document.getElementById('loginForm');
const errorEl = document.getElementById('loginError');
const codeRow = document.getElementById('codeRow');
const btn = document.getElementById('loginBtn');
const pw = document.getElementById('loginPw');
const eye = document.getElementById('pwToggle');
const caps = document.getElementById('capsHint');

const box = document.getElementById('pwBox');
const squad = document.getElementById('squad');

// 마우스(또는 포커스한 입력칸)를 눈동자가 따라가요: 부드럽게 따라붙고, 가만히 있으면 가끔 힐끔거려요
let look = { x: innerWidth * 0.75, y: innerHeight * 0.5 }, lastMove = 0, glance = { x: 0, y: 0 }, running = false;
const calm = matchMedia('(prefers-reduced-motion: reduce)').matches;
const pupils = [...document.querySelectorAll('.pupil')].map((el) => ({ el, white: el.previousElementSibling, x: 0, y: 0 }));
const leans = [...document.querySelectorAll('.pc-lean')].map((el) => ({ el, a: 0 }));
const frame = () => {
  let moving = false;
  // 몸이 마우스 쪽으로 살짝 기울어요 (눈 가리는 중엔 똑바로)
  for (const l of leans) {
    const r = l.el.getBoundingClientRect();
    const want = calm || squad.classList.contains('is-shy') ? 0 : Math.max(-1, Math.min(1, (look.x - (r.left + r.width / 2)) / 520)) * 2.4;
    l.a += (want - l.a) * 0.08;
    if (Math.abs(want - l.a) > 0.02) moving = true;
    l.el.style.setProperty('--lean', l.a.toFixed(2) + 'deg');
  }
  for (const p of pupils) {
    const r = p.white.getBoundingClientRect();
    if (!r.width) continue;
    const dx = look.x - (r.left + r.width / 2) + glance.x, dy = look.y - (r.top + r.height / 2) + glance.y;
    const dist = Math.hypot(dx, dy) || 1, mag = Math.min(1, dist / 40) / dist;
    const mx = Number(p.el.dataset.maxx) || 3, my = Number(p.el.dataset.maxy) || 2;
    const tx = dx * mag * mx, ty = dy * mag * my;
    p.x += (tx - p.x) * 0.3; p.y += (ty - p.y) * 0.3;
    if (Math.abs(tx - p.x) + Math.abs(ty - p.y) > 0.02) moving = true;
    p.el.style.transform = 'translate(' + p.x.toFixed(2) + 'px, ' + p.y.toFixed(2) + 'px)';
  }
  if (moving) requestAnimationFrame(frame); else running = false;
};
const kick = () => { if (!running) { running = true; requestAnimationFrame(frame); } };
const lookAt = (x, y) => { look = { x, y }; lastMove = Date.now(); glance = { x: 0, y: 0 }; kick(); };
addEventListener('pointermove', (e) => lookAt(e.clientX, e.clientY), { passive: true });
form.addEventListener('focusin', (e) => {
  if (!(e.target instanceof HTMLInputElement)) return;
  const r = e.target.getBoundingClientRect();
  lookAt(r.left + r.width * 0.4, r.top + r.height / 2);
});
if (!calm) setInterval(() => {   // 3초 넘게 가만히 있으면 이리저리 힐끔
  if (Date.now() - lastMove < 3000 || document.hidden) return;
  glance = Math.random() < 0.35 ? { x: 0, y: 0 } : { x: (Math.random() - 0.5) * 360, y: (Math.random() - 0.5) * 120 };
  kick();
}, 1700);

eye.addEventListener('click', () => {
  const show = pw.type === 'password';
  box.classList.toggle('is-shown', show);
  squad.classList.toggle('is-shy', show);       // 보지 않으려고 뒤돌아요
  pw.type = show ? 'text' : 'password';
  eye.setAttribute('aria-pressed', String(show));
  eye.setAttribute('aria-label', show ? '비밀번호 숨기기' : '비밀번호 보기');
  pw.focus();
});
const capsCheck = (e) => { if (e.getModifierState) caps.hidden = !e.getModifierState('CapsLock'); };
pw.addEventListener('keydown', capsCheck);
pw.addEventListener('keyup', capsCheck);
pw.addEventListener('blur', () => { caps.hidden = true; });

form.addEventListener('submit', async (e) => {
  e.preventDefault();
  errorEl.hidden = true;
  errorEl.classList.remove('shake');
  btn.disabled = true;
  let message = '';
  try {
    const res = await fetch('/api/login', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-Requested-With': 'dashboard' },
      body: JSON.stringify({ username: form.username.value, password: form.password.value, code: form.code.value }),
    });
    if (res.ok) { location.replace('/' + location.hash); return; }
    const body = await res.json().catch(() => ({}));
    message = body.error || `로그인에 실패했어요 (${res.status})`;
    if (body.need_code) { codeRow.hidden = false; form.code.focus(); }
  } catch (err) {
    message = '서버에 연결할 수 없어요';
  }
  errorEl.textContent = message;
  errorEl.hidden = false;
  void errorEl.offsetWidth;   // restart the shake
  errorEl.classList.add('shake');
  btn.disabled = false;
  form.code.value = '';
  if (codeRow.hidden) { form.password.value = ''; form.password.focus(); }
});

kick();
