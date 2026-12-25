// The page works without this file: it only adds the Copy buttons.
if (navigator.clipboard) {
  const status = document.getElementById('status');
  for (const button of document.querySelectorAll('.cmd button')) {
    button.hidden = false;
    button.addEventListener('click', async () => {
      const code = button.parentElement.querySelector('code');
      let label = 'Copied';
      try {
        await navigator.clipboard.writeText(code.textContent);
      } catch {
        getSelection().selectAllChildren(code);
        label = 'Selected';
      }
      button.textContent = status.textContent = label;
      setTimeout(() => { button.textContent = 'Copy'; status.textContent = ''; }, 1800);
    });
  }
}
