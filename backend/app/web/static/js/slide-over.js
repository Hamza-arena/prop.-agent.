(() => {
  const container = document.getElementById('slide-over-container');
  const panel = document.getElementById('slide-over-panel');
  const content = document.getElementById('slide-over-content');
  if (!container || !panel || !content) return;

  const open = () => {
    container.classList.remove('is-hidden');
    container.setAttribute('aria-hidden', 'false');
    requestAnimationFrame(() => panel.classList.add('is-open'));
  };
  const close = () => {
    panel.classList.remove('is-open');
    window.setTimeout(() => {
      container.classList.add('is-hidden');
      container.setAttribute('aria-hidden', 'true');
      content.replaceChildren();
    }, 180);
  };

  document.addEventListener('click', (event) => {
    if (event.target.closest('[data-slide-over-open]')) open();
    if (event.target.closest('[data-slide-over-close]')) close();
  });

  document.addEventListener('htmx:afterRequest', (event) => {
    if (!event.detail.elt.matches('.offer-form')) return;
    if (event.detail.successful) {
      document.querySelectorAll('.offer-empty').forEach((emptyState) => emptyState.remove());
      close();
      return;
    }
    const error = event.detail.elt.querySelector('[data-offer-error]');
    if (error) {
      error.textContent = event.detail.xhr.responseText || 'The offer could not be submitted. Please review the form and try again.';
      error.classList.remove('is-hidden');
    }
  });
})();
