// Boards: drag a card to another column to change its state (Matriz, Ruta, Bitácora).
// The server enforces each lifecycle; the board refreshes from it after every move.
//
// Markup: #board[data-editable][data-move-url=".../0/mover/"][data-refresh-url]
//   .kcol[data-estado] > .kcol-head > span (label) and .kcol-cards[data-estado]
//   .kcard[data-numero][data-allowed="a,b"][data-needs-reason="b"][data-needs-date="a"]
// A #reason-dialog (textarea) asks for a reason; a #date-dialog (input[type=date]) for a date.
(function () {
  "use strict";

  function csrfToken() {
    const meta = document.querySelector('meta[name="csrf-token"]');
    return meta ? meta.content : "";
  }

  function showMessage(text, kind, append) {
    const box = document.getElementById("board-msg");
    if (!box) return;
    if (!append) box.innerHTML = "";
    const p = document.createElement("p");
    p.className = "msg msg-" + kind;
    p.setAttribute("role", kind === "error" ? "alert" : "status");
    p.textContent = text;
    if (kind === "error") {
      // An error stays until closed: it lists what is missing, which takes a while to read.
      const close = document.createElement("button");
      close.type = "button";
      close.className = "msg-close";
      close.setAttribute("aria-label", "Cerrar");
      close.textContent = "×";
      close.addEventListener("click", () => p.remove());
      p.appendChild(close);
    } else {
      setTimeout(() => p.remove(), 4500);
    }
    box.appendChild(p);
  }

  function refresh(board) {
    // Keep the horizontal position: the columns on the right are where things get closed.
    const left = board.scrollLeft;
    const done = htmx.ajax("GET", board.dataset.refreshUrl, { target: "#board", swap: "outerHTML" });
    const restore = () => {
      const fresh = document.getElementById("board");
      if (fresh) fresh.scrollLeft = left;
    };
    if (done && done.then) done.then(restore);
    else setTimeout(restore, 300);
  }

  function move(board, numero, hacia, extra) {
    const body = new FormData();
    body.append("hacia", hacia);
    Object.entries(extra || {}).forEach(([k, v]) => body.append(k, v));
    const url = board.dataset.moveUrl.replace("/0/", "/" + numero + "/");
    fetch(url, { method: "POST", body: body, headers: { "X-CSRFToken": csrfToken() } })
      .then((r) => r.json())
      .then((data) => {
        if (data.ok) {
          showMessage(data.message, "success");
          if (data.warning) showMessage(data.warning, "warning", true);
        } else {
          showMessage((data.codigo ? data.codigo + ": " : "") + data.errors.join(" "), "error");
        }
      })
      .catch(() => showMessage("No se pudo guardar el cambio. Revisa tu conexión.", "error"))
      .finally(() => refresh(board));
  }

  // Ask in a <dialog> for the one value a move needs, then move (or put the card back).
  function ask(board, dialogId, field, numero, hacia, columnLabel) {
    const dialog = document.getElementById(dialogId);
    if (!dialog) return move(board, numero, hacia, {});
    const input = dialog.querySelector("textarea, input");
    const title = dialog.querySelector("h2");
    if (title) title.textContent = columnLabel;
    input.value = input.dataset.default || "";
    dialog.onclose = function () {
      if (dialog.returnValue === "ok" && input.value.trim()) {
        move(board, numero, hacia, { [field]: input.value.trim() });
      } else {
        refresh(board); // put the card back
      }
    };
    dialog.showModal();
    input.focus();
  }

  function list(el, key) {
    return (el.dataset[key] || "").split(",").filter(Boolean);
  }

  function init(root) {
    const board = root.id === "board" ? root : root.querySelector && root.querySelector("#board");
    if (!board || !board.dataset.editable || typeof Sortable === "undefined") return;
    const columns = board.querySelectorAll(".kcol");

    board.querySelectorAll(".kcol-cards").forEach(function (cards) {
      Sortable.create(cards, {
        group: {
          name: board.dataset.group || "board",
          put: (to, from, dragEl) => list(dragEl, "allowed").includes(to.el.dataset.estado),
        },
        draggable: ".kcard",
        filter: ".kcard:not([data-allowed]), .kcard[data-allowed='']",
        preventOnFilter: false,
        sort: false,
        animation: 150,
        delay: 150,
        delayOnTouchOnly: true,
        onStart: function (evt) {
          const allowed = list(evt.item, "allowed");
          board.classList.add("dragging");
          columns.forEach((c) => c.classList.toggle("drop-ok", allowed.includes(c.dataset.estado)));
        },
        onEnd: function (evt) {
          board.classList.remove("dragging");
          columns.forEach((c) => c.classList.remove("drop-ok"));
          if (evt.from === evt.to) return;
          const hacia = evt.to.dataset.estado;
          const numero = evt.item.dataset.numero;
          const label = evt.to.closest(".kcol").querySelector(".kcol-head span").textContent.trim();
          if (list(evt.item, "needsReason").includes(hacia)) {
            ask(board, "reason-dialog", "motivo", numero, hacia, label);
          } else if (list(evt.item, "needsDate").includes(hacia)) {
            ask(board, "date-dialog", "fecha_real", numero, hacia, label);
          } else {
            move(board, numero, hacia, {});
          }
        },
      });
    });
  }

  document.addEventListener("DOMContentLoaded", () => init(document));
  document.addEventListener("htmx:load", (evt) => init(evt.detail.elt));
})();
