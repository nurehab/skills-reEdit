// Submit page: image preview with early type/size feedback, description counter,
// and a live preview card. The server checks everything again; this is only UI.
document.addEventListener('DOMContentLoaded', function () {
    const MAX_BYTES = 5 * 1024 * 1024;
    const ALLOWED_TYPES = ['image/png', 'image/jpeg', 'image/gif', 'image/webp'];
    const TYPE_LABELS = { skill: 'مهارة', course: 'كورس' };

    const form = document.getElementById('submitForm');
    const fileInput = document.getElementById('image');
    const zone = document.getElementById('uploadZone');
    const uploadIcon = document.getElementById('uploadIcon');
    const uploadPreview = document.getElementById('imagePreview');
    const errorBox = document.getElementById('imageError');
    const title = document.getElementById('title');
    const description = document.getElementById('description');
    const counter = document.getElementById('descriptionCount');

    const previewCover = document.getElementById('previewCover');
    const previewImage = document.getElementById('previewImage');
    const previewIcon = document.getElementById('previewIcon');
    const previewType = document.getElementById('previewType');
    const previewTitle = document.getElementById('previewTitle');
    const previewDescription = document.getElementById('previewDescription');
    const defaultTitle = previewTitle.textContent;
    const defaultDescription = previewDescription.textContent;

    function showError(message) {
        errorBox.textContent = message;
        errorBox.hidden = !message;
    }

    function setImage(url) {
        uploadPreview.hidden = !url;
        uploadIcon.hidden = !!url;
        previewImage.hidden = !url;
        previewIcon.hidden = !!url;
        if (url) {
            uploadPreview.src = url;
            previewImage.src = url;
        } else {
            uploadPreview.removeAttribute('src');
            previewImage.removeAttribute('src');
        }
    }

    fileInput.addEventListener('change', function () {
        const file = fileInput.files[0];
        showError('');
        if (!file) {
            setImage(null);
            return;
        }
        if (!ALLOWED_TYPES.includes(file.type)) {
            fileInput.value = '';
            setImage(null);
            showError('نوع الصورة غير مدعوم. الأنواع المسموح بها: PNG, JPG, GIF, WEBP.');
            return;
        }
        if (file.size > MAX_BYTES) {
            fileInput.value = '';
            setImage(null);
            showError('حجم الصورة يجب ألا يتجاوز 5 ميجابايت.');
            return;
        }
        setImage(URL.createObjectURL(file));
    });

    // Drag and drop onto the upload zone.
    ['dragenter', 'dragover'].forEach(function (name) {
        zone.addEventListener(name, function (event) {
            event.preventDefault();
            zone.classList.add('is-dragover');
        });
    });
    ['dragleave', 'drop'].forEach(function (name) {
        zone.addEventListener(name, function (event) {
            event.preventDefault();
            zone.classList.remove('is-dragover');
        });
    });
    zone.addEventListener('drop', function (event) {
        if (event.dataTransfer.files.length) {
            fileInput.files = event.dataTransfer.files;
            fileInput.dispatchEvent(new Event('change'));
        }
    });

    function updateType() {
        const checked = form.querySelector('input[name="submission_type"]:checked');
        const type = checked ? checked.value : '';
        previewType.textContent = TYPE_LABELS[type] || 'النوع';
        previewCover.classList.toggle('is-skill', type === 'skill');
        previewIcon.className = 'fas preview-cover-icon ' + (type === 'course' ? 'fa-book-open' : 'fa-lightbulb');
    }

    function updateText() {
        previewTitle.textContent = title.value.trim() || defaultTitle;
        previewDescription.textContent = description.value.trim() || defaultDescription;
        counter.textContent = description.value.length;
    }

    form.querySelectorAll('input[name="submission_type"]').forEach(function (radio) {
        radio.addEventListener('change', updateType);
    });
    title.addEventListener('input', updateText);
    description.addEventListener('input', updateText);
    updateType();
    updateText();
});
