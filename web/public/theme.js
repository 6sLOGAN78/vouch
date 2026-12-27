// Runs before the page is drawn, so a dark screen never flashes white. The choice stays on this computer.
(function () {
  var system = matchMedia("(prefers-color-scheme: dark)");
  function apply() {
    var saved = null;
    try { saved = localStorage.getItem("vouch-theme"); } catch (e) { /* storage is blocked: follow the system */ }
    document.documentElement.dataset.theme = saved === "dark" || saved === "light" ? saved : system.matches ? "dark" : "light";
  }
  apply();
  system.addEventListener("change", apply);
  addEventListener("storage", apply);
})();
