(function() {
    const STORAGE_KEY = 'theme';
    const prefersDark = globalThis.matchMedia('(prefers-color-scheme: dark)');
    const root = document.documentElement;

    // The same two attributes the script in <head> sets before the first paint:
    // `data-theme` drives the colour variables, `.dark` the Tailwind `dark:` variants.
    function applyTheme(theme) {
        const isDark = theme === 'dark';
        root.classList.toggle('dark', isDark);
        root.dataset.theme = isDark ? 'dark' : 'light';
    }

    // Until the visitor chooses, the OS decides (and keeps deciding when it changes).
    const stored = localStorage.getItem(STORAGE_KEY);
    applyTheme(stored || (prefersDark.matches ? 'dark' : 'light'));

    document.querySelectorAll('[data-theme-toggle]').forEach((button) => {
        button.addEventListener('click', function() {
            const next = root.classList.contains('dark') ? 'light' : 'dark';
            applyTheme(next);
            localStorage.setItem(STORAGE_KEY, next);
        });
    });

    if (!stored) {
        prefersDark.addEventListener('change', (e) => {
            if (!localStorage.getItem(STORAGE_KEY)) applyTheme(e.matches ? 'dark' : 'light');
        });
    }
})();
