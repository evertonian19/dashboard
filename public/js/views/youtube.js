// Menu 15: 유튜브 — 음원 + 상세내용을 입력하면 기본 영상과 합쳐 채널에 올리고 가사를 자막으로 등록
import { api } from '../core/api.js';
import { $, esc, fill, toast } from '../core/dom.js';
import { icon } from '../core/icons.js';
import { every } from '../core/state.js';

let st = null;
let songs = [];
let audioId = '';
let audioName = '';

const raw = (path, file) => api(path + (path.includes('?') ? '&' : '?') + 'name=' + encodeURIComponent(file.name), { method: 'POST', body: file, headers: { 'Content-Type': 'application/octet-stream' } });
const postJson = (path, body) => api(path, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });

function renderYouTube(menu) {
  return `
    <header class="page-head">
      <div>
        <p class="eyebrow">${esc(menu.label)}</p>
        <h1 class="page-title">${esc(menu.label)}</h1>
        <p class="page-desc">음원과 상세내용을 넣으면 기본 영상(프로필 영상)과 합쳐 내 채널에 올리고, 가사를 자막으로 등록해요.</p>
      </div>
    </header>
    <div class="yt-grid">
      <section class="card yt-card"><div class="card-head"><h2 class="card-title">연결 설정</h2></div><div id="ytSetup"><p class="empty-inline">불러오는 중…</p></div></section>
      <section class="card yt-card"><div class="card-head"><h2 class="card-title">업로드</h2></div><div id="ytForm"></div></section>
      <section class="card yt-card yt-wide"><div class="card-head"><h2 class="card-title">진행 · 결과</h2></div><div id="ytJobs"><p class="empty-inline">아직 올린 영상이 없어요.</p></div></section>
    </div>`;
}

const step = (ok, text) => `<li class="yt-step ${ok ? 'ok' : ''}"><span>${ok ? '✔' : '○'}</span>${text}</li>`;

function setupHtml() {
  const s = st;
  return `
    <ul class="yt-steps">
      ${step(s.ffmpeg, '서버 ffmpeg (영상 합성)')}
      ${step(s.configured, 'Google OAuth 클라이언트 저장')}
      ${step(s.connected, s.connected ? `채널 연결됨${s.channel ? ': ' + esc(s.channel) : ''}` : '유튜브 채널 연결')}
      ${step(s.base_video, s.base_video ? `기본 영상 등록됨 (${(s.base_size / 1048576).toFixed(1)}MB)` : '기본 영상(프로필 영상) 등록')}
    </ul>
    <details class="yt-details" ${s.configured ? '' : 'open'}>
      <summary>Google OAuth 클라이언트 (처음 한 번)</summary>
      <p class="muted yt-help">Google Cloud Console → API 및 서비스 → YouTube Data API v3 사용 설정 → OAuth 클라이언트 ID(웹 애플리케이션) 만들기. 승인된 리디렉션 URI에 아래 주소를 그대로 넣으세요.</p>
      <label class="yt-label">리디렉션 URI<input id="ytRedirect" value="${esc(s.redirect_uri)}" autocomplete="off"></label>
      <label class="yt-label">클라이언트 ID<input id="ytCid" value="${esc(s.client_id)}" autocomplete="off"></label>
      <label class="yt-label">클라이언트 시크릿<input id="ytSecret" type="password" placeholder="${s.configured ? '저장됨 (바꿀 때만 입력)' : ''}" autocomplete="new-password"></label>
      <button class="btn btn-soft btn-sm" type="button" id="ytSave">저장</button>
    </details>
    <div class="yt-actions">
      ${s.configured ? (s.connected
    ? '<button class="btn btn-soft btn-sm" type="button" id="ytDisc">연결 해제</button>'
    : '<a class="btn btn-primary btn-sm" href="/api/youtube/auth">유튜브 채널 연결</a>') : ''}
      <button class="btn btn-soft btn-sm" type="button" id="ytBase">${icon('upload')} 기본 영상 ${s.base_video ? '바꾸기' : '올리기'}</button>
    </div>`;
}

function formHtml() {
  const opts = songs.map((x, i) => `<option value="${i}">${esc(x.day)} · ${esc(x.title)}</option>`).join('');
  return `
    <label class="yt-label">Suno 곡에서 불러오기
      <select id="ytSong"><option value="">직접 입력</option>${opts}</select></label>
    <div class="yt-row"><button class="btn btn-soft btn-sm" type="button" id="ytAudioBtn">${icon('upload')} 음원 파일 선택</button>
      <span class="muted" id="ytAudioName">${esc(audioName) || 'mp3, wav, m4a, flac'}</span></div>
    <label class="yt-label">제목<input id="ytTitle" maxlength="100" autocomplete="off"></label>
    <label class="yt-label">설명<textarea id="ytDesc" rows="4"></textarea></label>
    <label class="yt-label">태그 (쉼표로 구분)<input id="ytTags" autocomplete="off"></label>
    <label class="yt-label">가사 (자막으로 올라가요)<textarea id="ytLyrics" rows="8"></textarea>
      <span class="muted yt-help">시간을 직접 맞추려면 줄 앞에 [00:12] 처럼 적으세요. 없으면 곡 길이에 맞춰 줄 수만큼 고르게 나눠요. [Verse] 같은 구간 표시는 자막에서 빠져요.</span></label>
    <div class="yt-row">
      <label class="yt-inline">공개 범위<select id="ytPrivacy"><option value="public">공개</option><option value="unlisted">일부 공개</option><option value="private">비공개</option></select></label>
      <label class="yt-inline">언어<select id="ytLang"><option value="ko">한국어</option><option value="en">English</option></select></label>
      <label class="yt-inline"><input type="checkbox" id="ytCaps" checked> 자막 올리기</label>
    </div>
    <button class="btn btn-primary" type="button" id="ytGo">${icon('upload')} 유튜브에 올리기</button>`;
}

