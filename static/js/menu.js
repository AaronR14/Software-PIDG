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
