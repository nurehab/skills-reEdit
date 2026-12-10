// About page: fill the skill progress bars when they scroll into view.
document.addEventListener('DOMContentLoaded', function () {
    const skillsSection = document.querySelector('.skill');
    if (!skillsSection) {
        return;
    }

    const observer = new IntersectionObserver(function (entries) {
        if (!entries[0].isIntersecting) {
            return;
        }
        document.querySelectorAll('.progress .progress-bar').forEach(function (bar) {
            bar.style.width = bar.getAttribute('aria-valuenow') + '%';
        });
        observer.disconnect();
    }, { rootMargin: '0px 0px -20% 0px' });

    observer.observe(skillsSection);
});
