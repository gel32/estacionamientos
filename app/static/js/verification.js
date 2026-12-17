// Cuenta regresiva para mostrar "Continuar sin verificar" (el servidor vuelve a validar el tiempo).
(function () {
  "use strict";
  const box = document.querySelector("[data-skip-in]");
  if (!box) return;
  let left = parseInt(box.dataset.skipIn, 10) || 0;
  const wait = box.querySelector("[data-skip-wait]");
  const form = box.querySelector("[data-skip-form]");
  const count = box.querySelector("[data-skip-countdown]");

  function tick() {
    if (left <= 0) {
      wait.hidden = true;
      form.hidden = false;
      return;
    }
    count.textContent = Math.floor(left / 60) + ":" + String(left % 60).padStart(2, "0");
    left -= 1;
    setTimeout(tick, 1000);
  }
  tick();
})();
