(() => {
  'use strict';
  const toggle = document.querySelector('[data-menu-toggle]');
  const menu = document.querySelector('[data-menu]');
  const header = document.querySelector('[data-header]');
  if (!toggle || !menu) return;
  const close = ({ restoreFocus = false } = {}) => {
    menu.classList.remove('is-open'); header?.classList.remove('menu-open'); document.body.classList.remove('menu-is-open');
    toggle.setAttribute('aria-expanded', 'false'); if (restoreFocus) toggle.focus();
  };
  const open = () => {
    menu.classList.add('is-open'); header?.classList.add('menu-open'); document.body.classList.add('menu-is-open');
    toggle.setAttribute('aria-expanded', 'true'); menu.querySelector('a')?.focus();
  };
  toggle.addEventListener('click', () => menu.classList.contains('is-open') ? close() : open());
  menu.addEventListener('click', (event) => { if (event.target.closest('a')) close(); });
  document.addEventListener('keydown', (event) => { if (event.key === 'Escape' && menu.classList.contains('is-open')) close({ restoreFocus: true }); });
  document.addEventListener('click', (event) => { if (menu.classList.contains('is-open') && !menu.contains(event.target) && !toggle.contains(event.target)) close(); });
  window.addEventListener('resize', () => { if (window.innerWidth > 1050) close(); }, { passive: true });
})();
