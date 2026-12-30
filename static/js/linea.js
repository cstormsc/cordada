// Ruta · Línea de tiempo: draws the activities as dots on a calendar, one lane per frente.
//
// Data comes from the server in #tl-data (apps/ruta/linea.py). The same items are already
// on the page as a list (#tl-agenda): that is what phones and screen readers get, and
// what "Lista" shows. Hovering a dot peeks at it; click, tap or Enter pins the card with
// a link to the activity. Arrow keys move between the dots of a lane; Escape closes.
(function () {
  "use strict";

  const STACK = 3; // marks that touch stack up to three rows, then fold into "+N"
  const GAP = 22; // px between marks in the same row
  const WEEK_PX = 16; // px per day in the week scale
  const store = (k, v) => { try { return v === undefined ? localStorage.getItem(k) : localStorage.setItem(k, v); } catch (e) { return null; } };

  function d(s) { return new Date(s + "T12:00:00"); }
  function days(a, b) { return Math.round((b - a) / 864e5); }
  function fmt(x) { return x ? d(x).toLocaleDateString("es", { day: "numeric", month: "short" }) : "—"; }
  function el(tag, cls, text) {
    const n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text !== undefined) n.textContent = text;
    return n;
  }

  function init() {
    const root = document.getElementById("tl");
    const source = document.getElementById("tl-data");
    const agenda = document.getElementById("tl-agenda");
    const pop = document.getElementById("tl-pop");
    if (!agenda) return;
    const data = source ? JSON.parse(source.textContent) : null;
    const key = "tl-" + (root ? root.dataset.client : "") + "-";
    const state = {
      scale: store(key + "scale") || "mes",
      view: store(key + "view") || "linea",
      collapsed: new Set(JSON.parse(store(key + "collapsed") || "[]")),
    };
    if (!root) state.view = "lista";

    // ---- Switches
    function sync() {
      document.querySelectorAll("[data-scale]").forEach((b) => b.setAttribute("aria-pressed", b.dataset.scale === state.scale));
      document.querySelectorAll("[data-view]").forEach((b) => b.setAttribute("aria-pressed", b.dataset.view === state.view));
      document.body.classList.toggle("tl-lista", state.view === "lista");
      document.querySelector(".tl-scale")?.toggleAttribute("hidden", state.view === "lista" || !root);
      document.querySelector(".tl-view")?.toggleAttribute("hidden", !root);
    }
    document.querySelectorAll("[data-scale]").forEach((b) => b.addEventListener("click", () => {
      state.scale = b.dataset.scale; store(key + "scale", state.scale); sync(); draw();
    }));
    document.querySelectorAll("[data-view]").forEach((b) => b.addEventListener("click", () => {
      state.view = b.dataset.view; store(key + "view", state.view); sync(); draw();
    }));
    sync();
    if (!root || !data) return;

    const scroll = root.querySelector(".tl-scroll");
    const canvas = root.querySelector(".tl-canvas");
    const labels = root.querySelector(".tl-labels");
    const START = d(data.start), END = d(data.end), TODAY = d(data.today);

    // ---- Card (peek on hover, pinned on click)
    let pinned = null, timer = null;
    function card(i) {
      const box = el("div");
      box.append(el("div", "tl-pop-code", i.codigo + " · " + i.frente_label), el("h3", "", i.titulo));
      const dl = el("dl");
      const estado = el("span", "state", i.estado_label);
      estado.dataset.flujo = "actividad"; estado.dataset.estado = i.estado;
      const fecha = el("span", "", i.no_planificada && !i.plan ? fmt(i.real) : fmt(i.plan) + (i.real ? " → " + fmt(i.real) : ""));
      const extra = el("span", "");
      if (i.no_planificada && !i.plan) { extra.textContent = " · No planificada"; extra.className = "muted"; }
      else if (i.atrasada) { extra.textContent = ` · ${i.delay} día${i.delay === 1 ? "" : "s"} de atraso`; extra.className = "error"; }
      else if (i.hecha && i.delay > 0) { extra.textContent = ` · +${i.delay} día${i.delay === 1 ? "" : "s"}`; extra.className = "error"; }
      else if (i.hecha) { extra.textContent = " · a tiempo"; extra.className = "ok"; }
      for (const [k, v] of [["Estado", estado], ["Fecha", [fecha, extra]], ["Responsable", el("span", "", i.responsable || "—")]]) {
        dl.append(el("dt", "", k));
        const dd = el("dd"); dd.append(...[].concat(v)); dl.append(dd);
      }
      const link = el("a", "tl-pop-link", "Ver actividad →"); link.href = i.url;
      box.append(dl, link);
      return box;
    }
    function list(items) {
      const box = el("div");
      box.append(el("h3", "", items.length + " actividades más"));
      const ul = el("ul");
      items.forEach((i) => { const li = el("li"); const a = el("a", "", i.codigo + " · " + i.titulo); a.href = i.url; li.append(a); ul.append(li); });
      box.append(ul);
      return box;
    }
    function show(btn, content, pin) {
      close(false);
      pop.replaceChildren(content);
      pop.hidden = false;
      pop.classList.toggle("peek", !pin);
      const r = btn.getBoundingClientRect(), w = pop.offsetWidth, h = pop.offsetHeight;
      pop.style.left = Math.min(Math.max(8, r.left + r.width / 2 - w / 2), innerWidth - w - 8) + "px";
      pop.style.top = (r.bottom + h + 8 > innerHeight ? r.top - h - 6 : r.bottom + 6) + "px";
      if (pin) { pinned = btn; btn.setAttribute("aria-expanded", "true"); }
    }
    function close(refocus) {
      clearTimeout(timer);
      pop.hidden = true;
      if (pinned) {
        pinned.setAttribute("aria-expanded", "false");
        if (refocus) pinned.focus();
        pinned = null;
      }
    }
    function wire(btn, content) {
      btn.setAttribute("aria-expanded", "false");
      btn.setAttribute("aria-haspopup", "dialog");
      btn.addEventListener("mouseenter", () => { if (pinned) return; clearTimeout(timer); timer = setTimeout(() => show(btn, content(), false), 150); });
      btn.addEventListener("mouseleave", () => { clearTimeout(timer); if (!pinned) close(false); });
      btn.addEventListener("click", (e) => { e.stopPropagation(); if (pinned === btn) close(false); else show(btn, content(), true); });
      btn.addEventListener("keydown", (e) => {
        if (e.key !== "ArrowRight" && e.key !== "ArrowLeft") return;
        const marks = [...btn.parentNode.querySelectorAll(".tl-dot, .tl-more")].sort((a, b) => parseFloat(a.style.left) - parseFloat(b.style.left));
        const next = marks[marks.indexOf(btn) + (e.key === "ArrowRight" ? 1 : -1)];
        if (next) { e.preventDefault(); next.focus(); }
      });
    }
    document.addEventListener("click", (e) => { if (!pop.contains(e.target)) close(false); });
    document.addEventListener("keydown", (e) => { if (e.key === "Escape" && !pop.hidden) close(true); });
    addEventListener("scroll", () => { if (!pinned) close(false); }, true);

    function aria(i) {
      let s = `${i.codigo}, ${i.titulo}, ${i.estado_label}`;
      s += i.plan ? `, planificada ${fmt(i.plan)}` : ", no planificada";
      if (i.real) s += `, hecha ${fmt(i.real)}`;
      if (i.atrasada) s += `, ${i.delay} días de atraso`;
      if (i.responsable) s += `, responsable ${i.responsable}`;
      return s;
    }

    // ---- Drawing
    function draw() {
      close(false);
      if (state.view !== "linea") return;
      const total = days(START, END);
      const width = state.scale === "mes" ? Math.max(scroll.clientWidth, 560) : total * WEEK_PX;
      const px = width / total;
      const X = (s) => days(START, d(s)) * px;
      canvas.style.width = width + "px";
      canvas.replaceChildren();
      labels.querySelectorAll(".tl-lane-label").forEach((n) => n.remove());

      const head = el("div", "tl-head");
      const phaseRow = el("div", "tl-phase-row"), monthRow = el("div", "tl-month-row");
      head.append(phaseRow, monthRow);
      canvas.append(head);
      data.phases.forEach((p, n) => {
        const band = el("div", "tl-band b" + (n % 4));
        band.style.left = X(p.start) + "px"; band.style.width = (X(p.end) - X(p.start)) + "px";
        canvas.append(band);
        const lab = el("div", "tl-phase", p.name); lab.style.left = X(p.start) + "px";
        lab.style.maxWidth = (X(p.end) - X(p.start)) + "px";
        phaseRow.append(lab);
      });
      data.months.forEach((m, n) => {
        const first = n === 0 || d(m.start).getMonth() === 0;
        const lab = el("div", "tl-month", d(m.start).toLocaleDateString("es", first ? { month: "long", year: "numeric" } : { month: "long" }));
        lab.style.left = X(m.start) + "px"; lab.style.width = (X(m.end) - X(m.start)) + "px";
        monthRow.append(lab);
      });
      if (state.scale === "semana") {
        for (let w = new Date(START); w < END; w.setDate(w.getDate() + 7)) {
          const t = el("div", "tl-week"); t.style.left = days(START, w) * px + "px"; canvas.append(t);
        }
      }
      if (data.cima) {
        const cima = el("div", "tl-cima"); cima.style.left = X(data.cima) + "px";
        cima.append(el("span", "", "Cima " + fmt(data.cima)));
        canvas.append(cima);
      }
      const hoy = el("div", "tl-hoy"); hoy.style.left = X(data.today) + "px";
      hoy.append(el("span", "", "Hoy"));
      canvas.append(hoy);

      data.lanes.forEach((lane) => {
        const items = data.items.filter((i) => i.frente === lane.id).sort((a, b) => d(a.plan || a.when) - d(b.plan || b.when));
        const rows = Array.from({ length: STACK }, () => []), folded = [];
        items.forEach((i) => {
          const x = X(i.when);
          const lo = i.plan && i.real ? Math.min(X(i.plan), x) : x;
          const hi = i.atrasada ? X(data.today) : x;
          const r = rows.findIndex((row) => !row.length || lo - row[row.length - 1].hi > GAP);
          const mark = { i, x, hi };
          if (r === -1) folded.push(mark); else { mark.row = r; rows[r].push(mark); }
        });
        const used = Math.max(1, rows.filter((r) => r.length).length);
        const collapsed = state.collapsed.has(String(lane.id));
        const height = collapsed ? "2.6rem" : 1.8 + 1.6 * used + "rem";

        const label = el("div", "tl-lane-label"); label.style.height = height;
        const toggle = el("button", "tl-fold", collapsed ? "▸" : "▾");
        toggle.type = "button";
        toggle.setAttribute("aria-expanded", String(!collapsed));
        toggle.setAttribute("aria-label", (collapsed ? "Mostrar " : "Plegar ") + lane.name);
        toggle.addEventListener("click", () => {
          const k = String(lane.id);
          state.collapsed.has(k) ? state.collapsed.delete(k) : state.collapsed.add(k);
          store(key + "collapsed", JSON.stringify([...state.collapsed]));
          draw();
          labels.querySelector(`[data-lane="${k}"] .tl-fold`)?.focus();
        });
        const text = el("div");
        text.append(el("strong", "", lane.name));
        const count = el("small", "", `${lane.count} ${lane.count === 1 ? "actividad" : "actividades"}`);
        if (lane.late) count.append(" · ", el("b", "", `${lane.late} atrasada${lane.late === 1 ? "" : "s"}`));
        text.append(count);
        label.dataset.lane = lane.id;
        label.append(toggle, text);
        labels.append(label);

        const row = el("div", "tl-lane" + (collapsed ? " collapsed" : "")); row.style.height = height;
        canvas.append(row);
        if (collapsed) {
          const xs = items.map((i) => X(i.plan || i.when)).concat(items.map((i) => X(i.when)));
          const bar = el("div", "tl-density");
          bar.style.left = Math.min(...xs) + "px"; bar.style.width = Math.max(8, Math.max(...xs) - Math.min(...xs)) + "px";
          row.append(bar);
          return;
        }
        rows.flat().forEach(({ i, x, row: r }) => {
          const y = 1.25 + r * 1.6 + "rem";
          if (i.hecha && i.plan && i.real && i.delay !== 0) {
            const ghost = el("div", "tl-ghost"); ghost.style.left = X(i.plan) + "px"; ghost.style.top = y;
            const line = el("div", "tl-line tono-" + i.tono);
            line.style.left = Math.min(X(i.plan), x) + "px"; line.style.width = Math.abs(x - X(i.plan)) + "px"; line.style.top = y;
            row.append(ghost, line);
          }
          if (i.atrasada) {
            const tail = el("div", "tl-tail"); tail.style.left = x + "px"; tail.style.width = X(data.today) - x + "px"; tail.style.top = y;
            row.append(tail);
          }
          const dot = el("button", "tl-dot tono-" + i.tono + (i.hecha ? " done" : "") + (i.no_planificada && !i.plan ? " square" : ""));
          dot.type = "button";
          dot.style.left = x + "px"; dot.style.top = y;
          if (i.verificada) dot.dataset.glyph = "✓";
          else if (i.atrasada && state.scale === "semana") dot.dataset.glyph = "!";
          dot.setAttribute("aria-label", aria(i));
          wire(dot, () => card(i));
          row.append(dot);
        });
        if (folded.length) {
          const more = el("button", "tl-more", "+" + folded.length);
          more.type = "button";
          more.style.left = folded[0].x + 14 + "px"; more.style.top = "1.25rem";
          more.setAttribute("aria-label", `${folded.length} actividades más en ${lane.name}`);
          wire(more, () => list(folded.map((m) => m.i)));
          row.append(more);
        }
      });
      if (state.scale === "semana") scroll.scrollLeft = X(data.today) - scroll.clientWidth / 3;
    }

    let resized = null;
    addEventListener("resize", () => { clearTimeout(resized); resized = setTimeout(draw, 120); });
    draw();
  }

  document.addEventListener("DOMContentLoaded", init);
})();
