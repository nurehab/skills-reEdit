// Skills & courses page: filter the published items by type (course / skill), and video windows.
document.addEventListener('DOMContentLoaded', function () {
    const tabs = document.querySelectorAll('.filter-tab');
    const items = document.querySelectorAll('#courseList [data-type]');
    const emptyMessage = document.getElementById('filterEmpty');

    tabs.forEach(function (tab) {
        tab.addEventListener('click', function () {
            const filter = tab.dataset.filter;
            let visible = 0;

            tabs.forEach(function (other) {
                other.classList.toggle('active', other === tab);
            });
            items.forEach(function (item) {
                const show = filter === 'all' || item.dataset.type === filter;
                item.hidden = !show;
                if (show) {
                    visible += 1;
                }
            });
            if (emptyMessage) {
                emptyMessage.hidden = visible > 0;
            }
        });
    });
});

// Video windows: stop the video when the window is closed.
document.querySelectorAll('.video-modal').forEach(function (modal) {
    modal.addEventListener('hidden.bs.modal', function () {
        modal.querySelectorAll('video').forEach(function (video) { video.pause(); });
        modal.querySelectorAll('iframe').forEach(function (frame) { frame.src = frame.src; });
    });
});