const STATE = { running: '진행 중', done: '완료', error: '실패' };
function jobsHtml() {
  const jobs = st.jobs || [];
  if (!jobs.length) return '<p class="empty-inline">아직 올린 영상이 없어요.</p>';
  return jobs.map((j) => `
    <div class="yt-job ${j.state}">
      <div><strong>${esc(j.title)}</strong> <span class="yt-badge ${j.state}">${STATE[j.state] || j.state}</span></div>
      <p class="muted">${esc(j.step || '')}${j.url ? ` · <a href="${esc(j.url)}" target="_blank" rel="noopener">${esc(j.url)}</a>` : ''}</p>
      ${j.error ? `<p class="yt-err">${esc(j.error)}</p>` : ''}
      ${j.caption_error ? `<p class="yt-err">자막: ${esc(j.caption_error)}</p>` : ''}
    </div>`).join('');
}

async function refresh() {
  try { st = await api('/youtube/status'); } catch (e) { fill('#ytSetup', `<p class="empty-inline">${esc(e.message)}</p>`); return; }
  const open = $('.yt-details')?.open;
  fill('#ytSetup', setupHtml());
  const d = $('.yt-details'); if (d && open !== undefined) d.open = open || !st.configured;
  fill('#ytJobs', jobsHtml());
}

function pick(accept, cb) {
  const input = document.createElement('input');
  input.type = 'file'; input.accept = accept;
  input.addEventListener('change', () => { if (input.files[0]) cb(input.files[0]); });
  input.click();
}

async function mountYouTube() {
  await refresh();
  fill('#ytForm', formHtml());
  api('/songs').then((r) => { songs = r.songs || []; const sel = $('#ytSong'); if (sel) sel.innerHTML = '<option value="">직접 입력</option>' + songs.map((x, i) => `<option value="${i}">${esc(x.day)} · ${esc(x.title)}</option>`).join(''); }).catch(() => {});
  every(3000, () => { if ((st?.jobs || []).some((j) => j.state === 'running')) refresh(); });
  const root = $('.yt-grid');
  root.addEventListener('change', (ev) => {
    if (ev.target.id !== 'ytSong') return;
    const s = songs[ev.target.value];
    if (!s) return;
    const d = s.detail || {};
    $('#ytTitle').value = s.title;
    $('#ytLyrics').value = s.lyrics;
    $('#ytDesc').value = [s.concept, '', `장르: ${s.genre}`, d.bpm ? `BPM: ${d.bpm}` : '', d.mood ? `느낌: ${d.mood}` : '', '', 'Made with Suno'].filter((x, i, a) => x || a[i - 1] !== '').join('\n').trim();
    $('#ytTags').value = [s.genre, 'Suno', 'AI music'].join(', ');
  });
  root.addEventListener('click', async (ev) => {
    const id = ev.target.closest('button')?.id;
    try {
      if (id === 'ytSave') {
        st = await postJson('/youtube/config', { client_id: $('#ytCid').value, client_secret: $('#ytSecret').value, redirect_uri: $('#ytRedirect').value });
        toast('저장했어요'); await refresh();
      } else if (id === 'ytDisc') {
        if (confirm('유튜브 연결을 해제할까요?')) { st = await postJson('/youtube/disconnect', {}); await refresh(); }
      } else if (id === 'ytBase') {
        pick('video/*', async (f) => { toast('기본 영상을 올리는 중…'); st = await raw('/youtube/base', f); toast('기본 영상을 등록했어요'); await refresh(); });
      } else if (id === 'ytAudioBtn') {
        pick('audio/*,.mp3,.wav,.m4a,.flac', async (f) => {
          try { toast('음원을 올리는 중…'); const r = await raw('/youtube/audio', f); audioId = r.audio_id; audioName = f.name; $('#ytAudioName').textContent = f.name; if (!$('#ytTitle').value) $('#ytTitle').value = f.name.replace(/\.[^.]+$/, ''); toast('음원을 올렸어요'); } catch (e) { toast(e.message, true); }
        });
      } else if (id === 'ytGo') {
        if (!audioId) return toast('음원 파일을 먼저 선택해 주세요', true);
        const privacy = $('#ytPrivacy').value;
        if (privacy === 'public' && !confirm('공개로 바로 올라가요. 계속할까요?')) return undefined;
        await postJson('/youtube/upload', { audio_id: audioId, title: $('#ytTitle').value, description: $('#ytDesc').value, tags: $('#ytTags').value, lyrics: $('#ytLyrics').value, privacy, language: $('#ytLang').value, captions: $('#ytCaps').checked });
        audioId = ''; audioName = ''; $('#ytAudioName').textContent = 'mp3, wav, m4a, flac';
        toast('업로드를 시작했어요'); await refresh();
      }
    } catch (e) { toast(e.message, true); }
    return undefined;
  });
}

export { mountYouTube, renderYouTube };
