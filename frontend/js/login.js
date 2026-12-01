(() => {
  const form = document.getElementById("login-form");
  const message = document.getElementById("login-message");
  fetch("/auth/status", { cache: "no-store" }).then((r) => r.json()).then((state) => {
    if (!state.authentication_required) window.location.replace("/");
    else if (state.authenticated) window.location.replace("/");
  }).catch(() => { message.textContent = "Could not contact the authentication service."; });
  form.addEventListener("submit", async (event) => {
    event.preventDefault(); if (!form.reportValidity()) return;
    const button = form.querySelector("button"); button.disabled = true; message.textContent = "Signing in…";
    try {
      const response = await fetch("/auth/login", { method: "POST", headers: { "Content-Type": "application/json", Accept: "application/json" }, body: JSON.stringify({ username: document.getElementById("username").value, password: document.getElementById("password").value }) });
      const result = await response.json(); if (!response.ok) throw new Error(result.detail || "Sign-in failed.");
      window.location.replace("/");
    } catch (error) { message.textContent = error.message; }
    finally { button.disabled = false; }
  });
})();
