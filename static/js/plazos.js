// Botones «En 1 mes / 3 meses / 6 meses / 1 año» que llenan una fecha a partir de hoy.
// <div data-plazos="id_del_campo"><button data-meses="6">…</button></div>
// Funciona con el campo de fecha en español de fechas.js (texto dd/mm/aaaa) y con el nativo.
(function () {
  function dos(n) { return (n < 10 ? "0" : "") + n; }
  function sumarMeses(d, meses) {
    var dia = d.getDate();
    var r = new Date(d.getFullYear(), d.getMonth() + meses, 1);
    var ultimo = new Date(r.getFullYear(), r.getMonth() + 1, 0).getDate();
    r.setDate(Math.min(dia, ultimo));
    return r;
  }
  document.addEventListener("click", function (e) {
    var boton = e.target.closest("[data-plazos] [data-meses]");
    if (!boton) return;
    var campo = document.getElementById(boton.closest("[data-plazos]").dataset.plazos);
    if (!campo) return;
    var d = sumarMeses(new Date(), Number(boton.dataset.meses));
    if (campo.type === "date" || campo.type === "hidden") {
      campo.value = d.getFullYear() + "-" + dos(d.getMonth() + 1) + "-" + dos(d.getDate());
    } else {
      campo.value = dos(d.getDate()) + "/" + dos(d.getMonth() + 1) + "/" + d.getFullYear();
    }
    campo.dispatchEvent(new Event("change", { bubbles: true }));
    boton.parentNode.querySelectorAll("[data-meses]").forEach(function (b) { b.classList.toggle("elegido", b === boton); });
  });
})();
