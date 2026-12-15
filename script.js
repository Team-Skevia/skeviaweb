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

// Home film: plays once when the page opens, then rests on the open laptop.
// The words over it appear once it has finished. With reduced motion it does not play.
(() => {
  const video = document.querySelector(".hero-video");
  if (!video) return;
  const hero = video.closest(".hero");

  const playing = (on) => hero.classList.toggle("is-playing", on);
  const rest = () => {
    video.poster = video.dataset.still;
    playing(false);
  };

  video.addEventListener("play", () => playing(true));
  video.addEventListener("pause", () => playing(false));
  video.addEventListener("ended", () => playing(false));

  if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
    rest();
  } else {
    // Started here rather than with the autoplay attribute, so reduced motion never sees it move.
    // Autoplay can be refused (battery saver, data saver): show the finished shot instead.
    const started = video.play();
    if (started) started.catch(rest);
    // On a connection too slow to start the film, don't keep the words waiting.
    setTimeout(() => {
      if (video.currentTime === 0) playing(false);
    }, 4000);
  }
})();
