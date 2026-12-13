document.querySelectorAll("[data-year]").forEach((el) => {
  el.textContent = String(new Date().getFullYear());
});

(() => {
  const composer = document.querySelector(".email-composer");
  if (!composer) return;

  composer.addEventListener("submit", (event) => {
    event.preventDefault();
    const draft = new FormData(composer);
    const subject = encodeURIComponent(draft.get("subject").trim());
    const body = encodeURIComponent(draft.get("body").replace(/\r?\n/g, "\r\n"));
    window.location.href = `${composer.action}?subject=${subject}&body=${body}`;
  });
})();
