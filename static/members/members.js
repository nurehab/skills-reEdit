// Members list: search by name / city / skill, and filter by skill match (swap, can teach me, needs my skills).
document.addEventListener('DOMContentLoaded', function () {
    const search = document.getElementById('memberSearch');
    const chips = document.querySelectorAll('.filter-tab');
    const columns = document.querySelectorAll('.member-col');
    const noResults = document.getElementById('noResults');
    const resultsLine = document.getElementById('resultsLine');
    let filter = 'all';

    function normalize(text) {
        return text.toLowerCase().replace(/[أإآ]/g, 'ا').replace(/ة/g, 'ه').replace(/ى/g, 'ي').trim();
    }

    function apply() {
        const query = normalize(search.value);
        let visible = 0;
        columns.forEach(function (column) {
            const matchesFilter = filter === 'all' || column.dataset[filter] === '1';
            const matchesText = !query || normalize(column.dataset.search).includes(query);
            column.hidden = !(matchesFilter && matchesText);
            if (!column.hidden) {
                visible += 1;
            }
        });
        chips.forEach(function (chip) { chip.classList.toggle('active', chip.dataset.filter === filter); });
        if (noResults) {
            noResults.hidden = visible > 0 || columns.length === 0;
        }
        if (resultsLine) {
            resultsLine.textContent = 'عرض ' + visible + ' من ' + columns.length + ' عضو';
        }
    }

    chips.forEach(function (chip) {
        chip.addEventListener('click', function () {
            filter = chip.dataset.filter;
            apply();
        });
    });
    search.addEventListener('input', apply);
    apply();
});
