const form = document.getElementById('loginForm');
const errorEl = document.getElementById('loginError');
const codeRow = document.getElementById('codeRow');
const btn = document.getElementById('loginBtn');
const pw = document.getElementById('loginPw');
const eye = document.getElementById('pwToggle');
const caps = document.getElementById('capsHint');

const box = document.getElementById('pwBox');
const squad = document.getElementById('squad');

// 마우스(또는 포커스한 입력칸)를 눈동자가 따라가요
let look = { x: innerWidth * 0.75, y: innerHeight * 0.5 };
let queued = false;
const track = () => {
  queued = false;
  document.querySelectorAll('.pupil').forEach((p) => {
    const r = p.previousElementSibling.getBoundingClientRect();
    if (!r.width) return;
    const dx = look.x - (r.left + r.width / 2), dy = look.y - (r.top + r.height / 2);
    const dist = Math.hypot(dx, dy) || 1, mag = Math.min(1, dist / 14) / dist;
    const mx = Number(p.dataset.maxx) || Number(p.dataset.max) || 3, my = Number(p.dataset.maxy) || Number(p.dataset.max) || 3;
    p.style.transform = `translate(${(dx * mag * mx).toFixed(2)}px, ${(dy * mag * my).toFixed(2)}px)`;
  });
};
const lookAt = (x, y) => { look = { x, y }; if (!queued) { queued = true; requestAnimationFrame(track); } };
addEventListener('pointermove', (e) => lookAt(e.clientX, e.clientY), { passive: true });
form.addEventListener('focusin', (e) => {
  if (!(e.target instanceof HTMLInputElement)) return;
  const r = e.target.getBoundingClientRect();
  lookAt(r.left + r.width * 0.4, r.top + r.height / 2);
});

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

track();
