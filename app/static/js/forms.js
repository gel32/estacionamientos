// Formato y validación en el cliente (el servidor siempre revalida).
(function () {
  "use strict";

  // ---------- RUT ----------
  function cleanRut(v) { return (v || "").replace(/[^0-9kK]/g, "").toUpperCase(); }

  function computeDv(body) {
    let sum = 0, factor = 2;
    for (let i = body.length - 1; i >= 0; i--) {
      sum += parseInt(body[i], 10) * factor;
      factor = factor === 7 ? 2 : factor + 1;
    }
    const res = 11 - (sum % 11);
    return res === 11 ? "0" : res === 10 ? "K" : String(res);
  }

  function formatRut(v) {
    const c = cleanRut(v);
    if (c.length < 2) return c;
    const body = c.slice(0, -1).replace(/K/g, ""), dv = c.slice(-1);
    return body.replace(/\B(?=(\d{3})+(?!\d))/g, ".") + "-" + dv;
  }

  function isValidRut(v) {
    const c = cleanRut(v);
    if (c.length < 8) return false;
    const body = c.slice(0, -1), dv = c.slice(-1);
    if (!/^\d+$/.test(body)) return false;
    const n = parseInt(body, 10);
    return n >= 1000000 && n <= 99999999 && computeDv(body) === dv;
  }

  // ---------- Patente ----------
  const CONS = "BCDFGHJKLPRSTVWXYZ";
  const PLATE_PATTERNS = [
    new RegExp("^[" + CONS + "]{4}\\d{2}$"), // BBBB12
    /^[A-Z]{2}\d{4}$/,                        // AB1234
    new RegExp("^[" + CONS + "]{3}0\\d{2}$"), // BBB012 moto
    new RegExp("^[" + CONS + "]{3}\\d{2}$"),  // BBB12 moto
    /^[A-Z]{2}\d{3}$/,                        // AB123 moto
  ];
  function normalizePlate(v) { return (v || "").replace(/[\s\-.·_]/g, "").toUpperCase(); }
  function isValidPlate(v) { const p = normalizePlate(v); return PLATE_PATTERNS.some((r) => r.test(p)); }

  function mark(el, ok, hasValue) {
    el.classList.toggle("is-valid", hasValue && ok);
    el.classList.toggle("is-invalid", hasValue && !ok);
    const msg = document.getElementById(el.id + "-msg");
    if (msg) msg.hidden = !hasValue || ok;
  }

  document.querySelectorAll("input[data-rut]").forEach((el) => {
    el.addEventListener("input", () => {
      el.value = formatRut(el.value);
      mark(el, isValidRut(el.value), cleanRut(el.value).length >= 8);
    });
    el.addEventListener("blur", () => mark(el, isValidRut(el.value), el.value.length > 0));
  });

  document.querySelectorAll("input[data-plate]").forEach((el) => {
    el.addEventListener("input", () => {
      const pos = el.selectionStart;
      const before = el.value.length;
      el.value = normalizePlate(el.value).slice(0, 6);
      const diff = before - el.value.length;
      try { el.setSelectionRange(pos - diff, pos - diff); } catch (e) { /* noop */ }
      mark(el, isValidPlate(el.value), el.value.length >= 5);
    });
    el.addEventListener("blur", () => mark(el, isValidPlate(el.value), el.value.length > 0));
  });

  // Evita doble envío de formularios.
  document.querySelectorAll("form[data-once]").forEach((form) => {
    form.addEventListener("submit", () => {
      form.querySelectorAll("button[type=submit]").forEach((b) => {
        setTimeout(() => { b.disabled = true; }, 0);
      });
    });
  });
})();
