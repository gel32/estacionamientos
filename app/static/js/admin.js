// Refresca la tabla de estadías activas cada 15 s sin recargar la página.
(function () {
  "use strict";
  const table = document.getElementById("active-body");
  if (!table) return;
  const endpoint = table.dataset.endpoint;
  const csrf = document.querySelector("meta[name=csrf-token]").content;
  const closeUrl = table.dataset.closeUrl; // contiene "/0/" como marcador de id

  function esc(s) {
    return String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  }

  function row(s) {
    const url = closeUrl.replace("/0/", "/" + s.id + "/");
    return `<tr>
      <td><span class="plate-badge sm">${esc(s.plate)}</span> <span class="muted small">${esc(s.vehicle_type)}</span></td>
      <td class="mono small" data-label="RUT">${esc(s.rut)}</td>
      <td data-label="Ingreso">${esc(s.checkin)}</td>
      <td class="num" data-label="Minutos">${s.minutes}</td>
      <td class="num" data-label="Monto"><strong>${esc(s.amount_fmt)}</strong></td>
      <td data-label="Estado"><span class="tag ${esc(s.status)}">${esc(s.status_label)}</span></td>
      <td class="actions">
        <form method="post" action="${url}" class="inline-form" onsubmit="return confirm('¿Cobrar en caja ${esc(s.plate)}?')">
          <input type="hidden" name="csrf_token" value="${esc(csrf)}"><input type="hidden" name="action" value="paid">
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
    } catch (e) {
      document.getElementById("updated-at").textContent = "sin conexión";
    }
  }

  setInterval(refresh, 15000);
})();
