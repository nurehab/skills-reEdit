// Admin dashboard:
//  1. Highlights the navbar link of the section being viewed.
//  2. Filters submission requests by status.
//  3. Shows submission details in a dialog.
//  4. Asks for confirmation before approve / reject / delete.
// All permissions are checked again by Flask; nothing here grants access.
document.addEventListener('DOMContentLoaded', function () {
    setupSectionHighlight();
    setupSubmissionFilter();
    setupDetailsDialog();
    setupConfirmDialog();
});

function setupSectionHighlight() {
    const links = document.querySelectorAll('.admin-sidebar [data-section]');
    const sections = ['submissions', 'users', 'courses']
        .map(function (id) { return document.getElementById(id); })
        .filter(Boolean);

    function setActive(sectionName) {
        links.forEach(function (link) {
            const isActive = link.dataset.section === sectionName;
            link.classList.toggle('active', isActive);
            if (isActive) {
                link.setAttribute('aria-current', sectionName === 'top' ? 'page' : 'location');
            } else {
                link.removeAttribute('aria-current');
            }
        });
    }

    function updateActiveSection() {
        // A section counts as current once its top passes just below the navbar.
        const offset = 140;
        let current = 'top';
        sections.forEach(function (section) {
            if (section.getBoundingClientRect().top <= offset) {
                current = section.id;
            }
        });
        // When the page cannot scroll any further, a section may never reach the top.
        // Then the section named in the URL wins if it is on screen,
        // otherwise the last section does once the visitor has scrolled down.
        const atBottom = window.innerHeight + window.scrollY >= document.documentElement.scrollHeight - 2;
        if (atBottom) {
            const hashSection = document.getElementById(window.location.hash.slice(1));
            if (hashSection && sections.includes(hashSection) &&
                hashSection.getBoundingClientRect().top < window.innerHeight) {
                current = hashSection.id;
            } else if (window.scrollY > 0 && sections.length) {
                current = sections[sections.length - 1].id;
            }
        }
        setActive(current);
    }

    window.addEventListener('scroll', updateActiveSection, { passive: true });
    window.addEventListener('hashchange', updateActiveSection);
    updateActiveSection();

    // Close the mobile menu after choosing a section link.
    const menu = document.getElementById('adminNav');
    links.forEach(function (link) {
        link.addEventListener('click', function () {
            if (menu && menu.classList.contains('show')) {
                const collapse = bootstrap.Collapse.getInstance(menu) || new bootstrap.Collapse(menu, { toggle: false });
                collapse.hide();
            }
        });
    });
}

function setupSubmissionFilter() {
    const group = document.querySelector('#submissions .filter-tabs');
    if (!group) {
        return;
    }
    const tabs = group.querySelectorAll('.filter-tab');
    const rows = document.querySelectorAll('#submissionRows tr[data-status]');
    const emptyRow = document.getElementById('submissionFilterEmpty');

    function applyFilter(filter) {
        let visible = 0;
        tabs.forEach(function (tab) {
            tab.classList.toggle('active', tab.dataset.filter === filter);
        });
        rows.forEach(function (row) {
            const show = filter === 'all' || row.dataset.status === filter;
            row.hidden = !show;
            if (show) {
                visible += 1;
            }
        });
        if (emptyRow) {
            emptyRow.hidden = visible > 0;
        }
    }

    tabs.forEach(function (tab) {
        tab.addEventListener('click', function () {
            applyFilter(tab.dataset.filter);
        });
    });
    applyFilter(group.dataset.defaultFilter || 'all');
}

function setupDetailsDialog() {
    const modalElement = document.getElementById('detailsModal');
    const body = document.getElementById('detailsBody');
    const modal = new bootstrap.Modal(modalElement);

    document.querySelectorAll('[data-details]').forEach(function (button) {
        button.addEventListener('click', function () {
            const template = document.getElementById(button.dataset.details);
            body.replaceChildren(template.content.cloneNode(true));
            modal.show();
        });
    });
}

function setupConfirmDialog() {
    const modalElement = document.getElementById('confirmModal');
    const modal = new bootstrap.Modal(modalElement);
    const title = document.getElementById('confirmTitle');
    const message = document.getElementById('confirmMessage');
    const reasonGroup = document.getElementById('reasonGroup');
    const reasonInput = document.getElementById('confirmReason');
    const confirmButton = document.getElementById('confirmButton');

    const variants = {
        approve: { label: 'نعم، اقبل وانشر', className: 'btn btn-approve' },
        reject: { label: 'رفض الطلب', className: 'btn btn-danger' },
        delete: { label: 'نعم، احذف', className: 'btn btn-danger' }
    };

    let pendingForm = null;

    document.querySelectorAll('form[data-confirm]').forEach(function (form) {
        form.addEventListener('submit', function (event) {
            if (form.dataset.confirmed === 'true') {
                return; // already confirmed: let it submit
            }
            event.preventDefault();
            pendingForm = form;

            const variant = variants[form.dataset.confirm] || variants.delete;
            title.textContent = form.dataset.confirmTitle;
            message.textContent = form.dataset.confirmMessage;
            confirmButton.textContent = variant.label;
            confirmButton.className = variant.className;

            const needsReason = form.dataset.confirm === 'reject';
            reasonGroup.hidden = !needsReason;
            reasonInput.value = '';
            modal.show();
        });
    });

    modalElement.addEventListener('shown.bs.modal', function () {
        (reasonGroup.hidden ? confirmButton : reasonInput).focus();
    });

    confirmButton.addEventListener('click', function () {
        if (!pendingForm) {
            return;
        }
        const reasonField = pendingForm.querySelector('input[name="rejection_reason"]');
        if (reasonField) {
            reasonField.value = reasonInput.value.trim();
        }
        confirmButton.disabled = true;
        pendingForm.dataset.confirmed = 'true';
        pendingForm.submit();
    });
}
