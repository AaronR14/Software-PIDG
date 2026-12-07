// Buscador de pacientes en formularios (nueva cita, nuevo control).
// Al escribir pide al servidor los primeros resultados; con flechas ↑ ↓ y Enter
// se elige sin el ratón. El paciente elegido va en un campo oculto. Si no aparece,
// la última opción registra un paciente nuevo con lo mínimo, sin salir del formulario.
(function () {
  var ESPERA_MS = 180;

  function iniciar(caja) {
    var valor = caja.querySelector(".bp-valor");
    var elegido = caja.querySelector(".bp-elegido");
    var nombre = caja.querySelector(".bp-nombre");
    var zonaBuscar = caja.querySelector(".bp-buscar");
    var texto = caja.querySelector(".bp-texto");
    var lista = caja.querySelector(".bp-lista");
    var estado = caja.querySelector(".bp-estado");
    var nuevo = caja.querySelector(".bp-nuevo");
    var errores = caja.querySelector(".bp-errores");
    var form = caja.closest("form");
    var opciones = [];
    var activa = -1;
    var temporizador = null;
    var pedido = 0;
    var AYUDA = estado.textContent;

    function cerrarLista() {
      lista.hidden = true;
      lista.innerHTML = "";
      texto.setAttribute("aria-expanded", "false");
      texto.removeAttribute("aria-activedescendant");
      opciones = [];
      activa = -1;
    }

    function marcar(i) {
      opciones.forEach(function (o, j) { o.el.setAttribute("aria-selected", j === i ? "true" : "false"); });
      activa = i;
      if (i >= 0) {
        texto.setAttribute("aria-activedescendant", opciones[i].el.id);
        opciones[i].el.scrollIntoView({ block: "nearest" });
      } else {
        texto.removeAttribute("aria-activedescendant");
      }
    }

    function opcion(id, principal, secundario, accion, clase) {
      var li = document.createElement("li");
      li.id = texto.id + "_op" + opciones.length;
      li.setAttribute("role", "option");
      li.setAttribute("aria-selected", "false");
      if (clase) li.className = clase;
      var fuerte = document.createElement("strong");
      fuerte.textContent = principal;
      li.appendChild(fuerte);
      if (secundario) {
        var peque = document.createElement("small");
        peque.textContent = secundario;
        li.appendChild(peque);
      }
      // mousedown para que el clic gane al blur del cuadro de texto.
      li.addEventListener("mousedown", function (e) { e.preventDefault(); accion(); });
      lista.appendChild(li);
      opciones.push({ el: li, accion: accion });
    }

    function mostrar(datos, q) {
      lista.innerHTML = "";
      opciones = [];
      datos.resultados.forEach(function (p) {
        opcion(p.id, p.nombre, p.detalle, function () { elegir(p); });
      });
      opcion(null, "Registrar paciente nuevo", "«" + q + "» no es quien busco", function () { abrirNuevo(q); }, "bp-opcion-nuevo");
      lista.hidden = false;
      texto.setAttribute("aria-expanded", "true");
      var n = datos.resultados.length;
      estado.textContent = n === 0 ? "Ningún paciente coincide." :
        datos.hay_mas ? "Primeros " + n + " resultados. Escribe más para afinar." :
        n === 1 ? "1 paciente encontrado." : n + " pacientes encontrados.";
      marcar(n > 0 ? 0 : -1);
    }

    function buscar() {
      var q = texto.value.trim();
      clearTimeout(temporizador);
      estado.classList.remove("error");
      if (q.replace(/\s/g, "").length < 2) {
        cerrarLista();
        estado.textContent = AYUDA;
        return;
      }
      temporizador = setTimeout(function () {
        var este = ++pedido;
        estado.textContent = "Buscando…";
        fetch(caja.dataset.urlBuscar + "?q=" + encodeURIComponent(q), { headers: { "X-Requested-With": "fetch" }, credentials: "same-origin" })
          .then(function (r) { if (!r.ok) throw new Error(r.status); return r.json(); })
          .then(function (datos) { if (este === pedido && texto.value.trim() === q) mostrar(datos, q); })
          .catch(function () { if (este === pedido) estado.textContent = "No se pudo buscar. Revisa la conexión e intenta de nuevo."; });
      }, ESPERA_MS);
    }

    function avisarCorreo(p) {
      // La casilla «Enviar la cita por correo» depende del correo del paciente elegido.
      var casilla = form && form.querySelector('input[name$="enviar_correo"]');
      if (!casilla) return;
      var ayuda = casilla.closest(".campo") && casilla.closest(".campo").querySelector("small:not(.error)");
      var base = "Le llega con botones para guardarla en su calendario. También se avisa si cambia la hora o se cancela.";
      casilla.checked = !!p.email;
      if (ayuda) ayuda.textContent = p.email ? "Se envía a " + p.email + ". " + base :
        p.nombres + " no tiene correo registrado en su ficha: agrégalo para poder enviarle la cita.";
    }

    function elegir(p) {
      valor.value = p.id;
      nombre.innerHTML = "";
      var fuerte = document.createElement("strong");
      fuerte.textContent = p.nombre;
      nombre.appendChild(fuerte);
      if (p.detalle) {
        var peque = document.createElement("small");
        peque.textContent = p.detalle;
        nombre.appendChild(peque);
      }
      cerrarLista();
      cerrarNuevo();
      zonaBuscar.hidden = true;
      elegido.hidden = false;
      avisarCorreo(p);
      caja.querySelector(".bp-cambiar").focus();
    }

    function cambiar() {
      valor.value = "";
      elegido.hidden = true;
      zonaBuscar.hidden = false;
      texto.value = "";
      estado.textContent = AYUDA;
      texto.focus();
    }

    function cerrarNuevo() {
      nuevo.hidden = true;
      caja.querySelector(".bp-abrir-nuevo").hidden = false;
    }

    function campoNuevo(n) { return nuevo.querySelector('[data-campo="' + n + '"]'); }

    function abrirNuevo(q) {
      cerrarLista();
      nuevo.querySelectorAll("input").forEach(function (i) { i.value = ""; });
      errores.textContent = "";
      // Lo escrito se aprovecha: números van a cédula o teléfono, palabras a nombres y apellidos.
      var limpio = (q || "").trim();
      if (/^[\d\s.\-+]+$/.test(limpio)) {
        campoNuevo(/^(\+|0)/.test(limpio) ? "telefono" : "cedula").value = limpio;
      } else if (limpio) {
        var partes = limpio.split(/\s+/);
        var mitad = Math.ceil(partes.length / 2);
        campoNuevo("nombres").value = partes.slice(0, mitad).join(" ");
        campoNuevo("apellidos").value = partes.slice(mitad).join(" ");
      }
      nuevo.hidden = false;
      caja.querySelector(".bp-abrir-nuevo").hidden = true;
      var primero = ["nombres", "apellidos"].map(campoNuevo).filter(function (i) { return !i.value; })[0];
      (primero || campoNuevo("cedula")).focus();
    }

    function guardarNuevo() {
      var datos = new FormData();
      var token = form && form.querySelector('input[name="csrfmiddlewaretoken"]');
      if (token) datos.append("csrfmiddlewaretoken", token.value);
      nuevo.querySelectorAll("[data-campo]").forEach(function (i) { datos.append(i.dataset.campo, i.value); });
      var boton = caja.querySelector(".bp-guardar-nuevo");
      boton.disabled = true;
      errores.textContent = "";
      fetch(caja.dataset.urlNuevo, { method: "POST", body: datos, credentials: "same-origin" })
        .then(function (r) { return r.json().then(function (j) { return { ok: r.ok, j: j }; }); })
        .then(function (res) {
          if (res.ok) {
            elegir(res.j.paciente);
            estado.textContent = res.j.paciente.nombre + " quedó registrado.";
          } else {
            errores.textContent = (res.j.errores || ["No se pudo registrar."]).join(" ");
            if (res.j.existente) {
              // La cédula ya existe: ofrecer elegir a ese paciente en vez de repetirlo.
              var usar = document.createElement("button");
              usar.type = "button";
              usar.className = "enlace";
              usar.textContent = "Elegir a " + res.j.existente.nombre;
              usar.addEventListener("click", function () { elegir(res.j.existente); });
              errores.appendChild(usar);
            }
          }
        })
        .catch(function () { errores.textContent = "No se pudo registrar. Revisa la conexión e intenta de nuevo."; })
        .finally(function () { boton.disabled = false; });
    }

    texto.addEventListener("input", buscar);
    texto.addEventListener("focus", function () { if (texto.value.trim()) buscar(); });
    texto.addEventListener("blur", function () { setTimeout(cerrarLista, 120); });
    texto.addEventListener("keydown", function (e) {
      if (e.key === "ArrowDown" && opciones.length) { e.preventDefault(); marcar((activa + 1) % opciones.length); }
      else if (e.key === "ArrowUp" && opciones.length) { e.preventDefault(); marcar((activa - 1 + opciones.length) % opciones.length); }
      else if (e.key === "Enter") { e.preventDefault(); if (activa >= 0) opciones[activa].accion(); }
      else if (e.key === "Escape" && !lista.hidden) { e.preventDefault(); cerrarLista(); }
    });
    caja.querySelector(".bp-cambiar").addEventListener("click", cambiar);
    caja.querySelector(".bp-abrir-nuevo").addEventListener("click", function () { abrirNuevo(texto.value); });
    caja.querySelector(".bp-guardar-nuevo").addEventListener("click", guardarNuevo);
    caja.querySelector(".bp-cancelar-nuevo").addEventListener("click", function () { cerrarNuevo(); texto.focus(); });
    nuevo.addEventListener("keydown", function (e) {
      if (e.key === "Enter") { e.preventDefault(); guardarNuevo(); }
      else if (e.key === "Escape") { e.preventDefault(); cerrarNuevo(); texto.focus(); }
    });
    if (form) form.addEventListener("submit", function (e) {
      if (!valor.value) {
        e.preventDefault();
        if (!nuevo.hidden) { campoNuevo("nombres").focus(); return; }
        estado.textContent = "Elige al paciente de la lista antes de guardar.";
        estado.classList.add("error");
        zonaBuscar.hidden = false;
        texto.focus();
      }
    });
    // En la PC el cursor queda listo para escribir; en el teléfono no se abre el teclado solo.
    if (!valor.value && caja.hasAttribute("data-enfocar") && window.matchMedia("(pointer: fine)").matches) texto.focus();
  }

  document.querySelectorAll(".buscador-paciente").forEach(iniciar);
})();
