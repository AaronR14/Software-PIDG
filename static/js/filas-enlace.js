// Filas de tabla clicables: una fila con data-href abre esa página al hacer clic en
// cualquier parte de ella, no solo en el nombre. Los enlaces, botones y campos de la
// fila siguen haciendo lo suyo. Ctrl/Cmd + clic o clic con la rueda abren otra pestaña.
(function () {
  var INTERACTIVOS = "a, button, input, select, textarea, label, summary, form";

  function destino(e) {
    if (e.target.closest(INTERACTIVOS)) return null;
    var fila = e.target.closest("tr[data-href]");
    if (!fila) return null;
    // Si el usuario está seleccionando texto (para copiar una cédula, por ejemplo), no navegar.
    var seleccion = window.getSelection && window.getSelection().toString();
    if (seleccion) return null;
    return fila.getAttribute("data-href");
  }

  document.addEventListener("click", function (e) {
    if (e.button !== 0) return;
    var url = destino(e);
    if (!url) return;
    if (e.ctrlKey || e.metaKey || e.shiftKey) window.open(url, "_blank");
    else window.location.href = url;
  });

  document.addEventListener("auxclick", function (e) {
    if (e.button !== 1) return;
    var url = destino(e);
    if (url) window.open(url, "_blank");
  });
})();
