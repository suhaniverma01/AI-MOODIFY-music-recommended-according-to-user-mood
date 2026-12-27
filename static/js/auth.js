/* Login / register / reset pages: password visibility, client-side validation. */
document.addEventListener('click', (e) => {
  const t = e.target.closest('[data-toggle-password]'); if (!t) return;
  const input = t.parentElement.querySelector('input'); const show = input.type === 'password';
  input.type = show ? 'text' : 'password';
  t.querySelector('i').className = show ? 'bi bi-eye-slash' : 'bi bi-eye';
});
document.querySelectorAll('form.needs-validation').forEach((form) => {
  const p1 = form.querySelector('[name="password1"]'), p2 = form.querySelector('[name="password2"]');
  const check = () => { if (p1 && p2) p2.setCustomValidity(p2.value && p1.value !== p2.value ? 'Passwords do not match' : ''); };
  if (p1 && p2) { p1.addEventListener('input', check); p2.addEventListener('input', check); }
  form.addEventListener('submit', (e) => {
    check();
    if (!form.checkValidity()) { e.preventDefault(); form.classList.add('was-validated'); form.reportValidity(); }
  });
});
