// En pantallas angostas el menú de la izquierda se esconde y se abre con el botón ☰.
document.addEventListener("click", function (e) {
  var boton = e.target.closest(".abrir-menu");
  if (boton) {
    var abierto = document.body.classList.toggle("menu-abierto");
    boton.setAttribute("aria-expanded", abierto ? "true" : "false");
  } else if (document.body.classList.contains("menu-abierto") && !e.target.closest(".menu-lateral")) {
    document.body.classList.remove("menu-abierto");
    document.querySelector(".abrir-menu").setAttribute("aria-expanded", "false");
  }
});
document.addEventListener("keydown", function (e) {
  if (e.key === "Escape" && document.body.classList.contains("menu-abierto")) {
    document.body.classList.remove("menu-abierto");
    var boton = document.querySelector(".abrir-menu");
    if (boton) { boton.setAttribute("aria-expanded", "false"); boton.focus(); }
  }
});

// Secciones plegables: cada usuario las deja abiertas o cerradas y se recuerda en este equipo.
document.addEventListener("click", function (e) {
  var boton = e.target.closest(".menu-plegar");
  if (!boton) return;
  var grupo = boton.closest(".menu-grupo");
  var plegada = grupo.classList.toggle("plegada");
  boton.setAttribute("aria-expanded", plegada ? "false" : "true");
  var nav = boton.closest(".menu-secciones");
  var clave = "menu-plegadas-" + nav.getAttribute("data-usuario");
  var guardado = {};
  try { guardado = JSON.parse(localStorage.getItem(clave) || "{}"); } catch (err) {}
  guardado[grupo.getAttribute("data-grupo")] = plegada;
  try { localStorage.setItem(clave, JSON.stringify(guardado)); } catch (err) {}
});
// Las animaciones del menú se activan después de cargar, para que no se vea plegarse al abrir cada página.
requestAnimationFrame(function () { document.documentElement.classList.add("menu-listo"); });
