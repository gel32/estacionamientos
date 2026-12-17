// Pantalla de cobro del operador: detecta cuando el cliente pagó desde su celular.
(function () {
  "use strict";
  const box = document.getElementById("charge");
  if (!box) return;

  async function check() {
    try {
      const res = await fetch(box.dataset.statusUrl, { headers: { Accept: "application/json" } });
      if (res.status === 401) { window.location.reload(); return; }
      const data = await res.json();
      if (!data.open) {
        const done = document.getElementById("charge-done");
        done.textContent = "Pago recibido" + (data.provider ? " con " + data.provider : "") + ". Volviendo al panel…";
        done.hidden = false;
        done.scrollIntoView({ behavior: "smooth", block: "center" });
        setTimeout(() => { window.location.href = box.dataset.doneUrl; }, 2500);
        return;
      }
    } catch (e) { /* sin conexión: se reintenta */ }
    setTimeout(check, 5000);
  }
  setTimeout(check, 5000);
})();
