/**
 * MOODIFY - Spotify Web Playback SDK adapter.
 *
 * Creates the "MOODIFY Web Player" device and exposes window.MoodifySpotify, which player.js uses
 * to play songs that have a spotify_uri. State changes are broadcast on `document` as the
 * "moodify:spotify-state" event so the main player bar (progress, play/pause, next) stays in sync.
 * Loaded before the Spotify SDK script, so window.onSpotifyWebPlaybackSDKReady exists in time.
 */
(function () {
  const M = window.Moodify || {};
  const cfg = window.MOODIFY_SPOTIFY || {};
  let playerInstance = null;
  let deviceId = null;
  let isSpotifyPlaying = false;
  let isPremiumAccount = !!cfg.premium;
  let readyWaiters = [];
  let lastError = '';

  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

  function emit(name, detail) {
    document.dispatchEvent(new CustomEvent(name, { detail: detail || {} }));
  }

  async function fetchFreshToken() {
    try {
      const resp = await fetch('/api/spotify/token/', { credentials: 'same-origin' });
      if (!resp.ok) return null;
      const data = await resp.json();
      isPremiumAccount = !!data.is_premium;
      return data.token || null;
    } catch (e) {
      console.warn('[MOODIFY Spotify] Failed to retrieve Spotify token:', e);
      return null;
    }
  }

  async function apiPlay(uri, positionMs) {
    const token = await fetchFreshToken();
    if (!token) { lastError = 'token'; return { ok: false, status: 401 }; }
    const body = { uris: [uri] };
    if (positionMs > 0) body.position_ms = Math.round(positionMs);
    const resp = await fetch('https://api.spotify.com/v1/me/player/play?device_id=' + encodeURIComponent(deviceId), {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json', Authorization: 'Bearer ' + token },
      body: JSON.stringify(body),
    });
    return { ok: resp.ok, status: resp.status };
  }

  window.MoodifySpotify = {
    get deviceId() { return deviceId; },
    get isPlaying() { return isSpotifyPlaying; },
    get isPremium() { return isPremiumAccount; },
    get player() { return playerInstance; },
    get lastError() { return lastError; },

    /** Resolves true once the MOODIFY Web Player device is ready, false after timeoutMs. */
    whenReady: function (timeoutMs) {
      if (deviceId) return Promise.resolve(true);
      return new Promise((resolve) => {
        const timer = setTimeout(() => { readyWaiters = readyWaiters.filter((w) => w !== done); resolve(false); }, timeoutMs || 8000);
        const done = () => { clearTimeout(timer); resolve(true); };
        readyWaiters.push(done);
      });
    },

    /** Start a Spotify track on the MOODIFY device. Resolves true/false; see lastError on failure. */
    playUri: async function (spotifyUri, positionMs) {
      lastError = '';
      if (!deviceId && !(await this.whenReady(8000))) { lastError = 'not_ready'; return false; }
      try {
        const htmlAudio = document.getElementById('audio');
        if (htmlAudio && !htmlAudio.paused) htmlAudio.pause();

        let res = await apiPlay(spotifyUri, positionMs || 0);
        if (!res.ok && res.status === 404) {       // device not registered with Spotify yet: retry once
          await sleep(900);
          res = await apiPlay(spotifyUri, positionMs || 0);
        }
        if (!res.ok) {
          lastError = res.status === 403 ? 'premium' : res.status === 404 ? 'not_ready' : 'api_' + res.status;
          console.warn('[MOODIFY Spotify] play failed:', res.status);
        }
        return res.ok;
      } catch (err) {
        lastError = 'network';
        console.error('[MOODIFY Spotify] playUri error:', err);
        return false;
      }
    },

    // Backwards-compatible name
    playTrack: function (spotifyUri) { return this.playUri(spotifyUri, 0); },

    pause: function () { if (playerInstance) playerInstance.pause(); },
    resume: function () { if (playerInstance) playerInstance.resume(); },
    togglePlay: function () { if (playerInstance) playerInstance.togglePlay(); },
    seek: function (ms) { if (playerInstance) playerInstance.seek(Math.max(0, Math.round(ms))); },
    setVolume: function (v) { if (playerInstance) playerInstance.setVolume(Math.min(1, Math.max(0, v))); },
  };

  // Spotify Web Playback SDK callback
  window.onSpotifyWebPlaybackSDKReady = async () => {
    if (!isPremiumAccount) {
      console.info('[MOODIFY Spotify] Free account: Web Playback is Premium-only, so the player was not started.');
      return;
    }
    const token = await fetchFreshToken();
    if (!token) return; // not logged in or Spotify not connected

    const player = new Spotify.Player({
      name: 'MOODIFY Web Player',
      getOAuthToken: async (cb) => { cb((await fetchFreshToken()) || ''); },
      volume: 0.8,
    });
    playerInstance = player;

    player.addListener('initialization_error', ({ message }) => console.error('[MOODIFY Spotify] Initialization Error:', message));
    player.addListener('authentication_error', ({ message }) => {
      console.error('[MOODIFY Spotify] Authentication Error:', message);
      if (M.toast) M.toast('Spotify login expired. Reconnect Spotify in Settings.', 'err');
    });
    player.addListener('account_error', ({ message }) => {
      console.warn('[MOODIFY Spotify] Account Error (Premium Required):', message);
      if (M.toast) M.toast('Spotify Web Playback requires a Spotify Premium account.', 'err');
    });
    player.addListener('playback_error', ({ message }) => console.error('[MOODIFY Spotify] Playback Error:', message));
    player.addListener('autoplay_failed', () => { if (M.toast) M.toast('Press play to start the music.', 'err'); });

    player.addListener('ready', ({ device_id }) => {
      deviceId = device_id;
      console.log('[MOODIFY Spotify] Player ready with device ID:', device_id);
      const indicator = document.getElementById('pl-spotify-status');
      if (indicator) { indicator.classList.remove('opacity-50'); indicator.title = 'Spotify Web Player Ready'; }
      const waiters = readyWaiters; readyWaiters = [];
      waiters.forEach((w) => w());
      emit('moodify:spotify-ready', { deviceId });
    });

    player.addListener('not_ready', ({ device_id }) => {
      console.warn('[MOODIFY Spotify] Device has gone offline:', device_id);
      deviceId = null;
    });

    player.addListener('player_state_changed', (state) => {
      if (!state) { isSpotifyPlaying = false; return; }
      isSpotifyPlaying = !state.paused;

      const tw = state.track_window || {};
      const cur = tw.current_track || {};
      const uris = [cur.uri, cur.linked_from && cur.linked_from.uri].filter(Boolean);
      // A track that finished is reported as paused at 0:00 with itself in previous_tracks.
      const ended = !!(state.paused && state.position === 0 && cur.id &&
        (tw.previous_tracks || []).some((t) => t.id === cur.id));

      if (isSpotifyPlaying) {
        const htmlAudio = document.getElementById('audio');
        if (htmlAudio && !htmlAudio.paused) htmlAudio.pause();
      }
      emit('moodify:spotify-state', {
        paused: !!state.paused,
        position: state.position || 0,   // ms
        duration: state.duration || 0,   // ms
        uris, ended,
      });
    });

    // Mutual exclusion: if the HTML5 audio starts, stop Spotify
    const htmlAudio = document.getElementById('audio');
    if (htmlAudio) {
      htmlAudio.addEventListener('play', () => { if (isSpotifyPlaying && playerInstance) playerInstance.pause(); });
    }

    // Some browsers (Safari / mobile) need the player element "activated" by a user gesture
    document.addEventListener('click', () => { try { player.activateElement(); } catch (e) { /* ignore */ } }, { once: true });

    player.connect();
  };
})();
