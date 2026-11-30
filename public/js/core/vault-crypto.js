// 암호 메모의 암호화. 브라우저(WebCrypto)에서만 처리하고, 서버에는 암호문(base64)만 보냅니다.
//   암호 → PBKDF2-SHA-256(메모마다 새 salt) → AES-256-GCM (저장할 때마다 새 iv)
const ITER = 600000;
const te = new TextEncoder();
const td = new TextDecoder();

const toB64 = (buf) => {
  const u = new Uint8Array(buf);
  let s = '';
  for (let i = 0; i < u.length; i += 0x8000) s += String.fromCharCode(...u.subarray(i, i + 0x8000));
  return btoa(s);
};
const fromB64 = (s) => Uint8Array.from(atob(s), (c) => c.charCodeAt(0));

// localhost 또는 https 에서만 WebCrypto 를 쓸 수 있습니다.
const cryptoAvailable = () => Boolean(globalThis.crypto && globalThis.crypto.subtle);

async function deriveKey(password, salt, iter) {
  const base = await crypto.subtle.importKey('raw', te.encode(String(password).normalize('NFC')), 'PBKDF2', false, ['deriveKey']);
  return crypto.subtle.deriveKey({ name: 'PBKDF2', hash: 'SHA-256', salt, iterations: iter },
    base, { name: 'AES-GCM', length: 256 }, false, ['encrypt', 'decrypt']);
}

async function encrypt(body, password) {
  const salt = crypto.getRandomValues(new Uint8Array(16));
  const iv = crypto.getRandomValues(new Uint8Array(12));
  const key = await deriveKey(password, salt, ITER);
  const data = await crypto.subtle.encrypt({ name: 'AES-GCM', iv }, key, te.encode(JSON.stringify({ body })));
  return { salt: toB64(salt), iv: toB64(iv), data: toB64(data), iter: ITER };
}

async function decrypt(rec, password) {
  try {
    const key = await deriveKey(password, fromB64(rec.salt), rec.iter);
    const plain = await crypto.subtle.decrypt({ name: 'AES-GCM', iv: fromB64(rec.iv) }, key, fromB64(rec.data));
    return JSON.parse(td.decode(plain)).body;
  } catch (e) {
    throw new Error('암호가 맞지 않아요');   // GCM 검증 실패 = 틀린 암호(또는 손상된 데이터)
  }
}

export { cryptoAvailable, decrypt, encrypt };
