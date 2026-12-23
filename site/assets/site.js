// Firestone Bot site: the visitor's own system's download first, the latest version from GitHub, the mobile menu,
// and screenshots enlarged in a dialog. Nothing is tracked or stored.
(() => {
  const ua = navigator.userAgent || '';
  const os = /Windows/i.test(ua) ? 'win' : /Mac/i.test(ua) ? 'mac' : null;
  if (os === 'win') {
    // Windows first: its button gets the accent, the Mac one steps back.
    document.querySelectorAll('.cta-row').forEach(row => {
      const win = row.querySelector('[data-os="win"]'), mac = row.querySelector('[data-os="mac"]');
      if (!win || !mac) return;
      row.prepend(win);
      win.classList.remove('btn-ghost');
      mac.classList.add('btn-ghost');
    });
  }

  fetch('https://api.github.com/repos/karol-pietrzak/firestone-web-bot/releases/latest', {headers: {Accept: 'application/vnd.github+json'}})
    .then(r => r.ok ? r.json() : null)
    .then(r => { if (r && r.tag_name) document.querySelectorAll('.version').forEach(a => { a.textContent = r.tag_name; }); })
    .catch(() => {});

  const btn = document.querySelector('.menu-btn'), nav = document.getElementById('nav');
  if (btn && nav) {
    const set = open => { nav.classList.toggle('open', open); btn.setAttribute('aria-expanded', String(open)); };
    btn.addEventListener('click', () => set(!nav.classList.contains('open')));
    nav.addEventListener('click', e => { if (e.target.closest('a')) set(false); });
    document.addEventListener('keydown', e => { if (e.key === 'Escape') set(false); });
  }

  const viewer = document.querySelector('.viewer');
  if (viewer && viewer.showModal) {
    const big = viewer.querySelector('img');
    document.querySelectorAll('button.shot').forEach(b => b.addEventListener('click', () => {
      const img = b.querySelector('img');
      big.src = img.currentSrc || img.src;
      big.alt = img.alt;
      viewer.showModal();
    }));
    viewer.addEventListener('click', e => { if (e.target === viewer) viewer.close(); });   // a click outside the picture
  }
})();
