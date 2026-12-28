const form = document.getElementById('loginForm');
const errorEl = document.getElementById('loginError');
const codeRow = document.getElementById('codeRow');
const btn = document.getElementById('loginBtn');
const pw = document.getElementById('loginPw');
const eye = document.getElementById('pwToggle');
const caps = document.getElementById('capsHint');

const box = document.getElementById('pwBox');
const mask = document.getElementById('pwMask');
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
    const dist = Math.hypot(dx, dy) || 1, max = Number(p.dataset.max) || 3;
    const k = Math.min(max, dist / 14) / dist;
    p.style.transform = `translate(${(dx * k).toFixed(2)}px, ${(dy * k).toFixed(2)}px)`;
  });
};
const lookAt = (x, y) => { look = { x, y }; if (!queued) { queued = true; requestAnimationFrame(track); } };
addEventListener('pointermove', (e) => lookAt(e.clientX, e.clientY), { passive: true });
form.addEventListener('focusin', (e) => {
  if (!(e.target instanceof HTMLInputElement)) return;
  const r = e.target.getBoundingClientRect();
  lookAt(r.left + r.width * 0.4, r.top + r.height / 2);
});

// 비밀번호 글자 수만큼 눈동자를 그려요 (칸을 넘으면 마지막 글자 쪽만 보여요)
const EYE = '<svg viewBox="-8 -8 16 16"><circle r="7" fill="#fff"/><g class="pupil" data-max="2.6"><circle r="3.6" fill="#2A1260"/><circle cx="-1.1" cy="-1.3" r="1.1" fill="#fff"/></g></svg>';
const renderMask = () => {
  if (box.classList.contains('is-shown')) return;
  const room = Math.max(1, Math.floor((box.clientWidth - 72) / 20));
  mask.innerHTML = EYE.repeat(Math.min(pw.value.length, room));
  track();
};
pw.addEventListener('input', renderMask);
addEventListener('resize', renderMask);

eye.addEventListener('click', () => {
  const show = pw.type === 'password';
  box.classList.toggle('is-shown', show);
  squad.classList.toggle('is-shy', show);       // 보지 않으려고 뒤돌아요
  squad.classList.remove('flip'); void squad.offsetWidth; squad.classList.add('flip');
  setTimeout(() => squad.classList.remove('flip'), 900);
  if (!show) renderMask();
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
  if (codeRow.hidden) { form.password.value = ''; renderMask(); form.password.focus(); }
});

track();
