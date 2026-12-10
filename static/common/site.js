// Shared behaviour: light / dark toggle, navbar shadow on scroll and the back-to-top button.
document.addEventListener('DOMContentLoaded', function () {
    // Light / dark: starts with the device theme (see partials/head.html), remembers the user's choice.
    const root = document.documentElement;
    const toggles = document.querySelectorAll('.theme-toggle');

    function applyTheme(theme) {
        root.setAttribute('data-theme', theme);
        toggles.forEach(function (button) {
            button.querySelector('i').className = theme === 'dark' ? 'fas fa-sun' : 'fas fa-moon';
            button.setAttribute('aria-pressed', theme === 'dark' ? 'true' : 'false');
            button.title = theme === 'dark' ? 'الوضع النهاري' : 'الوضع الليلي';
        });
    }

    applyTheme(root.getAttribute('data-theme') || 'light');
    toggles.forEach(function (button) {
        button.addEventListener('click', function () {
            const next = root.getAttribute('data-theme') === 'dark' ? 'light' : 'dark';
            applyTheme(next);
            try { localStorage.setItem('theme', next); } catch (e) {}
        });
    });
    if (window.matchMedia) {
        const media = window.matchMedia('(prefers-color-scheme: dark)');
        if (media.addEventListener) {
            media.addEventListener('change', function (event) {
                let saved = null;
                try { saved = localStorage.getItem('theme'); } catch (e) {}
                if (saved !== 'light' && saved !== 'dark') {
                    applyTheme(event.matches ? 'dark' : 'light');
                }
            });
        }
    }

    const navbar = document.querySelector('.site-nav');
    const backToTop = document.querySelector('.back-to-top');

    function updateOnScroll() {
        const scrolled = window.scrollY;
        if (navbar) {
            navbar.classList.toggle('is-scrolled', scrolled > 8);
        }
        if (backToTop) {
            backToTop.classList.toggle('is-visible', scrolled > 300);
        }
    }

    window.addEventListener('scroll', updateOnScroll, { passive: true });
    updateOnScroll();

    if (backToTop) {
        backToTop.addEventListener('click', function (event) {
            event.preventDefault();
            window.scrollTo({ top: 0, behavior: 'smooth' });
        });
    }
});
