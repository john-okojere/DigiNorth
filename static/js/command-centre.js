document.addEventListener('DOMContentLoaded', () => {
    const sidebar = document.getElementById('command-sidebar');
    const navToggle = document.querySelector('.mobile-nav-toggle');
    const scrim = document.querySelector('.sidebar-scrim');
    const profileButton = document.querySelector('.user-profile');
    const profileDropdown = document.querySelector('.profile-dropdown');
    const searchInput = document.querySelector('.header-search input');

    const closeSidebar = () => {
        sidebar?.classList.remove('is-open');
        navToggle?.setAttribute('aria-expanded', 'false');
        if (scrim) scrim.hidden = true;
    };

    navToggle?.addEventListener('click', () => {
        const open = sidebar?.classList.toggle('is-open') || false;
        navToggle.setAttribute('aria-expanded', String(open));
        if (scrim) scrim.hidden = !open;
    });
    scrim?.addEventListener('click', closeSidebar);
    window.addEventListener('resize', () => {
        if (window.innerWidth > 920) closeSidebar();
    });

    profileButton?.addEventListener('click', (event) => {
        event.stopPropagation();
        const open = profileDropdown?.hidden ?? true;
        if (profileDropdown) profileDropdown.hidden = !open;
        profileButton.setAttribute('aria-expanded', String(open));
    });
    document.addEventListener('click', () => {
        if (profileDropdown) profileDropdown.hidden = true;
        profileButton?.setAttribute('aria-expanded', 'false');
    });

    document.addEventListener('keydown', (event) => {
        if (event.key === '/' && document.activeElement?.tagName !== 'INPUT' && document.activeElement?.tagName !== 'TEXTAREA') {
            event.preventDefault();
            searchInput?.focus();
        }
        if (event.key === 'Escape') {
            closeSidebar();
            if (profileDropdown) profileDropdown.hidden = true;
        }
    });

    document.querySelectorAll('form[data-loading-form]').forEach((form) => {
        form.addEventListener('submit', () => {
            const button = form.querySelector('button[type="submit"]');
            if (!button || button.disabled) return;
            button.disabled = true;
            button.classList.add('is-loading');
            button.dataset.originalLabel = button.textContent.trim();
            button.textContent = 'Working…';
        });
    });
});
