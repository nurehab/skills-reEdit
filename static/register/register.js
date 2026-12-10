// Register page: shake empty fields when the form is submitted, and show/hide the password.
document.addEventListener('DOMContentLoaded', function () {
    const form = document.querySelector('.auth-form');
    const inputs = form.querySelectorAll('input:not([type="hidden"])');

    form.addEventListener('submit', function (event) {
        let hasError = false;

        inputs.forEach(function (input) {
            if (input.value.trim() === '') {
                hasError = true;
                input.classList.add('shake');
                setTimeout(function () { input.classList.remove('shake'); }, 300);
            }
        });

        if (hasError) {
            event.preventDefault();
        }
    });

    document.querySelectorAll('[data-toggle-password]').forEach(function (button) {
        const field = document.getElementById(button.dataset.togglePassword);
        button.addEventListener('click', function () {
            const show = field.type === 'password';
            field.type = show ? 'text' : 'password';
            button.querySelector('i').className = show ? 'far fa-eye-slash' : 'far fa-eye';
            button.setAttribute('aria-label', show ? 'إخفاء كلمة المرور' : 'إظهار كلمة المرور');
        });
    });
});
