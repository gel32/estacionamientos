// Refresca la tabla de estadías activas cada 15 s sin recargar la página.
(function () {
  "use strict";
  const table = document.getElementById("active-body");
  if (!table) return;
  const endpoint = table.dataset.endpoint;
  const csrf = document.querySelector("meta[name=csrf-token]").content;
  const closeUrl = table.dataset.closeUrl; // contiene "/0/" como marcador de id
  const chargeUrl = table.dataset.chargeUrl; // abre la pantalla de cobro

  function esc(s) {
    return String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  }

  function flags(list) {
    if (!list || !list.length) return "";
    return '<div class="flags">' + list.map((f) => `<span class="tag ${esc(f.level)}">${esc(f.label)}</span>`).join("") + "</div>";
  }

  function row(s) {
    const url = closeUrl.replace("/0/", "/" + s.id + "/");
    const charge = chargeUrl.replace("/0/", "/" + s.id + "/");
    return `<tr>
      <td class="plate-cell">${s.plate_html} <span class="vehicle-desc muted small">${esc(s.vehicle || s.vehicle_type)}</span>${flags(s.flags)}</td>
      <td class="mono small" data-label="RUT">${esc(s.rut)}</td>
      <td data-label="Ingreso">${esc(s.checkin)}</td>
      <td class="num" data-label="Minutos">${s.minutes}</td>
      <td class="num" data-label="Monto"><strong>${esc(s.amount_fmt)}</strong></td>
      <td data-label="Estado"><span class="tag ${esc(s.status)}">${esc(s.status_label)}</span></td>
      <td class="actions">
        <form method="post" action="${charge}" class="inline-form">
          <input type="hidden" name="csrf_token" value="${esc(csrf)}">
          <button class="btn sm success" type="submit">Cobrar</button>
        </form>
        <form method="post" action="${url}" class="inline-form" onsubmit="return confirm('¿Anular estadía ${esc(s.plate)}?')">
          <input type="hidden" name="csrf_token" value="${esc(csrf)}"><input type="hidden" name="action" value="cancel">
          <button class="btn sm secondary" type="submit">Anular</button>
        </form>
      </td>
    </tr>`;
  }

  async function refresh() {
    try {
      const res = await fetch(endpoint, { headers: { Accept: "application/json" } });
      if (res.status === 401) { window.location.reload(); return; }
      const data = await res.json();
      table.innerHTML = data.stays.length
        ? data.stays.map(row).join("")
        : '<tr><td colspan="7" class="empty">No hay vehículos estacionados.</td></tr>';
      document.getElementById("stat-active").textContent = data.count;
      document.getElementById("stat-accrued").textContent = data.accrued_fmt;
      document.getElementById("updated-at").textContent = data.updated_at;
      const alertBox = document.getElementById("vehicle-alerts");
      if (alertBox) {
        alertBox.hidden = !data.alerts.length;
        document.getElementById("vehicle-alerts-list").textContent = data.alerts.join(" · ");
      }
    } catch (e) {
      document.getElementById("updated-at").textContent = "sin conexión";
    }
  }

  setInterval(refresh, 15000);
})();
