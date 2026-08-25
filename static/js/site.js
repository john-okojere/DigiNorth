(() => {
  'use strict';
  const toggle = document.querySelector('[data-menu-toggle]');
  const menu = document.querySelector('[data-menu]');
  const header = document.querySelector('[data-header]');
  const icon = toggle?.querySelector('[aria-hidden="true"]');

  if (toggle && menu) {
    const close = ({ restoreFocus = false } = {}) => {
      menu.classList.remove('is-open');
      header?.classList.remove('menu-open');
      document.body.classList.remove('menu-is-open');
      document.body.style.overflow = '';
      toggle.setAttribute('aria-expanded', 'false');
      if (icon) icon.textContent = '☰';
      if (restoreFocus) toggle.focus();
    };

    const open = () => {
      menu.classList.add('is-open');
      header?.classList.add('menu-open');
      document.body.classList.add('menu-is-open');
      document.body.style.overflow = 'hidden';
      toggle.setAttribute('aria-expanded', 'true');
      if (icon) icon.textContent = '✕';
      menu.querySelector('a')?.focus();
    };

    toggle.addEventListener('click', () => menu.classList.contains('is-open') ? close() : open());
    menu.addEventListener('click', (event) => { if (event.target.closest('a')) close(); });
    document.addEventListener('keydown', (event) => {
      if (event.key === 'Escape' && menu.classList.contains('is-open')) close({ restoreFocus: true });
    });
    document.addEventListener('click', (event) => {
      if (menu.classList.contains('is-open') && !menu.contains(event.target) && !toggle.contains(event.target)) close();
    });
    window.addEventListener('resize', () => { if (window.innerWidth > 1050) close(); }, { passive: true });
  }

  // Global Header Scroll & Scroll-To-Top handling
  const scrollTopBtn = document.querySelector('[data-scroll-top]');
  const handleScroll = () => {
    const scrollY = window.scrollY;
    if (header) {
      header.classList.toggle('is-scrolled', scrollY > 20);
    }
    if (scrollTopBtn) {
      scrollTopBtn.classList.toggle('is-visible', scrollY > 400);
    }
  };

  window.addEventListener('scroll', handleScroll, { passive: true });
  scrollTopBtn?.addEventListener('click', () => {
    window.scrollTo({ top: 0, behavior: 'smooth' });
  });

  handleScroll();
})();

