const $ = s => document.querySelector(s);
const $$ = s => [...document.querySelectorAll(s)];
const state = {mode: 'audio', info: null, md: {}, selected: -1, cands: [], cfg: {}, badge: null, job: null,
               cut: 'none', trim: {start: 0, end: 0}, parts: []};

const fmtDur = s => { if (!s) return ''; s = Math.round(s); const m = Math.floor(s / 60), x = String(s % 60).padStart(2, '0');
  return m >= 60 ? `${Math.floor(m / 60)}:${String(m % 60).padStart(2, '0')}:${x}` : `${m}:${x}`; };
// like Windows Explorer: 1 MB = 1024 × 1024 bytes, three significant digits, cut off (not rounded)
const fmtSize = b => {
  const [unit, div] = b >= 1024 ** 3 ? ['GB', 1024 ** 3] : b >= 1024 ** 2 ? ['MB', 1024 ** 2] : ['KB', 1024];
  const v = b / div, d = v >= 100 ? 0 : v >= 10 ? 1 : 2, f = 10 ** d;
  return (Math.floor(v * f + 1e-9) / f).toFixed(d) + ' ' + unit;
};
const parseTime = s => {  // "1:02:03", "2:05.5", "90" -> seconds (NaN if not a time)
  s = String(s ?? '').trim().replace(',', '.');
  if (!/^\d+(:\d{1,2}){0,2}(\.\d+)?$/.test(s)) return NaN;
  return s.split(':').reduce((a, x) => a * 60 + parseFloat(x), 0);
};
const fmtTime = s => {  // seconds -> "m:ss" / "h:mm:ss" (+ tenths when not whole)
  const x = Math.round(Math.max(0, s) * 10) / 10, w = Math.floor(x), d = Math.round((x - w) * 10);
  return (w ? fmtDur(w) : '0:00') + (d ? '.' + d : '');
};
const esc = s => String(s ?? '').replace(/[&<>"]/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;'}[c]));

// texts set from code: remembered so that switching the language can redraw them
const LIVE = new Map();
const live = (el, fn) => { LIVE.set(el, fn); el.textContent = fn(); };

function showErr(el, key, detail, hint) {
  if (!key && !detail) { el.classList.add('hidden'); return; }
  el.innerHTML = esc(key ? t(key) : '') + (detail ? (key ? ': ' : '') + esc(detail) : '') + (hint ? `<small>${esc(t('update_hint'))}</small>` : '');
  el.classList.remove('hidden');
}

async function api(path, body) {
  const r = await fetch(path, body !== undefined ? {method: 'POST', headers: {'Content-Type': 'application/json', 'X-YTSaver': '1'}, body: JSON.stringify(body)} : {});
  const j = await r.json().catch(() => ({}));
  if (!r.ok) { const e = new Error(j.error || ''); e.key = j.error_key || 'err_bad_request'; throw e; }
  return j;
}

// ------------------------------------------------------------ settings ----
async function loadConfig() {
  state.cfg = await api('/api/config');
  LANG = state.cfg.lang || 'lt';
  $('#cookies').value = state.cfg.cookies || '';
  $('#discogsToken').value = state.cfg.discogs_token || '';
  applyI18n(); updateDest(); renderStatus(state.cfg); renderProto();
  $('#quit').classList.toggle('hidden', !!state.cfg.desktop);  // the window has its own ✕
  $('#zipWarn').classList.toggle('hidden', !state.cfg.from_temp);
  if (state.cfg.first_run && !state.cfg.from_temp) $('#firstRun').classList.remove('hidden');
}

// ------------------------------------------------------- updates / status ----
function renderStatus(s) {
  Object.assign(state.cfg, s);
  $('#ver').textContent = s.ytdlp_version; $('#appver').textContent = 'v' + s.app_version;
  const up = s.app_update, u = s.app_upd || {};
  $('#appUpd').classList.toggle('hidden', !up);
  if (up) $('#appUpdText').textContent = `${t('app_update')}: v${up.version}`;
  const working = ['checking', 'downloading', 'verifying', 'unpacking', 'restarting'].includes(u.stage);
  $('#appUpdGo').disabled = working;
  $('#appUpdState').textContent = u.stage === 'error' ? `${t('upd_error')}: ${u.error}`
    : working ? t('upd_' + u.stage) + (u.stage === 'downloading' ? ` ${u.percent || 0}%` : '') : '';
  if (s.update_result && !state.resultShown) {
    state.resultShown = true;
    $('#updResult').classList.toggle('warn', s.update_result !== 'ok');
    $('#updResultText').textContent = s.update_result === 'ok' ? `${t('upd_done')} v${s.app_version}` : t('upd_failed');
    $('#updResult').classList.remove('hidden');
  }
  live($('#discogsStatus'), () => s.discogs_error === 'token' ? t('discogs_bad') : '');
  $('#ytdlpUpd').classList.toggle('hidden', !s.ytdlp_ready);
  if (s.ytdlp_ready) $('#ytdlpUpdText').textContent = `${t('ytdlp_ready')} (${s.ytdlp_ready}) – ${t('ytdlp_ready2')}`;
  $('#ytdlpCheck').disabled = !!s.ytdlp_checking;
  $('#ytdlpStatus').textContent = s.ytdlp_checking ? t('checking') : s.ytdlp_error ? t('update_failed')
    : s.ytdlp_ready ? `→ ${s.ytdlp_ready}` : (state.checked ? t('up_to_date') : '');
}
async function pollStatus(until) {
  for (let i = 0; i < 200; i++) {
    const s = await api('/api/status').catch(() => null);
    if (s) renderStatus(s);
    if (s && until(s)) return s;
    await new Promise(r => setTimeout(r, 1500));
  }
}
$('#ytdlpCheck').onclick = async () => {
  renderStatus(await api('/api/ytdlp-update', {})); state.checked = true;
  pollStatus(s => !s.ytdlp_checking);
};
$$('.restart').forEach(b => b.onclick = async () => {
  await api('/api/restart', {}).catch(() => {});
  document.body.innerHTML = `<div class="wrap"><div class="card"><span class="spin"></span> ${esc(t('restart_now'))}…</div></div>`;
});
$('#appUpdNotes').onclick = () => api('/api/open-release', {});
$('#appUpdGo').onclick = async () => {
  if (!state.cfg.can_self_update) { api('/api/open-release', {}); return; }  // running from source / read-only folder
  if (state.cfg.busy && !confirm(t('upd_busy'))) return;
  renderStatus(await api('/api/app-update', {}));
  const s = await pollStatus(s => !['checking', 'downloading', 'verifying', 'unpacking'].includes((s.app_upd || {}).stage));
  if (s && s.app_upd.stage === 'restarting')
    document.body.innerHTML = `<div class="wrap"><div class="card"><span class="spin"></span> ${esc(t('upd_restarting'))}</div></div>`;
};
$('#updResultClose').onclick = () => $('#updResult').classList.add('hidden');
$('#discogsSave').onclick = async () => {
  const c = await api('/api/config', {discogs_token: $('#discogsToken').value}).catch(() => null);
  live($('#discogsStatus'), () => c ? (c.discogs_token ? t('discogs_saved') : t('discogs_removed')) : '');
};
$('#discogsHow').onclick = () => api('/api/open-url', {page: 'discogs'});
$('#openData').onclick = () => api('/api/open-data', {});
$('#mkShortcuts').onclick = async () => {
  const {created} = await api('/api/shortcuts', {}).catch(() => ({created: []}));
  live($('#appStatus'), () => created.length ? t('shortcuts_done') : t('shortcuts_failed'));
};
$('#rmShortcuts').onclick = async () => {
  if (!confirm(t('remove_confirm'))) return;
  const {removed} = await api('/api/shortcuts-remove', {}).catch(() => ({removed: []}));
  live($('#appStatus'), () => removed.length ? t('shortcuts_removed') : t('shortcuts_none'));
  state.cfg.protocol_on = false; renderProto();
};
// browser link: ytsaver:// registered in Windows + a bookmarklet that opens the current page with it
const BOOKMARKLET = "javascript:location.href='ytsaver://open?url='+encodeURIComponent(location.href)";
function renderProto() {
  const on = !!state.cfg.protocol_on;
  $('#protoOn').classList.toggle('hidden', on); $('#protoOff').classList.toggle('hidden', !on);
  $('#bmCopy').classList.toggle('hidden', !on);
  live($('#protoStatus'), () => on ? t('proto_done') : '');  // shown next to the heading while enabled
  $('#protoStatus').classList.add('status'); if (!on) live($('#bmStatus'), () => '');
}
async function setProto(on) {
  const r = await api('/api/protocol', {on}).catch(() => ({ok: false}));
  state.cfg.protocol_on = !!r.protocol_on; renderProto();
  if (on && !r.ok) { live($('#protoStatus'), () => t('proto_failed')); $('#protoStatus').classList.remove('status'); }
}
$('#protoOn').onclick = () => setProto(true);
$('#protoOff').onclick = () => setProto(false);
$('#bmCopy').onclick = async () => {
  try { await navigator.clipboard.writeText(BOOKMARKLET); }
  catch {
    const ta = Object.assign(document.createElement('textarea'), {value: BOOKMARKLET});
    document.body.append(ta); ta.select(); document.execCommand('copy'); ta.remove();
  }
  live($('#bmStatus'), () => t('bm_copied'));
};
async function firstRun(shortcuts) {
  $('#firstRun').classList.add('hidden');
  const {created} = await api('/api/first-run', {shortcuts}).catch(() => ({created: []}));
  if (shortcuts) live($('#appStatus'), () => created.length ? t('shortcuts_done') : t('shortcuts_failed'));
}
$('#frYes').onclick = () => firstRun(true);
$('#frNo').onclick = () => firstRun(false);
function updateDest() { $('#dest').value = state.cfg[state.mode + '_dir'] || ''; }
$$('.lang button').forEach(b => b.onclick = () => {
  LANG = b.dataset.lang; applyI18n(); renderBadge(); renderStatus(state.cfg); if (state.cands.length || state.info) renderCands();
  if (state.info) { renderTrim(); renderParts(); }
  LIVE.forEach((fn, el) => el.textContent = fn());
  api('/api/config', {lang: LANG});
});
$('#cookies').onchange = () => api('/api/config', {cookies: $('#cookies').value});
$('#quit').onclick = async () => {
  if (!confirm(t('quit_confirm'))) return;
  await api('/api/shutdown', {}).catch(() => {});
  document.body.innerHTML = `<div class="wrap"><div class="card">${esc(t('quit_done'))}</div></div>`;
};
$('#pickDest').onclick = async () => {
  $('#pickDest').disabled = true;
  try {
    const {path} = await api('/api/pick-folder', {kind: state.mode, current: $('#dest').value, title: t('pick_title')});
    if (path) { state.cfg[state.mode + '_dir'] = path; updateDest(); }
  } finally { $('#pickDest').disabled = false; }
};

// ------------------------------------------------------------ metadata ----
function setMd(md) {
  state.md = {...md};
  $$('[data-k]').forEach(i => i.value = md[i.dataset.k] ?? '');
  $('#coverImg').src = md.cover_data || md.cover_url || '';
}
function readMd() { $$('[data-k]').forEach(i => state.md[i.dataset.k] = i.value.trim()); return state.md; }
function setBadge(key, extra = '', warn = false) { state.badge = {key, extra, warn}; renderBadge(); }
function renderBadge() {
  const b = state.badge; if (!b) return;
  $('#matchBadge').className = 'badge' + (b.warn ? ' warn' : ''); $('#matchBadge').textContent = t(b.key) + b.extra;
}

function renderCands(list) {
  if (list) state.cands = list;
  const c = state.cands;
  $('#cands').innerHTML = c.length ? c.map((x, i) => `
    <div class="cand ${i === state.selected ? 'sel' : ''}" data-i="${i}">
      <img src="${esc(x.cover_thumb)}" alt="">
      <div><div class="t">${esc(x.title)} — ${esc(x.artist)}</div>
      <div class="d">${[x.album, x.year, x.genre, x.duration ? fmtDur(x.duration) : ''].filter(Boolean).map(esc).join(' · ')}</div></div>
      <div class="sc">${x.other_version ? `<span class="src ov">${esc(t('other_ver'))}</span> ` : ''}<span class="src">${esc(x.source)}</span><br>${x.score != null ? Math.round(x.score * 100) + '%' : ''}</div>
    </div>`).join('') : `<div class="muted">${esc(t('nothing_found'))}</div>`;
}
$('#cands').addEventListener('click', e => {
  const el = e.target.closest('.cand'); if (!el) return;
  const c = state.cands[+el.dataset.i]; state.selected = +el.dataset.i;
  const md = readMd();
  ['title', 'artist', 'album_artist', 'album', 'genre', 'year', 'track', 'track_total', 'disc', 'disc_total']
    .forEach(k => { md[k] = c[k] !== '' && c[k] != null ? String(c[k]) : ''; });
  if (c.cover_url) { md.cover_url = c.cover_url; delete md.cover_data; }
  setMd(md); renderCands(); setBadge('badge_applied', `${c.album} (${c.source})`);
});

// cover: file picker, drag & drop, paste
function useImageFile(file) {
  if (!file || !file.type.startsWith('image/')) { alert(t('err_image')); return; }
  const r = new FileReader();
  r.onload = () => { readMd(); state.md.cover_data = r.result; $('#coverImg').src = r.result; };
  r.readAsDataURL(file);
}
$('#coverFileBtn').onclick = () => $('#coverFile').click();
$('#coverBox').onclick = () => $('#coverFile').click();
$('#coverFile').onchange = e => { useImageFile(e.target.files[0]); e.target.value = ''; };
const box = $('#coverBox');
['dragenter', 'dragover'].forEach(ev => box.addEventListener(ev, e => { e.preventDefault(); box.classList.add('drag'); }));
['dragleave', 'drop'].forEach(ev => box.addEventListener(ev, e => { e.preventDefault(); box.classList.remove('drag'); }));
box.addEventListener('drop', e => useImageFile(e.dataTransfer.files[0]));
document.addEventListener('paste', e => {
  if (!state.info || state.mode !== 'audio') return;
  const item = [...(e.clipboardData?.items || [])].find(i => i.type.startsWith('image/'));
  if (item) { e.preventDefault(); useImageFile(item.getAsFile()); }
});
$('#coverYt').onclick = () => { readMd(); delete state.md.cover_data; state.md.cover_url = state.info.video.thumbnail; $('#coverImg').src = state.md.cover_url; };
$('#resetYt').onclick = () => { setMd(state.info.youtube_md); state.selected = -1; renderCands(); setBadge('badge_reset', '', true); };

// ------------------------------------------------------------- lookup -----
async function lookup() {
  const url = $('#url').value.trim(); if (!url) return;
  showErr($('#infoErr')); $('#go').disabled = true; $('#go').innerHTML = '<span class="spin"></span>';
  try {
    const j = await api('/api/info', {url});
    state.info = j; state.selected = j.matched ? 0 : -1;
    const v = j.video;
    $('#vThumb').src = v.thumbnail; $('#vTitle').textContent = v.title;
    const d = v.upload_date ? `${v.upload_date.slice(0, 4)}-${v.upload_date.slice(4, 6)}-${v.upload_date.slice(6)}` : '';
    $('#vMeta').textContent = [v.site !== 'Youtube' ? v.site : '', v.channel, fmtDur(v.duration), d].filter(Boolean).join(' · ');
    setMd(j.suggested); renderCands(j.candidates);
    $('#q').value = `${j.youtube_md.artist} - ${j.youtube_md.title}`.replace(/^ - /, '');
    if (j.matched) setBadge('badge_found', j.match_source);
    else if (j.partial) setBadge('badge_partial', `${j.partial_title} (${j.match_source})`, true);
    else setBadge('badge_none', '', true);
    $('#vName').value = v.title;
    $('#vHeight').innerHTML = `<option value="best">${esc(t('best'))}</option>` +
      j.heights.filter(h => h >= 144).map(h => `<option value="${h}">${h}p${h >= 2160 ? ' (4K)' : h >= 1440 ? ' (2K)' : ''}</option>`).join('');
    $('#noVideo').classList.toggle('hidden', j.has_video); $('#videoOpts').classList.toggle('hidden', !j.has_video);
    if (!j.has_video && state.mode === 'video') $('.tabs button[data-mode=audio]').click();
    initCut(j, url);
    $('#result').classList.remove('hidden'); $('#prog').classList.add('hidden'); showErr($('#dlErr'));
  } catch (e) { showErr($('#infoErr'), e.key, e.message, e.key === 'err_fetch'); }
  finally {
    $('#go').disabled = false; $('#go').textContent = t('search');
    if (state.again) { state.again = false; if ($('#url').value.trim() !== url) lookup(); }  // a link came in meanwhile
  }
}
$('#go').onclick = lookup;
$('#url').addEventListener('keydown', e => { if (e.key === 'Enter') lookup(); });
$('#url').addEventListener('paste', () => setTimeout(lookup, 50));

$('#qGo').onclick = async () => {
  const q = $('#q').value.trim(); if (!q) return;
  $('#qGo').innerHTML = '<span class="spin"></span>';
  try { const j = await api('/api/search?q=' + encodeURIComponent(q)); state.selected = -1; renderCands(j.candidates); }
  finally { $('#qGo').textContent = t('search'); }
};
$('#q').addEventListener('keydown', e => { if (e.key === 'Enter') $('#qGo').click(); });

$$('.tabs button[data-mode]').forEach(b => b.onclick = () => {
  state.mode = b.dataset.mode; $$('.tabs button[data-mode]').forEach(x => x.classList.toggle('on', x === b));
  $('#audioPanel').classList.toggle('hidden', state.mode !== 'audio');
  $('#videoPanel').classList.toggle('hidden', state.mode !== 'video');
  updateDest(); if (state.info) setCutMode(state.cut);
});

// ----------------------------------------------------- trim / split ----
// "t=90", "t=1m30s", "start=90" in a shared link -> start time in seconds (0 if none)
function linkStart(url) {
  try {
    const u = new URL(url), v = u.searchParams.get('t') || u.searchParams.get('start') || '';
    if (/^\d+(\.\d+)?s?$/.test(v)) return parseFloat(v);
    const m = v.match(/^(?:(\d+)h)?(?:(\d+)m)?(?:(\d+)s)?$/);
    return m ? (+m[1] || 0) * 3600 + (+m[2] || 0) * 60 + (+m[3] || 0) : 0;
  } catch { return 0; }
}
function setCutMode(mode) {
  const dur = state.info?.video.duration;
  if (mode === 'trim' && !dur) mode = 'none';
  state.cut = mode;
  $$('#cutMode button').forEach(b => b.classList.toggle('on', b.dataset.cut === mode));
  $('#trimBox').classList.toggle('hidden', mode !== 'trim');
  $('#splitBox').classList.toggle('hidden', mode !== 'split');
  $('#exactRow').classList.toggle('hidden', mode === 'none' || state.mode !== 'video');
  if (mode === 'split') {
    if (state.mode === 'audio' && !$('[data-k=album]').value.trim()) $('[data-k=album]').value = state.info.video.title;
    renderParts();
  }
}
$$('#cutMode button').forEach(b => b.onclick = () => setCutMode(b.dataset.cut));

function initCut(j, url) {
  const dur = Math.floor(j.video.duration || 0);
  state.parts = (j.chapters || []).map(p => ({...p, on: true}));
  $('#cutMode button[data-cut=trim]').disabled = !dur;
  $('#tlText').value = ''; live($('#tlStatus'), () => ''); $('#cutExact').checked = false;
  $('#tlBox').open = !state.parts.length;
  ['#rStart', '#rEnd'].forEach(s => $(s).max = dur);
  const st = Math.min(linkStart(url), Math.max(0, dur - 1));
  setTrim(st, dur);
  setCutMode('none');
}
function setTrim(start, end) {
  const dur = Math.floor(state.info?.video.duration || 0);
  start = Math.max(0, Math.min(start, dur)); end = Math.max(0, Math.min(end, dur));
  state.trim = {start, end};
  $('#rStart').value = start; $('#rEnd').value = end;
  $('#tStart').value = fmtTime(start); $('#tEnd').value = fmtTime(end);
  renderTrim();
}
function renderTrim() {
  const dur = state.info?.video.duration || 1, {start, end} = state.trim;
  $('#rSel').style.left = (start / dur * 100) + '%';
  $('#rSel').style.width = (Math.max(0, end - start) / dur * 100) + '%';
  const ok = end - start >= 0.5;
  $('#tLen').textContent = ok ? fmtTime(end - start) : t('cut_bad');
  $('#tLen').style.color = ok ? '' : '#ff8a8a';
}
$('#rStart').oninput = () => {  // the handles may not cross
  const s = Math.min(+$('#rStart').value, state.trim.end - 1);
  setTrim(s, state.trim.end);
};
$('#rEnd').oninput = () => setTrim(state.trim.start, Math.max(+$('#rEnd').value, state.trim.start + 1));
['#tStart', '#tEnd'].forEach(sel => $(sel).onchange = () => {
  const s = parseTime($('#tStart').value), e = parseTime($('#tEnd').value);
  setTrim(isNaN(s) ? state.trim.start : s, isNaN(e) ? state.trim.end : e);
});

function renderParts() {
  const p = state.parts, n = p.filter(x => x.on).length;
  $('#splitHint').textContent = p.length ? t('split_found').replace('%n', p.length) : t('split_none');
  $('#parts').innerHTML = p.length ? `<div class="part head"><input type="checkbox" id="partsAll" ${n === p.length ? 'checked' : ''}>
      <span>${esc(t('split_time'))}</span><span>${esc(t('f_artist'))}</span><span>${esc(t('f_title'))}</span></div>` +
    p.map((x, i) => `<div class="part ${x.on ? '' : 'off'}" data-i="${i}">
      <input type="checkbox" ${x.on ? 'checked' : ''}>
      <span class="tm">${fmtTime(x.start)} – ${x.end ? fmtTime(x.end) : '…'}</span>
      <input data-f="artist" value="${esc(x.artist)}"><input data-f="title" value="${esc(x.title)}"></div>`).join('') : '';
  $('#splitNote').textContent = p.length ? t(state.mode === 'audio' ? 'split_note_audio' : 'split_note_video')
    .replace('%n', n).replace('%f', (state.mode === 'audio' ? $('[data-k=album]').value : $('#vName').value).trim() || '…') : '';
}
$('#parts').addEventListener('change', e => {
  if (e.target.id === 'partsAll') { state.parts.forEach(x => x.on = e.target.checked); renderParts(); return; }
  const row = e.target.closest('.part[data-i]'); if (!row) return;
  const x = state.parts[+row.dataset.i];
  if (e.target.type === 'checkbox') { x.on = e.target.checked; renderParts(); }
  else x[e.target.dataset.f] = e.target.value.trim();
});
$('#tlUse').onclick = async () => {
  const text = $('#tlText').value.trim(); if (!text) return;
  const artist = state.mode === 'audio' ? ($('[data-k=album_artist]').value || $('[data-k=artist]').value) : state.info.video.channel;
  const {parts} = await api('/api/tracklist', {text, duration: state.info.video.duration, artist, channel: state.info.video.channel}).catch(() => ({parts: []}));
  if (!parts.length) { live($('#tlStatus'), () => t('tl_nothing')); return; }
  state.parts = parts.map(p => ({...p, on: true}));
  live($('#tlStatus'), () => t('tl_done').replace('%n', parts.length));
  renderParts();
};
// the cut options sent with a download (or an error key when they are not valid)
function cutOptions() {
  const o = state.mode === 'video' && state.cut !== 'none' ? {exact: $('#cutExact').checked} : {};
  if (state.cut === 'trim') {
    if (state.trim.end - state.trim.start < 0.5) return {error: 'cut_bad'};
    return {...o, trim: {...state.trim}, duration: state.info.video.duration};
  }
  if (state.cut === 'split') {
    const parts = state.parts.filter(x => x.on).map(({start, end, artist, title}) => ({start, end, artist, title}));
    return parts.length ? {...o, split: parts} : {error: 'split_empty'};
  }
  return o;
}

// ------------------------------------------------------------ download ----
$('#dl').onclick = async () => {
  const v = state.info.video, dest = $('#dest').value.trim();
  if (state.mode === 'video' && !state.info.has_video) return;
  const cut = cutOptions();
  if (cut.error) { showErr($('#dlErr'), cut.error); return; }
  const body = state.mode === 'audio'
    ? {url: v.url, mode: 'audio', dest, options: {audio_format: $('#audioFmt').value, ...cut}, metadata: readMd()}
    : {url: v.url, mode: 'video', dest, options: {height: $('#vHeight').value, compat: $('#vCompat').checked, ...cut},
       metadata: {title: $('#vName').value.trim() || v.title, artist: v.channel, album_artist: v.channel,
                  year: (v.upload_date || '').slice(0, 4), description: v.description, cover_url: v.thumbnail}};
  $('#dl').disabled = true; showErr($('#dlErr')); $('#prog').classList.remove('hidden'); $('#openFolder').classList.add('hidden');
  $('#bar').style.width = '0'; live($('#stage'), () => t('st_starting')); $('#stage').className = ''; $('#detail').textContent = '';
  try {
    const {job} = await api('/api/download', body); state.job = job;
    state.cfg[state.mode + '_dir'] = dest;
    while (true) {
      await new Promise(r => setTimeout(r, 600));
      const p = await api('/api/progress/' + job);
      $('#bar').style.width = (p.percent || 0) + '%'; live($('#stage'), () => t('st_' + p.stage));
      $('#detail').textContent = p.stage === 'downloading' ? [Math.round(p.percent || 0) + '%', p.detail].filter(Boolean).join(' · ')
        : p.stage === 'cutting' ? p.detail || '' : '';
      if (p.error) { const e = new Error(p.error); e.key = 'st_error'; throw e; }
      if (p.done) {
        $('#stage').className = 'done';
        live($('#stage'), () => p.count ? `${t('saved')}: ${p.filename} (${t('files')}: ${p.count})` : `${t('saved')}: ${p.filename}`);
        $('#detail').textContent = fmtSize(p.size); $('#openFolder').classList.remove('hidden');
        break;
      }
    }
  } catch (e) { showErr($('#dlErr'), e.key, e.message, true); $('#prog').classList.add('hidden'); }
  finally { $('#dl').disabled = false; }
};
$('#openFolder').onclick = () => api('/api/open-folder/' + state.job, {});

// a link handed over by a second start of the app or by the browser (ytsaver://)
window.openUrl = url => {
  $('#url').value = url; window.scrollTo(0, 0);
  if ($('#dl').disabled) return;  // a download is running: just leave the link in the box
  if ($('#go').disabled) state.again = true; else lookup();  // a lookup is running: look this one up next
};

loadConfig().then(() => {
  const u = new URLSearchParams(location.search).get('url');
  if (u) { history.replaceState(null, '', '/'); window.openUrl(u); }
  setTimeout(() => pollStatus(s => !s.ytdlp_checking), 4000);  // pick up the daily background check
});
