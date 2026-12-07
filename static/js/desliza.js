// Contenido más ancho que la pantalla (odontograma, periodontograma, semana de la agenda en el teléfono):
// en vez de barra de desplazamiento, flechas a los lados como en las pestañas del paciente.
// Se desliza con el dedo o con las flechas; cada flecha aparece solo si queda algo de ese lado.
(function () {
  var FLECHA = { izquierda: "m14.5 6-6 6 6 6", derecha: "m9.5 6 6 6-6 6" };
  function boton(lado, texto) {
    var b = document.createElement("button");
    b.type = "button";
    b.className = "pestanas-flecha " + lado;
    b.tabIndex = -1;
    b.hidden = true;
    b.setAttribute("aria-label", texto);
    b.innerHTML = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="' + FLECHA[lado] + '"/></svg>';
    return b;
  }
  function activar(caja) {
    if (caja.parentNode && caja.parentNode.classList.contains("desliza")) return;
    var envoltura = document.createElement("div");
    envoltura.className = "desliza" + (caja.classList.contains("agenda-grilla") ? " desliza-agenda" : "") +
      (caja.classList.contains("perio-envoltura") ? " desliza-perio" : "");
    caja.parentNode.insertBefore(envoltura, caja);
    envoltura.appendChild(caja);
    var izq = boton("izquierda", "Ver lo anterior");
    var der = boton("derecha", "Ver lo siguiente");
    envoltura.appendChild(izq);
    envoltura.appendChild(der);
    function actualizar() {
      izq.hidden = caja.scrollLeft <= 2;
      der.hidden = caja.scrollWidth - caja.clientWidth - caja.scrollLeft <= 2;
    }
    function mover(sentido) { caja.scrollBy({ left: sentido * caja.clientWidth * 0.7, behavior: "smooth" }); }
    izq.addEventListener("click", function () { mover(-1); });
    der.addEventListener("click", function () { mover(1); });
    caja.addEventListener("scroll", actualizar, { passive: true });
    window.addEventListener("resize", actualizar);
    // La semana abre en el día de hoy si queda fuera de la vista.
    var hoy = caja.querySelector(".ag-dia-cab.hoy");
    var esquina = caja.querySelector(".ag-esquina");
    if (hoy && hoy.offsetLeft + hoy.offsetWidth > caja.clientWidth) caja.scrollLeft = hoy.offsetLeft - (esquina ? esquina.offsetWidth : 0);
    actualizar();
  }
  // El periodontograma se dibuja con su propio script y lo llama al pintarse.
  window.activarDesliza = activar;
  document.querySelectorAll(".odontograma-envoltura, .agenda-grilla, .perio-envoltura").forEach(activar);
})();
