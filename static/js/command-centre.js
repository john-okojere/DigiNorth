document.addEventListener('DOMContentLoaded', () => {
    const sidebar = document.getElementById('command-sidebar');
    const navToggle = document.querySelector('.mobile-nav-toggle');
    const scrim = document.querySelector('.sidebar-scrim');
    const profileButton = document.querySelector('.user-profile');
    const profileDropdown = document.querySelector('.profile-dropdown');
    const searchInput = document.querySelector('.header-search input');

    const isTypingTarget = (target) => {
        const tag = target?.tagName;
        return tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT' || target?.isContentEditable;
    };

    const closeSidebar = () => {
        sidebar?.classList.remove('is-open');
        navToggle?.setAttribute('aria-expanded', 'false');
        if (scrim) scrim.hidden = true;
        document.body.classList.remove('command-nav-open');
    };

    navToggle?.addEventListener('click', () => {
        const open = sidebar?.classList.toggle('is-open') || false;
        navToggle.setAttribute('aria-expanded', String(open));
        if (scrim) scrim.hidden = !open;
        document.body.classList.toggle('command-nav-open', open);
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

    profileDropdown?.addEventListener('click', (event) => event.stopPropagation());

    document.addEventListener('click', () => {
        if (profileDropdown) profileDropdown.hidden = true;
        profileButton?.setAttribute('aria-expanded', 'false');
    });

    document.addEventListener('keydown', (event) => {
        const commandK = (event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'k';
        const slashSearch = event.key === '/' && !isTypingTarget(event.target);

        if (commandK || slashSearch) {
            event.preventDefault();
            searchInput?.focus();
            searchInput?.select();
        }

        if (event.key === 'Escape') {
            closeSidebar();
            if (profileDropdown) profileDropdown.hidden = true;
            profileButton?.setAttribute('aria-expanded', 'false');
            if (document.activeElement === searchInput) searchInput.blur();
        }
    });

    document.querySelectorAll('form[data-loading-form]').forEach((form) => {
        form.addEventListener('submit', (event) => {
            const button = event.submitter || form.querySelector('button[type="submit"]');
            if (!button || button.disabled) return;
            button.disabled = true;
            button.classList.add('is-loading');
            button.dataset.originalLabel = button.textContent.trim();
            button.textContent = 'Working…';
        });
    });

    /*
     * Older submission records only store team member name/contact, not a role.
     * Do not present inferred roles or a fake email address as if they came from
     * the participant. The template remains backwards compatible; this display
     * guard replaces legacy presentation fallbacks with truthful labels.
     */
    if (document.body.classList.contains('page-hackathon')) {
        const inferredRoles = new Set(['Developer', 'Data Scientist', 'UX Designer']);
        document.querySelectorAll('.detail-body table tbody tr').forEach((row) => {
            const cells = row.querySelectorAll('td');
            if (cells.length < 3) return;
            const role = cells[0].textContent.trim();
            const contact = cells[2].textContent.trim();
            if (inferredRoles.has(role)) cells[0].textContent = 'Team member';
            if (contact === 'member@email.com') {
                cells[2].textContent = 'Not provided';
                cells[2].classList.add('is-missing-value');
            }
        });
    }
});
