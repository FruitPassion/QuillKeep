// The navigation column: a drawer on a narrow screen, a column that scrolls by itself on a wide one.
(function() {
    const root = document.documentElement;
    const toggle = document.querySelector('[data-nav-toggle]');
    const drawer = document.getElementById('site-nav');
    if (!toggle || !drawer) return;

    // The current page of a long tree into view, without moving the article.
    function showCurrent() {
        const current = drawer.querySelector('.nav-node.is-current > .nav-link');
        if (!current) return;
        const box = drawer.getBoundingClientRect();
        const item = current.getBoundingClientRect();
        if (item.top < box.top || item.bottom > Math.min(box.bottom, innerHeight)) {
            drawer.scrollTop += item.top - box.top - box.height / 3;
        }
    }

    function set(open) {
        const hadFocus = drawer.contains(document.activeElement);
        root.classList.toggle('nav-open', open);
        toggle.setAttribute('aria-expanded', String(open));
        if (open) {
            showCurrent();
            drawer.querySelector('a:not([hidden]), button')?.focus({preventScroll: true});
        } else if (hadFocus) {
            toggle.focus();
        }
    }

    toggle.addEventListener('click', () => set(!root.classList.contains('nav-open')));
    document.querySelector('[data-nav-close]')?.addEventListener('click', () => set(false));
    document.addEventListener('keydown', (event) => {
        if (event.key === 'Escape' && root.classList.contains('nav-open')) set(false);
    });
    // Also for the way back: the browser may show the page again as it was left.
    drawer.addEventListener('click', (event) => {
        if (event.target.closest('a')) set(false);
    });
    matchMedia('(min-width: 1024px)').addEventListener('change', () => set(false));
    showCurrent();
})();
