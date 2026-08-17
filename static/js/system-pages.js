(() => {
  'use strict';

  const hero = document.querySelector('.system-hero');
  document.body.classList.toggle('has-system-hero', Boolean(hero));

  const reducedQuery = window.matchMedia('(prefers-reduced-motion: reduce)');
  const saveData = Boolean(navigator.connection && navigator.connection.saveData);
  const visuals = [...document.querySelectorAll('[data-system-visual]')];
  if (!visuals.length) return;

  const reduced = () => reducedQuery.matches || saveData;

  visuals.forEach((visual) => {
    let frame = 0;
    let active = false;

    const reset = () => {
      visual.style.setProperty('--visual-rx', '-5deg');
      visual.style.setProperty('--visual-ry', '-7deg');
      visual.style.setProperty('--visual-shift-x', '0px');
      visual.style.setProperty('--visual-shift-y', '0px');
    };

    const update = (event) => {
      if (reduced() || !active) return;
      const bounds = visual.getBoundingClientRect();
      const x = Math.max(0, Math.min(1, (event.clientX - bounds.left) / Math.max(1, bounds.width)));
      const y = Math.max(0, Math.min(1, (event.clientY - bounds.top) / Math.max(1, bounds.height)));
      cancelAnimationFrame(frame);
      frame = requestAnimationFrame(() => {
        visual.style.setProperty('--visual-rx', `${(-9 + y * 10).toFixed(2)}deg`);
        visual.style.setProperty('--visual-ry', `${(-12 + x * 18).toFixed(2)}deg`);
        visual.style.setProperty('--visual-shift-x', `${((x - .5) * 9).toFixed(2)}px`);
        visual.style.setProperty('--visual-shift-y', `${((y - .5) * 7).toFixed(2)}px`);
      });
    };

    visual.addEventListener('pointermove', update, { passive: true });
    visual.addEventListener('pointerleave', reset, { passive: true });

    if ('IntersectionObserver' in window) {
      const observer = new IntersectionObserver((entries) => {
        entries.forEach((entry) => {
          active = entry.isIntersecting;
          visual.classList.toggle('is-active', active && !reduced());
          if (!active) reset();
        });
      }, { threshold: .08 });
      observer.observe(visual);
    } else {
      active = true;
      visual.classList.toggle('is-active', !reduced());
    }

    reducedQuery.addEventListener?.('change', () => {
      visual.classList.toggle('is-active', active && !reduced());
      if (reduced()) reset();
    });
  });

  document.querySelectorAll('.module-card, .pathway-module, .project-card, .event-card, .story-card').forEach((card) => {
    card.dataset.tiltCard = '';
  });
})();
