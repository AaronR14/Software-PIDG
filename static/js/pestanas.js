// Pestañas del paciente: si no caben a lo ancho, flechas a los lados (sin barras de desplazamiento).
// La flecha derecha aparece mientras quede algo a la derecha, la izquierda cuando ya se desplazó.
// Al abrir una pestaña que quedaba oculta, se desplaza sola para que se vea.
(function () {
  document.querySelectorAll(".pestanas-envoltura").forEach(function (envoltura) {
    var fila = envoltura.querySelector(".pestanas");
    var izq = envoltura.querySelector(".pestanas-flecha.izquierda");
    var der = envoltura.querySelector(".pestanas-flecha.derecha");
    if (!fila || !izq || !der) return;
    function actualizar() {
      var resto = fila.scrollWidth - fila.clientWidth - fila.scrollLeft;
      izq.hidden = fila.scrollLeft <= 2;
      der.hidden = resto <= 2;
    }
    function mover(sentido) { fila.scrollBy({ left: sentido * fila.clientWidth * 0.7, behavior: "smooth" }); }
    izq.addEventListener("click", function () { mover(-1); });
    der.addEventListener("click", function () { mover(1); });
    fila.addEventListener("scroll", actualizar, { passive: true });
    window.addEventListener("resize", actualizar);
    var activa = fila.querySelector("a.activa");
    if (activa && activa.offsetLeft + activa.offsetWidth > fila.clientWidth) {
      fila.style.scrollBehavior = "auto";
      fila.scrollLeft = activa.offsetLeft - fila.clientWidth + activa.offsetWidth + 56;
      fila.style.scrollBehavior = "";
    }
    actualizar();
  });
})();
