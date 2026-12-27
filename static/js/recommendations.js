/* MOODIFY AI page.
 * Talks to the ML developer's endpoints. If they are not reachable it switches to a clearly
 * labelled DEMO mode (plain database filter) and never pretends a mood was predicted. */
(function () {
  const M = window.Moodify;
  const slugify = (s) => String(s).toLowerCase().trim().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '');

  M.onPage(() => {
    const root = document.getElementById('ai-page'); if (!root) return;
    const cfg = root.dataset, $ = (id) => document.getElementById(id);
    const text = $('ai-text'), err = $('ai-error'), predicted = $('ai-predicted'), banner = $('ai-demo-banner');
    const resSec = $('ai-results-section'), res = $('ai-results'), pers = $('ai-personal'), persNote = $('ai-personal-note');
    let selected = null;

    const badge = '<span class="demo-badge">DEMO</span>';
    const rows = (list) => list.map((s, i) => M.songRowHTML(s, { idx: i + 1 })).join('');
    const showError = (m) => { err.textContent = m; err.classList.toggle('d-none', !m); };
    const songsOf = (d) => (d && (d.songs || d.results)) || [];

    function normalizeMood(p) {
      const m = p && (p.mood != null ? p.mood : p.predicted_mood); if (m == null) throw new Error('Unexpected prediction response');
      const name = typeof m === 'string' ? m : (m.name || m.slug);
      return { name, slug: typeof m === 'object' && m.slug ? m.slug : slugify(name), confidence: typeof p.confidence === 'number' ? p.confidence : null };
    }

    text.addEventListener('input', () => { $('ai-count').textContent = text.value.length + ' / 500'; });
    $('ai-mood-chips').addEventListener('click', (e) => {
      const chip = e.target.closest('.chip'); if (!chip) return;
      const already = chip.classList.contains('active');
      document.querySelectorAll('#ai-mood-chips .chip').forEach((c) => c.classList.remove('active'));
      selected = already ? null : { slug: chip.dataset.slug, name: chip.dataset.name };
      if (!already) chip.classList.add('active');
      showError('');
    });

    $('ai-form').addEventListener('submit', async (e) => {
      e.preventDefault();
      const t = text.value.trim();
      if (!t && !selected) { showError('Describe how you feel or choose a mood first.'); return; }
      showError(''); const btn = $('ai-submit'); btn.disabled = true; btn.innerHTML = '<span class="spinner-border spinner-border-sm me-2"></span>Thinking…';
      let demo = false, target = selected, pred = null;

      if (t) {
        try { pred = normalizeMood(await M.api(cfg.predictUrl, { method: 'POST', body: { text: t } })); }
        catch (ex) { demo = true; console.info('predict-mood unavailable:', ex.message); }
      }
      if (pred) {
        predicted.innerHTML = '<div class="pm grad-text">' + M.esc(pred.name) + '</div>' +
          (pred.confidence != null ? '<div class="conf"><span style="width:' + Math.round(pred.confidence * 100) + '%"></span></div><small class="hint m-0">' + Math.round(pred.confidence * 100) + '% confidence</small>' : '');
        if (!target) target = pred;
      } else {
        predicted.innerHTML = '<span class="hint m-0">' + (t ? 'No prediction available: the AI backend isn’t connected yet.' : 'Using the mood you selected: ' + M.esc(selected.name)) + '</span>';
      }

      resSec.classList.remove('d-none');
      if (!target) {
        res.innerHTML = '<div class="empty">Pick a mood above to see demo songs while the AI backend is being connected.</div>';
        banner.classList.toggle('d-none', !demo);
      } else {
        try {
          if (demo && !selected) throw new Error('skip');
          const d = await M.api(cfg.moodRecsUrl + '?mood=' + encodeURIComponent(target.slug));
          res.innerHTML = rows(songsOf(d)) || '<div class="empty">No songs found for this mood yet.</div>';
          banner.classList.toggle('d-none', !demo);
        } catch (ex) {
          demo = true;
          try {
            const d = await M.api(cfg.demoSongsUrl + '?limit=12&mood=' + encodeURIComponent(target.slug));
            res.innerHTML = rows(d.results) || '<div class="empty">No songs tagged “' + M.esc(target.name) + '” yet.</div>';
          } catch (ex2) { res.innerHTML = '<div class="empty">Could not load songs: ' + M.esc(ex2.message) + '</div>'; }
          banner.classList.remove('d-none');
        }
      }
      M.syncLikes(); if (window.MoodifyPlayer) window.MoodifyPlayer.mark();
      btn.disabled = false; btn.innerHTML = '<i class="bi bi-stars me-1"></i>Get recommendations';
      resSec.scrollIntoView({ behavior: 'smooth', block: 'start' });
    });

    (async function loadPersonal() {
      try {
        const d = await M.api(cfg.personalUrl);
        pers.innerHTML = rows(songsOf(d)) || '<div class="empty">No personalised songs yet.</div>';
        persNote.textContent = '';
      } catch (ex) {
        try {
          const d = await M.api(cfg.demoSongsUrl + '?for_me=1&limit=10');
          persNote.innerHTML = badge + ' Temporary demo: songs matching the moods and genres in your profile (not AI).';
          pers.innerHTML = rows(d.results) || '<div class="empty">Choose preferred moods and genres in your <a href="/profile/">profile</a> to see songs here.</div>';
        } catch (ex2) { pers.innerHTML = '<div class="empty">Could not load recommendations.</div>'; }
      }
      M.syncLikes(); if (window.MoodifyPlayer) window.MoodifyPlayer.mark();
    })();
  });
})();
