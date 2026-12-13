// ===== Menú móvil =====
const toggle = document.querySelector('.nav-toggle');
const menu = document.querySelector('.nav-menu');
if (toggle && menu) {
  toggle.addEventListener('click', () => {
    const open = toggle.getAttribute('aria-expanded') === 'true';
    toggle.setAttribute('aria-expanded', String(!open));
    menu.classList.toggle('open');
  });
  // Cerrar al click en enlace
  menu.querySelectorAll('a').forEach(a => a.addEventListener('click', () => {
    toggle.setAttribute('aria-expanded', 'false');
    menu.classList.remove('open');
  }));
}

// ===== Formulario (demo: simula envío) =====
const form = document.getElementById('form-contacto');
const statusEl = document.getElementById('form-status');
if (form) {
  form.addEventListener('submit', async (e) => {
    e.preventDefault();
    const btn = form.querySelector('button[type="submit"]');
    const original = btn.textContent;
    btn.disabled = true; btn.textContent = 'Enviando…';
    statusEl.textContent = ''; statusEl.className = 'sr-only';

    // Simulación de fetch
    await new Promise(r => setTimeout(r, 1000));
    const ok = Math.random() > 0.2; // 80% éxito

    if (ok) {
      statusEl.textContent = '¡Mensaje enviado correctamente!';
      statusEl.className = 'sr-only success';
      form.reset();
    } else {
      statusEl.textContent = 'Error al enviar. Inténtalo de nuevo.';
      statusEl.className = 'sr-only error';
    }
    statusEl.removeAttribute('hidden');
    btn.disabled = false; btn.textContent = original;
  });
}

// ===== Year dinámico en footer (opcional) =====
const yearEl = document.querySelector('.site-footer time');
if (yearEl) yearEl.textContent = new Date().getFullYear();