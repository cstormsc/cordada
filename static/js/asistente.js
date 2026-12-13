// Field-guide assistant chat: shows the question at once, a "thinking" bubble while the
// local model answers, sends with Enter (Shift+Enter for a new line) and keeps the newest
// message in view.
document.addEventListener("DOMContentLoaded", () => {
  const form = document.getElementById("chat-form");
  const chat = document.getElementById("chat");
  if (!form || !chat) return;
  const textarea = form.querySelector("textarea");
  const abajo = () => chat.lastElementChild?.scrollIntoView({ block: "end" });
  abajo();

  textarea.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.shiftKey && !e.isComposing) {
      e.preventDefault();
      if (textarea.value.trim()) form.requestSubmit();
    }
  });

  form.addEventListener("htmx:beforeRequest", (e) => {
    if (e.detail.elt !== form) return;
    chat.querySelector(".chat-vacio")?.remove();
    const pendiente = document.createElement("div");
    pendiente.id = "chat-pendiente";
    const pregunta = document.createElement("div");
    pregunta.className = "burbuja burbuja-persona";
    pregunta.textContent = textarea.value.trim();
    const pensando = document.createElement("div");
    pensando.className = "burbuja burbuja-asistente burbuja-pensando";
    pensando.textContent = form.dataset.pensando;
    pendiente.append(pregunta, pensando);
    chat.append(pendiente);
    abajo();
  });

  form.addEventListener("htmx:afterRequest", (e) => {
    if (e.detail.elt !== form) return;
    document.getElementById("chat-pendiente")?.remove();
    if (e.detail.successful) form.reset();
    abajo();
    textarea.focus();
  });
});
