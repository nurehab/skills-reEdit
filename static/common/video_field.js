// Video input (submit, add course and profile forms): show the pane of the chosen mode (current / link / file),
// check the chosen file early (type and 50 MB; the server checks again) and preview it before upload.
document.addEventListener('DOMContentLoaded', function () {
    const MAX_BYTES = 50 * 1024 * 1024;
    const EXTENSIONS = ['mp4', 'm4v', 'mov', 'webm', 'ogg', 'ogv'];

    document.querySelectorAll('[data-video-field]').forEach(function (box) {
        const radios = box.querySelectorAll('input[name="video_mode"]');
        const panes = box.querySelectorAll('.video-pane');
        const file = box.querySelector('input[type="file"]');
        const label = box.querySelector('[data-video-label]');
        const error = box.querySelector('[data-video-error]');
        const preview = box.querySelector('[data-video-preview]');
        const link = box.querySelector('input[name="video_link"]');
        const defaultLabel = label.textContent;
        let previewUrl = null;

        function showPane() {
            const checked = box.querySelector('input[name="video_mode"]:checked');
            const mode = checked ? checked.value : 'none';
            panes.forEach(function (pane) { pane.hidden = pane.dataset.pane !== mode; });
            link.required = mode === 'link';
        }
        radios.forEach(function (radio) { radio.addEventListener('change', showPane); });
        showPane();

        file.addEventListener('change', function () {
            const chosen = file.files[0];
            error.hidden = true;
            label.textContent = defaultLabel;
            if (previewUrl) { URL.revokeObjectURL(previewUrl); previewUrl = null; }
            preview.hidden = true;
            preview.removeAttribute('src');
            if (!chosen) {
                return;
            }
            const extension = chosen.name.split('.').pop().toLowerCase();
            let problem = '';
            if (!EXTENSIONS.includes(extension)) {
                problem = 'نوع الفيديو غير مدعوم. الأنواع المسموح بها: MP4, MOV, WEBM, OGG.';
            } else if (chosen.size > MAX_BYTES) {
                problem = 'حجم الفيديو يجب ألا يتجاوز 50 ميجابايت.';
            }
            if (problem) {
                file.value = '';
                error.textContent = problem;
                error.hidden = false;
                return;
            }
            label.textContent = chosen.name + ' · ' + (chosen.size / 1024 / 1024).toFixed(1) + ' ميجا';
            previewUrl = URL.createObjectURL(chosen);
            preview.src = previewUrl;
            preview.hidden = false;
        });
    });
});
