/* MOODIFY - shared helpers, AJAX page navigation, library actions.
 * The page swaps only <main id="app-main">, so the bottom player (and its <audio>)
 * is never destroyed while you browse. */
window.Moodify = (function () {
  const liked = new Set(JSON.parse(document.getElementById('liked-ids').textContent || '[]'));
  const hooks = [];
  const $ = (id) => document.getElementById(id);

  const csrf = () => document.querySelector('meta[name="csrf-token"]').content;
  const esc = (s) => String(s == null ? '' : s).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const fmt = (sec) => { sec = Math.max(0, Math.floor(sec || 0)); return Math.floor(sec / 60) + ':' + String(sec % 60).padStart(2, '0'); };

  async function api(url, opts = {}) {
    const o = Object.assign({ method: 'GET', credentials: 'same-origin', headers: {} }, opts);
    o.headers = Object.assign({ 'X-Requested-With': 'XMLHttpRequest' }, o.headers);
    if (o.body && typeof o.body !== 'string') o.body = JSON.stringify(o.body);
    if (o.method !== 'GET') { o.headers['X-CSRFToken'] = csrf(); o.headers['Content-Type'] = 'application/json'; }
    const res = await fetch(url, o);
    let data = null;
    try { data = await res.json(); } catch (e) { /* not JSON */ }
    if (!res.ok) { const err = new Error((data && data.error) || 'Request failed (' + res.status + ')'); err.status = res.status; throw err; }
    return data;
  }

  function toast(msg, kind) {
    const t = document.createElement('div');
    t.className = 'm-toast ' + (kind || 'ok'); t.textContent = msg;
    $('toast-stack').appendChild(t);
    setTimeout(() => t.remove(), 3200);
  }

  function onPage(fn) { hooks.push(fn); }
  function runPage() { hooks.forEach((fn) => { try { fn(); } catch (e) { console.error(e); } }); }

  function syncLikes() {
    document.querySelectorAll('.like-btn').forEach((btn) => {
      const on = btn.dataset.id && liked.has(Number(btn.dataset.id));
      btn.classList.toggle('liked', !!on);
      const i = btn.querySelector('i'); if (i) i.className = on ? 'bi bi-heart-fill' : 'bi bi-heart';
    });
  }
  onPage(syncLikes);

  /* Same markup as templates/partials/song_row.html, for rows built in JS. */
  function songRowHTML(s, o) {
    o = o || {};
    const cover = '<div class="cover g' + (s.id % 6) + '">' + (s.cover ? '<img src="' + esc(s.cover) + '" alt="" loading="lazy" onerror="this.remove()">' : '') + '</div>';
    const actions = o.addHere
      ? '<button class="icon-btn" data-add-here data-id="' + s.id + '" title="Add to this playlist" aria-label="Add"><i class="bi bi-plus-circle"></i></button>'
      : '<button class="icon-btn like-btn" data-action="like" data-id="' + s.id + '" aria-label="Like"><i class="bi bi-heart"></i></button>' +
        '<button class="icon-btn" data-action="add-to-playlist" data-id="' + s.id + '" aria-label="Add to playlist" title="Add to playlist"><i class="bi bi-plus-circle"></i></button>';
    return '<div class="song-row" data-song="' + esc(JSON.stringify(s)) + '" data-song-id="' + s.id + '">' +
      '<div class="sr-index"><span class="num">' + (o.idx || '') + '</span><i class="bi bi-play-fill"></i><span class="eq"><i></i><i></i><i></i></span></div>' +
      '<div class="sr-main">' + cover + '<div class="sr-text"><div class="sr-title">' + esc(s.title) + '</div><div class="sr-artist">' + esc(s.artist) + '</div></div></div>' +
      '<div class="sr-album d-none d-md-block">' + esc(s.album || '—') + '</div>' +
      '<div class="sr-tags d-none d-lg-block">' + (s.moods || []).slice(0, 2).map((m) => '<span class="tag">' + esc(m) + '</span>').join('') + '</div>' +
      '<div class="sr-actions">' + actions + '</div><div class="sr-time">' + fmt(s.duration) + '</div></div>';
  }

  /* ---------- AJAX navigation ---------- */
  let navToken = 0;
  async function navigate(url, opts) {
    opts = Object.assign({ push: true }, opts);
    const token = ++navToken, main = $('app-main');
    main.classList.add('app-main-loading');
    try {
      const res = await fetch(url, { headers: { 'X-Requested-With': 'XMLHttpRequest' }, credentials: 'same-origin' });
      if (!(res.headers.get('content-type') || '').includes('text/html')) { location.href = url; return; }
      const html = await res.text();
      if (token !== navToken) return;
      const doc = new DOMParser().parseFromString(html, 'text/html');
      const next = doc.getElementById('app-main');
      if (!next) { location.href = res.url || url; return; } // login page etc.
      main.innerHTML = next.innerHTML;
      document.title = doc.title;
      doc.querySelectorAll('.side-nav .nav-link').forEach((n) => {
        const cur = document.querySelector('.side-nav .nav-link[data-nav="' + n.dataset.nav + '"]');
        if (cur) cur.classList.toggle('active', n.classList.contains('active'));
      });
      const newCsrf = doc.querySelector('meta[name="csrf-token"]');
      if (newCsrf) document.querySelector('meta[name="csrf-token"]').content = newCsrf.content;
      const finalUrl = res.url || url;
      if (opts.replace) history.replaceState({}, '', finalUrl); else if (opts.push) history.pushState({}, '', finalUrl);
      if (!opts.keepScroll) window.scrollTo(0, 0);
      document.body.classList.remove('sidebar-open');
      runPage();
    } catch (e) { location.href = url; } finally { main.classList.remove('app-main-loading'); }
  }

  document.addEventListener('click', (e) => {
    if (e.defaultPrevented || e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
    const a = e.target.closest('a[href]');
    if (!a || a.target || a.hasAttribute('download') || a.closest('[data-no-ajax]')) return;
    const href = a.getAttribute('href');
    if (href.startsWith('#') || href.startsWith('mailto:')) return;
    const url = new URL(a.href, location.href);
    if (url.origin !== location.origin) return;
    if (/^\/(admin|media|static|logout|login|register|forgot-password|reset)(\/|$)/.test(url.pathname)) return;
    e.preventDefault();
    navigate(url.href);
  });
  window.addEventListener('popstate', () => navigate(location.href, { push: false, keepScroll: true }));

  document.addEventListener('submit', (e) => {
    const form = e.target;
    if (form.classList.contains('needs-validation') && !form.checkValidity()) {
      e.preventDefault(); form.classList.add('was-validated'); form.reportValidity(); return;
    }
    if (form.hasAttribute('data-ajax-form')) {
      e.preventDefault();
      const p = new URLSearchParams();
      new FormData(form).forEach((v, k) => { if (String(v).trim()) p.append(k, String(v).trim()); });
      navigate(new URL(form.getAttribute('action'), location.href).pathname + (p.toString() ? '?' + p : ''));
    }
  });
  document.addEventListener('change', (e) => {
    const f = e.target.closest('.filters'); if (f) f.closest('form').requestSubmit();
  });

  document.addEventListener('click', (e) => {
    const t = e.target.closest('[data-toggle-password]'); if (!t) return;
    const input = t.parentElement.querySelector('input'); const show = input.type === 'password';
    input.type = show ? 'text' : 'password';
    t.querySelector('i').className = show ? 'bi bi-eye-slash' : 'bi bi-eye';
  });

  /* ---------- sidebar (mobile) ---------- */
  document.addEventListener('click', (e) => {
    if (e.target.closest('#sidebar-toggle')) document.body.classList.toggle('sidebar-open');
    else if (e.target.id === 'sidebar-backdrop' || e.target.closest('.side-nav a')) document.body.classList.remove('sidebar-open');
  });

  /* ---------- playlist picker modal ---------- */
  let pmSong = null;
  const modalEl = $('playlist-modal');
  const modal = () => bootstrap.Modal.getOrCreateInstance(modalEl);
  async function openPlaylistModal(songId) {
    pmSong = songId;
    const list = $('playlist-modal-list'); list.innerHTML = '<div class="hint">Loading…</div>'; modal().show();
    try {
      const d = await api('/api/playlists/?song=' + songId);
      list.innerHTML = d.results.length ? d.results.map((p) =>
        '<button type="button" class="pm-item' + (p.has_song ? ' has' : '') + '" data-pl="' + p.id + '"><i class="bi bi-music-note-list"></i>' + esc(p.name) +
        '<small>' + (p.has_song ? 'Already added' : p.count + ' songs') + '</small></button>').join('') : '<div class="hint">No playlists yet. Create one below.</div>';
    } catch (err) { list.innerHTML = '<div class="field-error">' + esc(err.message) + '</div>'; }
  }
  async function addToPlaylist(plId) {
    try {
      const r = await api('/api/playlists/' + plId + '/songs/', { method: 'POST', body: { song_id: pmSong } });
      toast(r.added ? 'Added to “' + r.playlist + '”' : 'Already in “' + r.playlist + '”'); modal().hide();
    } catch (err) { toast(err.message, 'err'); }
  }
  modalEl.addEventListener('click', (e) => { const b = e.target.closest('.pm-item'); if (b) addToPlaylist(b.dataset.pl); });
  $('playlist-modal-new').addEventListener('submit', async (e) => {
    e.preventDefault();
    const name = e.target.name.value.trim(); if (!name) return;
    try { const p = await api('/api/playlists/', { method: 'POST', body: { name } }); e.target.reset(); await addToPlaylist(p.id); }
    catch (err) { toast(err.message, 'err'); }
  });

  /* ---------- data-action buttons ---------- */
  const LIB_PAIRS = { follow_artist: 'unfollow_artist', unfollow_artist: 'follow_artist', save_album: 'unsave_album', unsave_album: 'save_album' };
  const LIB_LABELS = { follow_artist: 'Follow', unfollow_artist: 'Following', save_album: 'Save', unsave_album: 'Saved' };

  document.addEventListener('click', async (e) => {
    const lib = e.target.closest('[data-lib]');
    if (lib) {
      const action = lib.dataset.lib;
      try {
        await api('/api/library/', { method: 'POST', body: { action, id: Number(lib.dataset.id) } });
        const item = lib.closest('[data-lib-item]');
        if (lib.hasAttribute('data-remove-item') && item) { item.remove(); toast('Removed from your library'); return; }
        const next = LIB_PAIRS[action]; lib.dataset.lib = next;
        const label = lib.querySelector('[data-label]'); if (label) label.textContent = LIB_LABELS[next];
        toast(action.startsWith('un') ? 'Removed from your library' : 'Added to your library');
      } catch (err) { toast(err.message, 'err'); }
      return;
    }
    const btn = e.target.closest('[data-action]'); if (!btn) return;
    const action = btn.dataset.action, id = Number(btn.dataset.id);
    if (action === 'like') {
      if (!id) { toast('Play a song first', 'err'); return; }
      const was = liked.has(id);
      try {
        await api('/api/library/', { method: 'POST', body: { action: was ? 'unlike' : 'like', id } });
        was ? liked.delete(id) : liked.add(id); syncLikes();
        toast(was ? 'Removed from Liked Songs' : 'Added to Liked Songs');
        const row = btn.closest('[data-liked-list] .song-row'); if (was && row) row.remove();
      } catch (err) { toast(err.message, 'err'); }
    } else if (action === 'add-to-playlist') {
      openPlaylistModal(id);
    } else if (action === 'remove-from-playlist') {
      try {
        await api('/api/playlists/' + btn.dataset.playlist + '/songs/', { method: 'DELETE', body: { song_id: id } });
        btn.closest('.song-row').remove(); toast('Removed from playlist');
      } catch (err) { toast(err.message, 'err'); }
    } else if (action === 'play-all') {
      const box = btn.closest('[data-queue]') || document.querySelector('#app-main [data-queue]');
      if (box && window.MoodifyPlayer) window.MoodifyPlayer.playAll(box);
    }
  });

  /* ---------- playlist page: search & add songs ---------- */
  onPage(() => {
    const panel = $('pl-add-panel'); if (!panel) return;
    const input = $('pl-add-input'), results = $('pl-add-results'); let timer;
    input.addEventListener('input', () => { clearTimeout(timer); timer = setTimeout(run, 250); });
    async function run() {
      const q = input.value.trim(); if (!q) { results.innerHTML = ''; return; }
      try {
        const d = await api('/api/songs/?limit=10&q=' + encodeURIComponent(q));
        results.innerHTML = d.results.length ? d.results.map((s, i) => songRowHTML(s, { idx: i + 1, addHere: true })).join('') : '<div class="empty">No songs found.</div>';
      } catch (err) { results.innerHTML = '<div class="field-error">' + esc(err.message) + '</div>'; }
    }
    results.addEventListener('click', async (e) => {
      const b = e.target.closest('[data-add-here]'); if (!b) return;
      e.stopPropagation();
      try {
        await api('/api/playlists/' + panel.dataset.playlist + '/songs/', { method: 'POST', body: { song_id: Number(b.dataset.id) } });
        b.disabled = true; b.innerHTML = '<i class="bi bi-check-lg"></i>'; toast('Song added');
        const res = await fetch(location.href, { credentials: 'same-origin' });
        const doc = new DOMParser().parseFromString(await res.text(), 'text/html');
        const fresh = doc.querySelector('#app-main section[data-queue]'), cur = document.querySelector('#app-main section[data-queue]');
        if (fresh && cur) { cur.innerHTML = fresh.innerHTML; syncLikes(); if (window.MoodifyPlayer) window.MoodifyPlayer.mark(); }
      } catch (err) { toast(err.message, 'err'); }
    });
  });

  document.addEventListener('DOMContentLoaded', runPage);
  return { api, toast, esc, fmt, onPage, syncLikes, songRowHTML, navigate, liked };
})();
