// Tablas en el teléfono: cada fila se muestra como una tarjeta, con el nombre de cada
// columna al lado de su valor (así no hay que desplazar de lado). Este script solo pone
// a cada celda el título de su columna (data-etiqueta); el diseño lo hace app.css.
// Una tabla con la clase «no-apilar» se queda como tabla.
(function () {
  document.querySelectorAll("table.tabla:not(.no-apilar)").forEach(function (tabla) {
    var cabeza = tabla.tHead && tabla.tHead.rows[tabla.tHead.rows.length - 1];
    if (!cabeza) return;
    var titulos = [];
    Array.prototype.forEach.call(cabeza.cells, function (th) {
      var texto = th.textContent.replace(/\s+/g, " ").trim();
      for (var i = 0; i < (th.colSpan || 1); i++) titulos.push(texto);
    });
    tabla.classList.add("apilable");
    Array.prototype.forEach.call(tabla.tBodies, function (cuerpo) {
      Array.prototype.forEach.call(cuerpo.rows, function (fila) {
        var col = 0, primera = true;
        Array.prototype.forEach.call(fila.cells, function (celda) {
          var titulo = (celda.colSpan || 1) > 1 ? "" : (titulos[col] || "");
          celda.setAttribute("data-etiqueta", titulo);
          if (celda.colSpan > 1) celda.classList.add("tm-ancha");
          else if (primera && titulo) { celda.classList.add("tm-titulo"); primera = false; }
          if (!titulo && !celda.textContent.trim() && !celda.querySelector("input, button, a, select, img, svg")) celda.classList.add("tm-vacia");
          col += celda.colSpan || 1;
        });
      });
    });
    if (tabla.tFoot) Array.prototype.forEach.call(tabla.tFoot.rows, function (fila) { fila.classList.add("tm-pie"); });
  });
})();
