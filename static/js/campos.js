// Detalles de los campos que el navegador dibuja en inglés o a la manera de Django:
// - Listas: la opción vacía «---------» se lee «Elegir…».
// - Archivos: el botón «Choose File / No file chosen» se reemplaza por «Elegir archivo…» y el nombre elegido.
(function () {
  document.querySelectorAll("select option").forEach(function (o) {
    if (o.value === "" && /^-+$/.test(o.textContent.trim())) o.textContent = "Elegir…";
  });
  document.querySelectorAll('input[type="file"]').forEach(function (c) {
    if (c.closest(".elegir-foto") || c.dataset.nativo !== undefined) return;
    var envoltura = document.createElement("span");
    envoltura.className = "archivo";
    var boton = document.createElement("label");
    boton.className = "boton secundario";
    boton.textContent = c.multiple ? "Elegir archivos…" : "Elegir archivo…";
    if (!c.id) c.id = "archivo-" + Math.random().toString(36).slice(2, 8);
    boton.htmlFor = c.id;
    var nombre = document.createElement("span");
    nombre.className = "nota";
    nombre.textContent = "Ningún archivo elegido";
    c.parentNode.insertBefore(envoltura, c);
    envoltura.append(c, boton, nombre);
    c.classList.add("oculto-accesible");
    c.addEventListener("change", function () {
      var n = c.files ? c.files.length : 0;
      nombre.textContent = n === 0 ? "Ningún archivo elegido" : n === 1 ? c.files[0].name : n + " archivos";
    });
  });
})();
