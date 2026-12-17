// Gráfico de ocupación por hora del panel (SVG propio, sin librerías).
// Datos: {days, hours: [{hour, label, count}], peak, stays} desde /admin/api/ocupacion.
(function () {
  "use strict";
  const card = document.getElementById("occupancy");
  if (!card) return;

  const SVG_NS = "http://www.w3.org/2000/svg";
  const chartEl = document.getElementById("occ-chart");
  const tooltip = document.getElementById("occ-tooltip");
  const summary = document.getElementById("occ-summary");
  const tableBody = document.getElementById("occ-table");
  const buttons = card.querySelectorAll(".segmented button");
  let data = JSON.parse(document.getElementById("occ-data").textContent);

  const PERIOD_TEXT = { 1: "hoy", 7: "los últimos 7 días", 30: "los últimos 30 días" };
  const plural = (n) => (n === 1 ? "1 vehículo" : n + " vehículos");
  const range = (h) => `${String(h).padStart(2, "0")}:00–${String((h + 1) % 24).padStart(2, "0")}:00`;

  function el(name, attrs, text) {
    const node = document.createElementNS(SVG_NS, name);
    for (const k in attrs) node.setAttribute(k, attrs[k]);
    if (text != null) node.textContent = text;
    return node;
  }

  // Máximo "redondo" del eje y y sus marcas (enteros).
  function niceScale(max) {
    if (max <= 4) return { top: Math.max(max, 1), step: 1 };
    const raw = max / 4;
    const mag = Math.pow(10, Math.floor(Math.log10(raw)));
    const step = [1, 2, 5, 10].map((m) => m * mag).find((s) => s >= raw);
    return { top: Math.ceil(max / step) * step, step };
  }

  // Columna con extremo superior redondeado (4px) y base recta.
  function barPath(x, y, w, h) {
    const r = Math.min(4, w / 2, h);
    return `M${x},${y + h}V${y + r}Q${x},${y} ${x + r},${y}H${x + w - r}Q${x + w},${y} ${x + w},${y + r}V${y + h}Z`;
  }

  function render() {
    const width = chartEl.clientWidth;
    const height = chartEl.clientHeight;
    if (!width) return;
    const m = { top: 22, right: 4, bottom: 22, left: 28 };
    const plotW = width - m.left - m.right;
    const plotH = height - m.top - m.bottom;
    const counts = data.hours.map((h) => h.count);
    const max = Math.max(...counts);
    const { top, step } = niceScale(max);
    const y = (v) => m.top + plotH - (v / top) * plotH;
    const band = plotW / 24;
    const barW = Math.max(2, Math.min(24, band - 2)); // tope de 24px y 2px de aire entre columnas
    const labelEvery = width < 520 ? 6 : 3;

    const svg = el("svg", { viewBox: `0 0 ${width} ${height}`, role: "img",
      "aria-label": `Vehículos estacionados por hora del día en ${PERIOD_TEXT[data.days]}` });

    for (let v = 0; v <= top; v += step) {
      svg.append(el("line", { class: "grid", x1: m.left, x2: width - m.right, y1: y(v), y2: y(v) }));
      svg.append(el("text", { class: "axis-label", x: m.left - 6, y: y(v) + 4, "text-anchor": "end" }, v));
    }

    if (max === 0) {
      svg.append(el("text", { class: "empty-msg", x: m.left + plotW / 2, y: m.top + plotH / 2,
        "text-anchor": "middle" }, "Sin vehículos en este período"));
    }

    data.hours.forEach((h, i) => {
      const cx = m.left + band * i + band / 2;
      if (i % labelEvery === 0) {
        svg.append(el("text", { class: "axis-label", x: cx, y: height - 6, "text-anchor": "middle" }, h.label.slice(0, 2)));
      }
      let bar = null;
      if (h.count > 0) {
        const by = y(h.count);
        bar = el("path", { class: "bar", d: barPath(cx - barW / 2, by, barW, m.top + plotH - by) });
        svg.append(bar);
      }
      // Etiqueta sólo en la hora punta (no un número en cada barra).
      if (data.peak && h.hour === data.peak.hour) {
        svg.append(el("text", { class: "value-label", x: cx, y: y(h.count) - 6, "text-anchor": "middle" }, h.count));
      }
      // Zona de hover/foco: toda la columna, más grande que la barra.
      const hit = el("rect", { class: "hit", x: m.left + band * i, y: m.top, width: band, height: plotH,
        tabindex: "0", "aria-label": `${range(h.hour)}: ${plural(h.count)}` });
      const show = () => {
        if (bar) bar.classList.add("is-hover");
        tooltip.innerHTML = `${range(h.hour)}<br><strong>${plural(h.count)}</strong>`;
        tooltip.style.left = chartEl.offsetLeft + cx + "px";
        const isPeak = data.peak && h.hour === data.peak.hour; // no tapar su etiqueta
        tooltip.style.top = chartEl.offsetTop + (h.count > 0 ? y(h.count) : m.top + plotH) - (isPeak ? 18 : 0) + "px";
        tooltip.hidden = false;
      };
      const hide = () => { if (bar) bar.classList.remove("is-hover"); tooltip.hidden = true; };
      hit.addEventListener("mouseenter", show);
      hit.addEventListener("focus", show);
      hit.addEventListener("mouseleave", hide);
      hit.addEventListener("blur", hide);
      svg.append(hit);
    });

    chartEl.replaceChildren(svg);
  }

  function renderText() {
    summary.textContent = data.peak
      ? `Hora punta en ${PERIOD_TEXT[data.days]}: ${range(data.peak.hour)} · ${plural(data.peak.count)}`
      : `Sin vehículos registrados en ${PERIOD_TEXT[data.days]}.`;
    tableBody.innerHTML = data.hours
      .map((h) => `<tr><td>${range(h.hour)}</td><td class="num">${h.count}</td></tr>`)
      .join("");
    buttons.forEach((b) => b.setAttribute("aria-pressed", String(Number(b.dataset.days) === data.days)));
  }

  async function load(days) {
    try {
      const res = await fetch(`${card.dataset.endpoint}?dias=${days}`, { headers: { Accept: "application/json" } });
      if (res.status === 401) { window.location.reload(); return; }
      data = await res.json();
      renderText();
      render();
    } catch (e) {
      summary.textContent = "No se pudo actualizar el gráfico (sin conexión).";
    }
  }

  buttons.forEach((b) => b.addEventListener("click", () => load(Number(b.dataset.days))));
  new ResizeObserver(render).observe(chartEl);
  setInterval(() => load(data.days), 60000); // refresca cada minuto
  renderText();
  render();
})();
