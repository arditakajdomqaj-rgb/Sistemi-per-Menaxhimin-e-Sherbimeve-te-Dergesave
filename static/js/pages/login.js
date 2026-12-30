/*
 * login.js - Autentikimi i perdoruesit.
 * Sesioni krijohet ne backend permes cookie HttpOnly.
 */

(function () {
  const form = document.getElementById("login-form");
  const btn = document.getElementById("login-btn");
  const errorBox = document.getElementById("login-error");

  if (new URLSearchParams(location.search).get("expired")) {
    document.getElementById("login-info").classList.remove("d-none");
  }

  form.addEventListener("submit", async (event) => {
    event.preventDefault();

    UI.clearFieldErrors(form);
    errorBox.classList.add("d-none");

    const username = form.username.value.trim();
    const password = form.password.value;

    // Validimi i fushave
    let valid = true;

    if (!username) {
      UI.setFieldError(form, "username", "Please enter your username.");
      valid = false;
    }

    if (!password) {
      UI.setFieldError(form, "password", "Please enter your password.");
      valid = false;
    }

    if (!valid) return;

    UI.busy(btn, true, "Signing in...");

    try {
      const data = await Api.login(username, password);

      // Ridrejtimi sipas rolit
      window.location.replace(Auth.homeFor(data.user));

    } catch (err) {
      errorBox.innerHTML =
        `<i class="bi bi-exclamation-circle me-1"></i>${UI.esc(err.message)}`;

      errorBox.classList.remove("d-none");
      form.password.value = "";
      form.password.focus();
      UI.busy(btn, false);
    }
  });
})();