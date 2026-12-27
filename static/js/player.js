/* MOODIFY - persistent HTML5 audio player.
 * Lives outside <main>, so navigation never interrupts playback. State (queue, position,
 * volume, shuffle, repeat) is also saved in localStorage so a full page reload restores it. */
(function () {
  const M = window.Moodify;
  const $ = (id) => document.getElementById(id);
  const audio = $('audio'), playBtn = $('pl-play'), seek = $('pl-seek'), vol = $('pl-volume');
  const KEY = 'moodify_player_v3';

  let queue = [], index = -1, shuffle = false, repeat = 'off', counted = false, dragging = false, lastSave = 0;

  /* ----- engines: HTML5 <audio> for local files, Spotify Web Playback SDK for songs with a spotify_uri ----- */
  let engine = 'html5';                 // which engine owns the current song: 'html5' | 'spotify'
  let sp = { paused: true, pos: 0, dur: 0, at: 0 };   // last known Spotify state (pos/dur in ms)
  let spLoaded = false, spStartedAt = 0, spEndHandled = false, loadToken = 0, spTicker = null;
  const SP = () => window.MoodifySpotify || null;
  const spCfg = () => window.MOODIFY_SPOTIFY || null;
  const canSpotify = (s) => !!(s && s.spotify_uri && spCfg() && spCfg().connected && spCfg().premium);
  const spNow = () => (sp.paused ? sp.pos : sp.pos + (Date.now() - sp.at));
  const isPlaying = () => (engine === 'spotify' ? spLoaded && !sp.paused : !audio.paused);
  const curTime = () => (engine === 'spotify' ? Math.min(spNow(), sp.dur || Infinity) / 1000 : audio.currentTime || 0);

  const current = () => queue[index] || null;
  const fill = (el, pct) => el.style.setProperty('--fill', pct + '%');

  function save(force) {
    const now = Date.now();
    if (!force && now - lastSave < 1000) return; lastSave = now;
    try { localStorage.setItem(KEY, JSON.stringify({ queue, index, shuffle, repeat, time: curTime(), volume: audio.volume, muted: audio.muted })); } catch (e) { /* storage blocked */ }
  }

  function totalDuration() {
    if (engine === 'spotify' && sp.dur > 0) return sp.dur / 1000;
    return isFinite(audio.duration) && audio.duration > 0 ? audio.duration : ((current() || {}).duration || 0);
  }

  function updateSong(s) {
    $('pl-title').textContent = s ? s.title : 'Nothing playing';
    $('pl-artist').textContent = s ? s.artist : 'Pick a song to start';
    const cover = $('pl-cover');
    cover.className = 'pl-cover cover g' + (s ? s.id % 6 : 0);
    cover.innerHTML = s && s.cover ? '<img src="' + M.esc(s.cover) + '" alt="" onerror="this.remove()">' : '<i class="bi bi-music-note-beamed"></i>';
    $('pl-like').dataset.id = s ? s.id : '';
    $('pl-total').textContent = M.fmt(s ? s.duration : 0);
    M.syncLikes();
    if ('mediaSession' in navigator && s) {
      navigator.mediaSession.metadata = new MediaMetadata({ title: s.title, artist: s.artist, album: s.album || '', artwork: s.cover ? [{ src: s.cover }] : [] });
    }
  }

  function renderProgress() {
    if (dragging) return;
    const d = totalDuration(), t = curTime();
    const pct = d ? Math.min(100, (t / d) * 100) : 0;
    seek.value = pct * 10; fill(seek, pct); $('pl-current').textContent = M.fmt(t);
  }

  function syncTicker() {
    const need = engine === 'spotify' && spLoaded && !sp.paused;
    if (need && !spTicker) spTicker = setInterval(() => { renderProgress(); save(false); }, 500);
    else if (!need && spTicker) { clearInterval(spTicker); spTicker = null; }
  }

  function setPlayingState() {
    const playing = isPlaying();
    syncTicker();
    $('player').classList.toggle('is-playing', playing);
    playBtn.innerHTML = '<i class="bi bi-' + (playing ? 'pause-fill' : 'play-fill') + '"></i>';
    playBtn.title = playBtn.ariaLabel = playing ? 'Pause' : 'Play';
    mark();
  }

  function mark() {
    const id = current() ? current().id : null;
    document.querySelectorAll('[data-song]').forEach((el) => {
      const on = id !== null && Number(el.dataset.songId) === id;
      el.classList.toggle('playing', on);
      el.classList.toggle('is-active', on && isPlaying());
    });
  }

  function loadSong(i, opts) {
    opts = Object.assign({ autoplay: true, time: 0 }, opts);
    const s = queue[i]; if (!s) return;
    index = i; counted = false; spEndHandled = false; updateSong(s);
    seek.value = 0; fill(seek, 0); $('pl-current').textContent = '0:00';
    const token = ++loadToken;

    // Prevent previous song from continuing: halt and detach immediately
    audio.pause();
    audio.removeAttribute('src');
    audio.load();

    if (canSpotify(s)) { engine = 'spotify'; startSpotify(s, opts, token); return; }

    if (engine === 'spotify' && SP()) SP().pause();   // leaving Spotify for local audio
    engine = 'html5'; spLoaded = false;
    if (!s.audio) { unavailable(s); return; }
    audio.src = s.audio;
    if (opts.time) audio.addEventListener('loadedmetadata', () => { audio.currentTime = opts.time; }, { once: true });
    if (opts.autoplay) play();
    mark(); save(true);
  }

  async function startSpotify(s, opts, token) {
    spLoaded = false; spStartedAt = Date.now();
    sp = { paused: true, pos: (opts.time || 0) * 1000, dur: (s.duration || 0) * 1000, at: Date.now() };
    setPlayingState(); renderProgress();
    if (!opts.autoplay) return;                      // wait for the user to press play

    const api = SP();
    const ok = api ? await api.playUri(s.spotify_uri, sp.pos) : false;
    if (token !== loadToken) return;                 // another song was picked meanwhile
    if (ok) {
      spLoaded = true;
      api.setVolume(audio.muted ? 0 : audio.volume);
      sp = { paused: false, pos: sp.pos, dur: sp.dur, at: Date.now() };   // real state follows via SDK events
      setPlayingState(); mark(); save(true);
      return;
    }
    const reason = api ? api.lastError : 'not_ready';
    if (s.audio) {                                   // Spotify failed: fall back to the local file
      engine = 'html5'; audio.src = s.audio; play(); mark(); save(true);
      return;
    }
    unavailable(s, reason);
  }

  function unavailable(s, reason) {
    audio.pause(); audio.removeAttribute('src'); audio.load();
    spLoaded = false; sp = { paused: true, pos: 0, dur: sp.dur, at: Date.now() };
    setPlayingState(); mark();
    const connected = !!(spCfg() && spCfg().connected);
    let msg = 'Audio isn’t available for “' + s.title + '”.';
    if (reason === 'premium') msg = 'Spotify Premium is required to play “' + s.title + '”.';
    else if (reason === 'not_ready') msg = 'The Spotify player isn’t ready yet. Wait a moment and press play again.';
    else if (reason) msg = 'Spotify couldn’t start “' + s.title + '”. Try again in a moment.';
    else if (s.spotify_uri && !canSpotify(s)) msg = connected ? 'Spotify Premium is required to play “' + s.title + '”.' : 'Connect a Spotify Premium account in Settings to play “' + s.title + '”.';
    else if (!s.spotify_uri && !s.audio && connected) msg = '“' + s.title + '” isn’t matched on Spotify yet. In Settings, click “Match catalog songs with Spotify”.';
    M.toast(msg, 'err');
  }

  function spSet(paused) {
    sp = { paused, pos: spNow(), dur: sp.dur, at: Date.now() };
    setPlayingState(); renderProgress();
  }

  function seekTo(sec) {
    if (engine === 'spotify') {
      if (spLoaded && SP()) { SP().seek(sec * 1000); sp = { paused: sp.paused, pos: sec * 1000, dur: sp.dur, at: Date.now() }; renderProgress(); }
    } else audio.currentTime = sec;
  }

  function stopAtEnd() {
    if (engine === 'spotify') {
      if (SP()) SP().pause();
      spLoaded = false; sp = { paused: true, pos: 0, dur: sp.dur, at: Date.now() };
      setPlayingState(); renderProgress(); return;
    }
    audio.pause(); audio.currentTime = 0; setPlayingState();
  }

  function play() {
    if (engine === 'spotify') {
      if (spLoaded && SP()) { SP().resume(); spSet(false); }
      else if (current()) loadSong(index);
      return;
    }
    if (!audio.getAttribute('src')) { if (current()) loadSong(index); return; }
    const p = audio.play();
    if (p && p.catch) p.catch((err) => {
      if (err.name === 'NotAllowedError') M.toast('Press play to start the music.', 'err');
      else if (err.name !== 'AbortError') onError();
    });
  }
  const pause = () => { if (engine === 'spotify') { if (SP()) SP().pause(); spSet(true); } else audio.pause(); };
  const toggle = () => (isPlaying() ? pause() : play());

  function next(auto) {
    if (!queue.length) return;
    let n;
    if (shuffle && queue.length > 1) { do { n = Math.floor(Math.random() * queue.length); } while (n === index); }
    else n = index + 1;
    if (n >= queue.length) {
      if (repeat === 'all' || !auto) n = 0;
      else { stopAtEnd(); return; }
    }
    loadSong(n);
  }

  function prev() {
    if (!queue.length) return;
    if (curTime() > 3) { seekTo(0); return; }
    let n = index - 1; if (n < 0) n = repeat === 'all' ? queue.length - 1 : 0;
    loadSong(n);
  }

  function setQueue(songs, start) { queue = songs; loadSong(start || 0); }

  function onError() {
    if (!audio.getAttribute('src')) return;
    const s = current(); if (s) unavailable(s);
  }

  function renderModes() {
    $('pl-shuffle').classList.toggle('on', shuffle);
    const r = $('pl-repeat'); r.classList.toggle('on', repeat !== 'off');
    r.innerHTML = '<i class="bi bi-repeat' + (repeat === 'one' ? '-1' : '') + '"></i>';
    r.title = 'Repeat: ' + repeat;
  }

  function renderVolume() {
    const v = audio.muted ? 0 : audio.volume;
    vol.value = Math.round(v * 100); fill(vol, vol.value);
    $('pl-mute').innerHTML = '<i class="bi bi-volume-' + (v === 0 ? 'mute' : v < 0.5 ? 'down' : 'up') + '-fill"></i>';
  }

  /* ----- audio events ----- */
  audio.addEventListener('play', setPlayingState);
  audio.addEventListener('pause', setPlayingState);
  audio.addEventListener('playing', () => {
    errorStreak = 0;
    const s = current();
    if (s && !counted) { counted = true; M.api('/api/history/', { method: 'POST', body: { song_id: s.id } }).catch(() => {}); }
  });
  audio.addEventListener('ended', () => { if (repeat === 'one') { audio.currentTime = 0; play(); } else next(true); });
  audio.addEventListener('error', onError);
  audio.addEventListener('durationchange', () => { $('pl-total').textContent = M.fmt(totalDuration()); });
  audio.addEventListener('volumechange', () => {
    renderVolume(); save(true);
    if (engine === 'spotify' && SP()) SP().setVolume(audio.muted ? 0 : audio.volume);
  });
  audio.addEventListener('timeupdate', () => {
    if (engine !== 'html5') return;
    renderProgress(); save(false);
  });

  /* ----- Spotify state (broadcast by spotify_player.js) ----- */
  document.addEventListener('moodify:spotify-state', (e) => {
    const st = e.detail || {}, s = current();
    if (engine !== 'spotify' || !spLoaded || !s || !(st.uris || []).includes(s.spotify_uri)) return;
    sp = { paused: !!st.paused, pos: st.position || 0, dur: st.duration || sp.dur, at: Date.now() };
    if (!st.paused) {
      spEndHandled = false;
      if (!counted) { counted = true; M.api('/api/history/', { method: 'POST', body: { song_id: s.id } }).catch(() => {}); }
    }
    if (st.ended && !spEndHandled && Date.now() - spStartedAt > 1500) {
      spEndHandled = true;
      if (repeat === 'one') loadSong(index); else next(true);
      return;
    }
    $('pl-total').textContent = M.fmt(totalDuration());
    setPlayingState(); renderProgress();
  });

  /* ----- controls ----- */
  playBtn.addEventListener('click', () => { if (current()) toggle(); else M.toast('Pick a song to play first.'); });
  $('pl-next').addEventListener('click', () => next(false));
  $('pl-prev').addEventListener('click', prev);
  $('pl-shuffle').addEventListener('click', () => { shuffle = !shuffle; renderModes(); save(true); });
  $('pl-repeat').addEventListener('click', () => { repeat = { off: 'all', all: 'one', one: 'off' }[repeat]; renderModes(); save(true); });
  $('pl-mute').addEventListener('click', () => { audio.muted = !audio.muted; if (!audio.muted && audio.volume === 0) audio.volume = 0.5; });
  vol.addEventListener('input', () => { audio.muted = false; audio.volume = vol.value / 100; });
  seek.addEventListener('pointerdown', () => { dragging = true; });
  seek.addEventListener('input', () => {
    const d = totalDuration(); const pct = seek.value / 10; fill(seek, pct);
    $('pl-current').textContent = M.fmt((pct / 100) * d);
    if (engine === 'html5' && d && audio.getAttribute('src')) audio.currentTime = (pct / 100) * d;
  });
  const endDrag = () => { dragging = false; };
  seek.addEventListener('pointerup', endDrag);
  seek.addEventListener('change', () => {          // Spotify is seeked once, when the handle is released
    if (engine === 'spotify') seekTo((seek.value / 1000) * totalDuration());
    endDrag();
  });

  document.addEventListener('keydown', (e) => {
    if (e.code !== 'Space' || e.target.closest('input,textarea,select,button,a,[contenteditable]')) return;
    if (current()) { e.preventDefault(); toggle(); }
  });
  if ('mediaSession' in navigator) {
    [['play', play], ['pause', pause], ['previoustrack', prev], ['nexttrack', () => next(false)]].forEach(([a, f]) => { try { navigator.mediaSession.setActionHandler(a, f); } catch (e) { /* unsupported */ } });
  }

  /* ----- click a song anywhere to play it (queue = every song in the same section) ----- */
  document.addEventListener('click', (e) => {
    const el = e.target.closest('[data-song]');
    if (!el || e.target.closest('a,button,input,select,label')) return;
    const song = JSON.parse(el.dataset.song);
    if (current() && current().id === song.id) { toggle(); return; }
    const box = el.closest('[data-queue]') || el.parentElement;
    const els = [...box.querySelectorAll('[data-song]')];
    setQueue(els.map((x) => JSON.parse(x.dataset.song)), els.indexOf(el));
  });

  window.MoodifyPlayer = {
    playAll(box) { const els = [...box.querySelectorAll('[data-song]')]; if (els.length) setQueue(els.map((x) => JSON.parse(x.dataset.song)), 0); },
    mark, toggle,
  };
  M.onPage(mark);

  /* ----- restore previous session (paused: browsers block autoplay) ----- */
  try {
    try { localStorage.removeItem('moodify_player_v1'); localStorage.removeItem('moodify_player_v2'); } catch (e) {}
    const st = JSON.parse(localStorage.getItem(KEY) || 'null');
    if (st) {
      audio.volume = typeof st.volume === 'number' ? st.volume : 0.8; audio.muted = !!st.muted;
      shuffle = !!st.shuffle; repeat = st.repeat || 'off';
      if (Array.isArray(st.queue) && st.queue.length && st.index >= 0 && st.index < st.queue.length) {
        queue = st.queue;
        const cur = queue[st.index];
        if (cur && cur.audio) {
          loadSong(st.index, { autoplay: false, time: st.time || 0 });
        } else if (cur) {
          index = st.index;
          updateSong(cur);
        }
      }
    } else audio.volume = 0.8;
  } catch (e) { audio.volume = 0.8; }
  renderModes(); renderVolume(); setPlayingState();
  window.addEventListener('beforeunload', () => save(true));
})();
