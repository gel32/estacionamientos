// Interruptor de modo claro / oscuro. El tema inicial lo fija el script en <head> de base.html.
(function () {
  "use strict";
  var root = document.documentElement;
  var btn = document.querySelector("[data-theme-toggle]");
  if (!btn) return;

  function sync() { btn.setAttribute("aria-checked", String(root.getAttribute("data-theme") === "dark")); }

  function apply(theme, save) {
    root.setAttribute("data-theme", theme);
    if (save) { try { localStorage.setItem("theme", theme); } catch (e) {} }
    sync();
  }

  btn.addEventListener("click", function () {
    apply(root.getAttribute("data-theme") === "dark" ? "light" : "dark", true);
  });

  // Si el usuario nunca eligió, seguir los cambios del sistema.
  var mq = window.matchMedia("(prefers-color-scheme: dark)");
  mq.addEventListener("change", function (e) {
    var saved = null;
    try { saved = localStorage.getItem("theme"); } catch (err) {}
    if (!saved) apply(e.matches ? "dark" : "light", false);
  });

  sync();
})();
