const form = document.getElementById('loginForm');
const errorEl = document.getElementById('loginError');
const codeRow = document.getElementById('codeRow');
const btn = document.getElementById('loginBtn');
const pw = document.getElementById('loginPw');
const eye = document.getElementById('pwToggle');
const caps = document.getElementById('capsHint');

const box = document.getElementById('pwBox');

eye.addEventListener('click', () => {
  const show = pw.type === 'password';
  box.classList.toggle('is-shown', show);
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

