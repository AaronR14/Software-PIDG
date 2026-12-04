// En Chrome y Edge, mover la rueda del mouse sobre un campo numérico con el cursor
// adentro le suma o resta un "paso" (0,01 en montos): 60 se volvía 59,99 sin que
// nadie lo notara. Al girar la rueda sobre el campo activo, se suelta el campo:
// la página se desplaza y el número queda exactamente como se escribió.
document.addEventListener("wheel", function (e) {
  var campo = e.target;
  if (campo && campo.type === "number" && campo === document.activeElement) {
    campo.blur();
  }
}, { passive: true });
