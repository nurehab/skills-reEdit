// Edit profile: preview the new picture before saving (type and 5 MB are checked here and on the server).
document.addEventListener('DOMContentLoaded', function () {
    const input = document.getElementById('avatar');
    const preview = document.getElementById('avatarPreview');
    const error = document.getElementById('avatarError');
    const original = preview.innerHTML;
    const TYPES = ['image/png', 'image/jpeg', 'image/gif', 'image/webp'];

    input.addEventListener('change', function () {
        const file = input.files[0];
        error.hidden = true;
        preview.innerHTML = original;
        if (!file) {
            return;
        }
        if (!TYPES.includes(file.type) || file.size > 5 * 1024 * 1024) {
            input.value = '';
            error.textContent = !TYPES.includes(file.type)
                ? 'نوع الصورة غير مدعوم. الأنواع المسموح بها: PNG, JPG, GIF, WEBP.'
                : 'حجم الصورة يجب ألا يتجاوز 5 ميجابايت.';
            error.hidden = false;
            return;
        }
        const img = document.createElement('img');
        img.alt = '';
        img.src = URL.createObjectURL(file);
        preview.replaceChildren(img);
    });
});
