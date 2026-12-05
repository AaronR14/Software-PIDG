// Recuadro para firmar con el dedo, el lápiz o el ratón. Sin librerías.
// <div data-firma> con un <canvas>, un botón [data-borrar] y un <input name="trazo">.
(function () {
  function iniciar(caja) {
    var lienzo = caja.querySelector("canvas");
    var borrar = caja.querySelector("[data-borrar]");
    var form = caja.closest("form");
    var campo = form.querySelector("input[name=trazo]");
    var aviso = caja.querySelector("[data-aviso]");
    var ctx = lienzo.getContext("2d");
    var dibujando = false, vacio = true, puntos = [];

    function ajustar() {
      var escala = window.devicePixelRatio || 1;
      var ancho = lienzo.clientWidth, alto = lienzo.clientHeight;
      var copia = null;
      if (!vacio) { copia = document.createElement("canvas"); copia.width = lienzo.width; copia.height = lienzo.height; copia.getContext("2d").drawImage(lienzo, 0, 0); }
      lienzo.width = Math.round(ancho * escala);
      lienzo.height = Math.round(alto * escala);
      ctx.setTransform(escala, 0, 0, escala, 0, 0);
      ctx.lineCap = "round"; ctx.lineJoin = "round"; ctx.strokeStyle = "#1b2430";
      if (copia) ctx.drawImage(copia, 0, 0, copia.width, copia.height, 0, 0, ancho, alto);
    }

    function punto(e) {
      var r = lienzo.getBoundingClientRect();
      return { x: e.clientX - r.left, y: e.clientY - r.top, p: e.pressure || 0.5 };
    }

    function grosor(p) { return 1.6 + Math.min(Math.max(p, 0.2), 1) * 2.4; }

    lienzo.addEventListener("pointerdown", function (e) {
      e.preventDefault();
      lienzo.setPointerCapture(e.pointerId);
      dibujando = true;
      puntos = [punto(e)];
      var a = puntos[0];
      ctx.beginPath(); ctx.fillStyle = "#1b2430"; ctx.arc(a.x, a.y, grosor(a.p) / 2, 0, Math.PI * 2); ctx.fill();
      if (vacio) { vacio = false; caja.classList.add("con-trazo"); if (aviso) aviso.hidden = true; }
    });
    lienzo.addEventListener("pointermove", function (e) {
      if (!dibujando) return;
      e.preventDefault();
      puntos.push(punto(e));
      if (puntos.length < 3) return;
      var a = puntos[puntos.length - 3], b = puntos[puntos.length - 2], c = puntos[puntos.length - 1];
      ctx.beginPath();
      ctx.lineWidth = grosor(b.p);
      ctx.moveTo((a.x + b.x) / 2, (a.y + b.y) / 2);
      ctx.quadraticCurveTo(b.x, b.y, (b.x + c.x) / 2, (b.y + c.y) / 2);
      ctx.stroke();
    });
    function soltar() { dibujando = false; puntos = []; }
    lienzo.addEventListener("pointerup", soltar);
    lienzo.addEventListener("pointercancel", soltar);

    if (borrar) borrar.addEventListener("click", function () {
      ctx.clearRect(0, 0, lienzo.width, lienzo.height);
      vacio = true; caja.classList.remove("con-trazo");
    });

    form.addEventListener("submit", function (e) {
      if (e.submitter && e.submitter.hasAttribute("formnovalidate")) return;
      if (vacio && caja.hasAttribute("data-opcional")) return;
      if (vacio) { e.preventDefault(); if (aviso) aviso.hidden = false; return; }
      campo.value = lienzo.toDataURL("image/png");
    });

    window.addEventListener("resize", ajustar);
    ajustar();
  }
  document.querySelectorAll("[data-firma]").forEach(iniciar);
})();
