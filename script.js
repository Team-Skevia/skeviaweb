document.querySelectorAll("[data-year]").forEach((el) => {
  el.textContent = String(new Date().getFullYear());
});

// The contact form is delivered to inquiries@skevia.net by Web3Forms (web3forms.com).
// Paste the access key they email you between the quotes. It is meant to be public.
const FORM_KEY = "";

document.querySelectorAll("form[data-send]").forEach((form) => {
  const button = form.querySelector('[type="submit"]');
  const label = button.querySelector("span");
  const idle = label.textContent;
  const status = document.getElementById(form.dataset.status);

  // A line under the form, with a way to email us instead when sending from the page fails
  const say = (text, mail) => {
    status.textContent = text;
    if (!mail) return;
    const link = document.createElement("a");
    link.href = mail;
    link.textContent = "inquiries@skevia.net";
    status.append(" ", link, ".");
  };

  form.addEventListener("reset", () => say(""));

  // "Tell me when it's out" on the home page lands here with the note already written
  let done = "Sent. Thanks for writing.";
  if (new URLSearchParams(window.location.search).get("about") === "anvil") {
    form.elements.subject.value = "Tell me when ANVIL is out";
    form.elements.message.value = "Please tell me when ANVIL is out.";
    form.elements.email.focus();
    done = "Thanks. We’ll email you when ANVIL is out.";
  }

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (button.disabled) return;
    const data = new FormData(form);
    const email = data.get("email").trim();
    const subject = data.get("subject").trim();
    const message = data.get("message").trim();
    const mail = `mailto:inquiries@skevia.net?subject=${encodeURIComponent(subject)}&body=${encodeURIComponent(message.replace(/\r?\n/g, "\r\n"))}`;
    // Until the key is in, hand the note to the visitor's email app, as the site did before
    if (!FORM_KEY) {
      window.location.href = mail;
      return say("Opening your email app. If nothing happens, email us at", mail);
    }

    button.disabled = true;
    label.textContent = "Sending…";
    say("");
    try {
      const response = await fetch("https://api.web3forms.com/submit", {
        method: "POST",
        headers: { "Content-Type": "application/json", Accept: "application/json" },
        body: JSON.stringify({ access_key: FORM_KEY, from_name: "skevia.net", email, subject, message, ...(data.has("botcheck") && { botcheck: true }) }),
        signal: AbortSignal.timeout?.(20000),
      });
      const result = await response.json();
      if (!response.ok || !result.success) throw new Error(result.message);
      form.reset();
      say(done);
    } catch {
      say("That didn’t send. Try again, or email us at", mail);
    } finally {
      button.disabled = false;
      label.textContent = idle;
    }
  });
});

// Home film: plays once when the page opens, then rests on its last frame.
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
