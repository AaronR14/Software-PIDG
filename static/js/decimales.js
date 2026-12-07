// Montos con coma decimal (110,50), como en el resto de la pantalla, aunque Chrome esté en inglés.
//
// Los <input type="number"> con decimales (step 0.01, 0.0001…) se vuelven campos de texto que
// muestran coma. Se acepta escribir con coma o con punto, y con puntos de miles (1.234,50).
// Al enviar el formulario se convierten a 1234.50, que es lo que el servidor espera.
(function () {
  // "1.234,50" · "1234,5" · "1234.50" → "1234.50"; "" si está vacío; el texto tal cual si no se entiende.
  function normalizar(t) {
    t = (t || "").trim().replace(/\s/g, "");
    if (!t) return "";
    if (t.indexOf(",") >= 0) t = t.replace(/\./g, "").replace(",", ".");
    else if ((t.match(/\./g) || []).length > 1) t = t.replace(/\./g, "");
    return /^-?\d*\.?\d+$/.test(t) ? t : (t.replace(",", "."));
  }
  function aComa(t) { return (t || "").replace(".", ","); }
  window.leerDecimal = function (t) { var n = parseFloat(normalizar(t)); return isNaN(n) ? NaN : n; };

  var campos = document.querySelectorAll('input[type="number"][step*="."]');
  campos.forEach(function (c) {
    c.type = "text";
    c.inputMode = "decimal";
    c.autocomplete = "off";
    c.classList.add("decimal");
    c.value = aComa(c.value);
    c.addEventListener("blur", function () {
      var n = normalizar(c.value);
      if (/^-?\d*\.?\d+$/.test(n)) c.value = aComa(n);
    });
  });
  document.addEventListener("submit", function (e) {
    e.target.querySelectorAll("input.decimal").forEach(function (c) { c.value = normalizar(c.value); });
  }, true);
})();
