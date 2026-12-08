// Odontograma: tocar un diente lo abre en grande (panel) con sus marcas, su historia y los botones
// para registrar (caras, tipo y hallazgo). El panel se pide al servidor y se muestra en un <dialog>;
// la dirección queda con ?diente=NN para que recargar o volver deje el mismo diente abierto.
(function () {
  var dialogo = document.getElementById("panel-diente");
  var svg = document.querySelector("svg.odontograma.interactivo");
  if (!dialogo) return;
  var base = dialogo.dataset.url;
  var denticion = dialogo.dataset.denticion;
  var dia = dialogo.dataset.dia;

  function direccion(diente, parcial) {
    var p = new URLSearchParams();
    if (denticion) p.set("denticion", denticion);
    if (dia) p.set("dia", dia);
    if (diente) p.set("diente", diente);
    if (parcial) p.set("parcial", "1");
    return base + "?" + p.toString();
  }

  function marcarElegido(diente) {
    if (!svg) return;
    svg.querySelectorAll(".diente.elegido").forEach(function (g) { g.classList.remove("elegido"); });
    var g = diente && svg.querySelector('.diente[data-diente="' + diente + '"]');
    if (g) g.classList.add("elegido");
  }

  function abrir(diente, cara) {
    marcarElegido(diente);
    dialogo.setAttribute("aria-busy", "true");
    fetch(direccion(diente, true), { credentials: "same-origin" })
      .then(function (r) { if (!r.ok) throw new Error(r.status); return r.text(); })
      .then(function (html) {
        dialogo.innerHTML = html;
        dialogo.removeAttribute("aria-busy");
        preparar(cara);
        if (!dialogo.open) dialogo.showModal();
        history.replaceState(null, "", direccion(diente));
      })
      .catch(function () { location.href = direccion(diente); });
  }

  function cerrar() {
    if (dialogo.open) dialogo.close();
  }
  dialogo.addEventListener("close", function () {
    marcarElegido(null);
    history.replaceState(null, "", direccion(null).replace(/\?$/, ""));
  });
  // Clic en el fondo oscuro cierra el panel.
  dialogo.addEventListener("click", function (ev) {
    if (ev.target === dialogo) cerrar();
  });

  function preparar(cara) {
    var cont = dialogo.querySelector(".panel-diente-contenido");
    if (!cont) return;
    cont.querySelectorAll("[data-cerrar]").forEach(function (b) { b.addEventListener("click", cerrar); });
    cont.querySelectorAll("[data-ir]").forEach(function (b) {
      b.addEventListener("click", function () { if (b.dataset.ir) abrir(b.dataset.ir); });
    });
    var form = cont.querySelector("form.pad");
    var grande = cont.querySelector("svg.diente-grande");
    if (!form) return;
    function pintar() {
      if (!grande) return;
      grande.querySelectorAll(".cara").forEach(function (c) { c.classList.remove("marcada-ahora"); });
      form.querySelectorAll("[name=caras_marcadas]:checked").forEach(function (caja) {
        grande.querySelectorAll('.cara[data-cara="' + caja.value + '"]').forEach(function (c) { c.classList.add("marcada-ahora"); });
      });
    }
    form.querySelectorAll("[name=caras_marcadas]").forEach(function (caja) { caja.addEventListener("change", pintar); });
    if (grande) {
      grande.addEventListener("click", function (ev) {
        var c = ev.target.closest(".cara");
        if (!c) return;
        var caja = form.querySelector('[name=caras_marcadas][value="' + c.dataset.cara + '"]');
        if (caja) { caja.checked = !caja.checked; pintar(); }
      });
    }
    if (cara) {
      var caja = form.querySelector('[name=caras_marcadas][value="' + cara + '"]');
      if (caja) caja.checked = true;
    }
    var otro = form.querySelector(".pad-otro");
    form.querySelectorAll("[name=hallazgo]").forEach(function (r) {
      r.addEventListener("change", function () {
        otro.hidden = r.value !== "otro" || !r.checked;
        otro.required = !otro.hidden;
        if (!otro.hidden) otro.focus();
      });
    });
    pintar();
  }

  if (svg) {
    svg.addEventListener("click", function (ev) {
      var g = ev.target.closest(".diente");
      if (!g) return;
      var zona = ev.target.closest(".cara:not(.solo-dibujo)");
      var cara = zona ? zona.dataset.cara : null;
      abrir(g.dataset.diente, cara);
    });
    // Con teclado: cada diente es enfocable y se abre con Enter o espacio.
    svg.querySelectorAll(".diente").forEach(function (g) {
      g.setAttribute("tabindex", "0");
      g.setAttribute("role", "button");
      g.addEventListener("keydown", function (ev) {
        if (ev.key === "Enter" || ev.key === " ") { ev.preventDefault(); abrir(g.dataset.diente); }
      });
    });
  }
  document.querySelectorAll(".abrir-diente").forEach(function (a) {
    a.addEventListener("click", function (ev) { ev.preventDefault(); abrir(a.dataset.diente); });
  });
  // Flechas del teclado para pasar al diente vecino con el panel abierto.
  dialogo.addEventListener("keydown", function (ev) {
    if (/INPUT|TEXTAREA|SELECT/.test(ev.target.tagName)) return;
    var lado = ev.key === "ArrowLeft" ? 0 : ev.key === "ArrowRight" ? 1 : -1;
    if (lado < 0) return;
    var b = dialogo.querySelectorAll(".panel-flecha")[lado];
    if (b && b.dataset.ir) { ev.preventDefault(); abrir(b.dataset.ir); }
  });

  // La línea de tiempo arranca mostrando el día elegido (o hoy, al final).
  var dias = document.querySelector(".lt-dias");
  if (dias) {
    var activa = dias.querySelector(".activa");
    if (activa) dias.scrollLeft = activa.offsetLeft - dias.clientWidth / 2 + activa.offsetWidth / 2;
  }

  // Si la página llega con un diente elegido (después de registrar o al recargar), se abre solo.
  if (dialogo.querySelector(".panel-diente-contenido")) {
    marcarElegido(dialogo.querySelector(".panel-diente-contenido").dataset.diente);
    preparar();
    dialogo.showModal();
  }
})();
