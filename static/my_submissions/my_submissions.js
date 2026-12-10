// My submissions: filter the request rows by status.
document.addEventListener('DOMContentLoaded', function () {
    const tabs = document.querySelectorAll('.filter-tab');
    const items = document.querySelectorAll('#submissionList [data-status]');
    const emptyMessage = document.getElementById('filterEmpty');

    tabs.forEach(function (tab) {
        tab.addEventListener('click', function () {
            const filter = tab.dataset.filter;
            let visible = 0;

            tabs.forEach(function (other) {
                other.classList.toggle('active', other === tab);
            });
            items.forEach(function (item) {
                const show = filter === 'all' || item.dataset.status === filter;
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
