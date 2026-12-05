// «Dentro de [cantidad] [días/semanas/meses/años]» llena la fecha del control a partir de hoy.
// <div data-intervalo="id_del_campo_fecha"> con <input data-cantidad> y <select data-unidad>.
// Funciona con el campo de fecha en español de fechas.js (texto dd/mm/aaaa) y con el nativo.
(function () {
  function dos(n) { return (n < 10 ? "0" : "") + n; }
  function sumar(d, cantidad, unidad) {
    if (unidad === "dias") return new Date(d.getFullYear(), d.getMonth(), d.getDate() + cantidad);
    if (unidad === "semanas") return new Date(d.getFullYear(), d.getMonth(), d.getDate() + 7 * cantidad);
    var meses = unidad === "anios" ? 12 * cantidad : cantidad;
    var r = new Date(d.getFullYear(), d.getMonth() + meses, 1);
    var ultimo = new Date(r.getFullYear(), r.getMonth() + 1, 0).getDate();
    r.setDate(Math.min(d.getDate(), ultimo));
    return r;
  }
  function calcular(caja) {
    var campo = document.getElementById(caja.dataset.intervalo);
    var cantidad = parseInt(caja.querySelector("[data-cantidad]").value, 10);
    var unidad = caja.querySelector("[data-unidad]").value || "meses";
    if (!campo || !(cantidad > 0)) return;
    var d = sumar(new Date(), cantidad, unidad);
    if (campo.type === "date" || campo.type === "hidden") {
      campo.value = d.getFullYear() + "-" + dos(d.getMonth() + 1) + "-" + dos(d.getDate());
    } else {
      campo.value = dos(d.getDate()) + "/" + dos(d.getMonth() + 1) + "/" + d.getFullYear();
    }
    campo.dispatchEvent(new Event("change", { bubbles: true }));
  }
  ["input", "change"].forEach(function (tipo) {
    document.addEventListener(tipo, function (e) {
      var caja = e.target.closest && e.target.closest("[data-intervalo]");
      if (caja && (e.target.matches("[data-cantidad]") || e.target.matches("[data-unidad]"))) calcular(caja);
    });
  });
})();
