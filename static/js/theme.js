/* MOODIFY day/night theme.
   - Loaded in <head> (blocking) so the saved theme is applied before first paint: no flash.
   - Saved choice lives in localStorage; with no saved choice it follows the OS setting live.
   - Works with the AJAX page swaps because the toggle uses event delegation on document. */
(function () {
  var KEY = 'moodify-theme', root = document.documentElement;
  var media = window.matchMedia ? window.matchMedia('(prefers-color-scheme: light)') : null;

  function saved() { try { var v = localStorage.getItem(KEY); return v === 'light' || v === 'dark' ? v : null; } catch (e) { return null; } }
  function systemTheme() { return media && media.matches ? 'light' : 'dark'; }
  function current() { return root.getAttribute('data-theme') === 'light' ? 'light' : 'dark'; }

  function apply(theme) {
    root.setAttribute('data-theme', theme);
    root.setAttribute('data-bs-theme', theme);          // keeps Bootstrap dropdowns/modals/forms in sync
    var meta = document.querySelector('meta[name="theme-color"]');
    if (meta) meta.setAttribute('content', theme === 'light' ? '#FEFDF9' : '#0B0720');
    document.querySelectorAll('[data-theme-toggle]').forEach(function (b) {
      b.setAttribute('aria-checked', theme === 'dark' ? 'true' : 'false');
      b.setAttribute('title', theme === 'dark' ? 'Switch to day mode' : 'Switch to night mode');
    });
    document.dispatchEvent(new CustomEvent('themechange', { detail: { theme: theme } }));
  }

  function set(theme, persist) {
    root.classList.add('theme-switching');              // smooth colour fade, removed right after
    apply(theme);
    if (persist) { try { localStorage.setItem(KEY, theme); } catch (e) {} }
    clearTimeout(set._t); set._t = setTimeout(function () { root.classList.remove('theme-switching'); }, 450);
  }

  apply(saved() || systemTheme());                       // runs immediately (before paint)

  document.addEventListener('click', function (e) {
    if (e.target.closest('[data-theme-toggle]')) set(current() === 'dark' ? 'light' : 'dark', true);
    var pick = e.target.closest('[data-theme-set]');     // used by the Settings page buttons
    if (pick) {
      var v = pick.getAttribute('data-theme-set');
      if (v === 'auto') { try { localStorage.removeItem(KEY); } catch (x) {} set(systemTheme(), false); }
      else set(v, true);
    }
  });
  document.addEventListener('DOMContentLoaded', function () { apply(current()); });
  if (media) (media.addEventListener ? media.addEventListener.bind(media, 'change') : media.addListener.bind(media))(function () { if (!saved()) set(systemTheme(), false); });
  window.addEventListener('storage', function (e) { if (e.key === KEY) apply(saved() || systemTheme()); });   // other tabs
  window.MoodifyTheme = { set: function (t) { set(t, true); }, get: current };
})();
