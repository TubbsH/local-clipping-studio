// The server applies the saved theme before first paint, including after restart.
(() => {
  const root = document.documentElement;
  const select = document.getElementById('app-theme');
  const feedback = document.getElementById('theme-feedback');
  select.value = root.dataset.theme || 'light';
  select.addEventListener('change', async () => {
    const previous = root.dataset.theme || 'light';
    const theme = select.value;
    root.dataset.theme = theme;
    select.disabled = true;
    feedback.textContent = '';
    feedback.classList.add('visually-hidden');
    try {
      const response = await fetch('/api/preferences', {
        method: 'POST', headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({theme})
      });
      if (!response.ok) throw new Error('Could not save your theme. Please try again.');
      feedback.textContent = `${theme === 'dark' ? 'Dark' : 'Light'} theme saved.`;
    } catch (error) {
      root.dataset.theme = previous;
      select.value = previous;
      feedback.textContent = error.message;
      feedback.classList.remove('visually-hidden');
    } finally {
      select.disabled = false;
    }
  });
})();
