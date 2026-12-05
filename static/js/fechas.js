// Fechas y horas siempre en español, aunque Windows o el navegador estén en inglés.
//
// Chrome y Edge dibujan <input type="date"> y "time" según el idioma del sistema
// (mm/dd/yyyy y AM/PM), sin importar el lang de la página. Aquí cada uno se reemplaza
// por un campo de texto dd/mm/aaaa (con calendario propio) o una hora con a. m./p. m. El
// campo original queda oculto con el mismo nombre y sigue enviando el valor como antes
// (aaaa-mm-dd, hh:mm), así que el servidor no cambia. Sin JavaScript se ve el nativo.
// La hora se muestra en 12 horas con a. m. / p. m. (9:30 a. m.).
//
// También traduce los avisos de validación del navegador ("Please fill out this field").
(function () {
  var MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto",
    "septiembre", "octubre", "noviembre", "diciembre"];
  var DIAS = ["Lu", "Ma", "Mi", "Ju", "Vi", "Sá", "Do"];

  function dos(n) { return (n < 10 ? "0" : "") + n; }
  function iso(d) { return d.getFullYear() + "-" + dos(d.getMonth() + 1) + "-" + dos(d.getDate()); }
  function deIso(t) {
    var m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(t || "");
    return m ? new Date(+m[1], +m[2] - 1, +m[3]) : null;
  }
  function aTexto(d) { return d ? dos(d.getDate()) + "/" + dos(d.getMonth() + 1) + "/" + d.getFullYear() : ""; }

  // "4/12/2026", "04-12-26", "04122026" → fecha; null si no es válida.
  function leerFecha(t) {
    t = (t || "").trim();
    if (!t) return null;
    var m = /^(\d{1,2})\D+(\d{1,2})\D+(\d{2}|\d{4})$/.exec(t) || /^(\d{2})(\d{2})(\d{4}|\d{2})$/.exec(t);
    if (!m) return undefined;
    var a = +m[3]; if (a < 100) a += 2000;
    var d = new Date(a, +m[2] - 1, +m[1]);
    return d.getDate() === +m[1] && d.getMonth() === +m[2] - 1 ? d : undefined;
  }

  // Lo que se envía (24 h, "14:30") → lo que se ve ("2:30 p. m.").
  function aDoce(v) {
    var m = /^(\d{2}):(\d{2})/.exec(v || "");
    if (!m) return "";
    var h = +m[1];
    return (h % 12 || 12) + ":" + m[2] + (h < 12 ? " a. m." : " p. m.");
  }

  // "9:30 a. m.", "2:30 pm", "930", "14:30" → "09:30" / "14:30"; null si vacía; undefined si no vale.
  // Sin a. m./p. m., de 1 a 6 se entiende de la tarde (el consultorio no atiende de madrugada).
  function leerHora(t) {
    t = (t || "").trim().toLowerCase();
    if (!t) return null;
    var pm = /p\.?\s*m?\.?$/.test(t), am = /a\.?\s*m?\.?$/.test(t);
    t = t.replace(/[ap]\.?\s*m?\.?$/, "").trim();
    var m = /^(\d{1,2})(?:\D+(\d{2}))?$/.exec(t) || /^(\d{1,2})(\d{2})$/.exec(t);
    if (!m) return undefined;
    var h = +m[1], mi = m[2] ? +m[2] : 0;
    if ((pm || am) && (h < 1 || h > 12)) return undefined;
    if (pm && h < 12) h += 12;
    if (am && h === 12) h = 0;
    if (!pm && !am && h >= 1 && h <= 6) h += 12;
    if (h > 23 || mi > 59) return undefined;
    return dos(h) + ":" + dos(mi);
  }

  // ---- Calendario ----
  var cal = null, calCampo = null, calMes = null;

  function cerrarCalendario() {
    if (cal) { cal.remove(); cal = null; calCampo = null; }
  }

  function dibujarCalendario() {
    var hoy = new Date(); hoy.setHours(0, 0, 0, 0);
    var elegida = leerFecha(calCampo.value);
    var primero = new Date(calMes.getFullYear(), calMes.getMonth(), 1);
    var desde = new Date(primero); desde.setDate(1 - ((primero.getDay() + 6) % 7));
    var h = '<div class="cal-cabeza"><button type="button" data-mover="-1" aria-label="Mes anterior">‹</button>' +
      "<strong>" + MESES[calMes.getMonth()] + " " + calMes.getFullYear() + "</strong>" +
      '<button type="button" data-mover="1" aria-label="Mes siguiente">›</button></div><div class="cal-dias">';
    DIAS.forEach(function (d) { h += "<span>" + d + "</span>"; });
    for (var i = 0; i < 42; i++) {
      var d = new Date(desde); d.setDate(desde.getDate() + i);
      var clases = [];
      if (d.getMonth() !== calMes.getMonth()) clases.push("fuera");
      if (+d === +hoy) clases.push("hoy");
      if (elegida && +d === +elegida) clases.push("elegida");
      h += '<button type="button" data-fecha="' + iso(d) + '" class="' + clases.join(" ") + '">' + d.getDate() + "</button>";
    }
    h += '</div><div class="cal-pie"><button type="button" data-fecha="' + iso(hoy) + '">Hoy</button>' +
      (calCampo.required ? "" : '<button type="button" data-fecha="">Borrar</button>') + "</div>";
    cal.innerHTML = h;
  }

  function abrirCalendario(campo) {
    cerrarCalendario();
    calCampo = campo;
    var base = leerFecha(campo.value) || new Date();
    calMes = new Date(base.getFullYear(), base.getMonth(), 1);
    cal = document.createElement("div");
    cal.className = "calendario";
    cal.addEventListener("mousedown", function (e) { e.preventDefault(); });  // no quitar el foco
    cal.addEventListener("click", function (e) {
      var b = e.target.closest("button"); if (!b) return;
      if (b.dataset.mover) { calMes.setMonth(calMes.getMonth() + +b.dataset.mover); dibujarCalendario(); return; }
      if (b.dataset.fecha !== undefined) {
        campo.value = aTexto(deIso(b.dataset.fecha));
        campo.dispatchEvent(new Event("change", { bubbles: true }));
        cerrarCalendario();
      }
    });
    document.body.appendChild(cal);
    dibujarCalendario();
    var r = campo.getBoundingClientRect();
    var arriba = r.bottom + 4 + cal.offsetHeight > window.innerHeight && r.top > cal.offsetHeight + 4;
    cal.style.left = Math.min(r.left + window.scrollX, window.scrollX + document.documentElement.clientWidth - cal.offsetWidth - 8) + "px";
    cal.style.top = (arriba ? r.top - cal.offsetHeight - 4 : r.bottom + 4) + window.scrollY + "px";
  }

  document.addEventListener("mousedown", function (e) {
    if (cal && !cal.contains(e.target) && e.target !== calCampo && !e.target.closest(".cal-boton")) cerrarCalendario();
  });
  document.addEventListener("keydown", function (e) { if (e.key === "Escape") cerrarCalendario(); });
  window.addEventListener("resize", cerrarCalendario);

  // ---- Reemplazo de los campos nativos ----
  function copiar(original, visible) {
    if (original.id) { visible.id = original.id; original.id = original.id + "-valor"; }
    ["required", "disabled", "autofocus"].forEach(function (a) { if (original[a]) visible[a] = true; });
    var etiqueta = original.getAttribute("aria-label"); if (etiqueta) visible.setAttribute("aria-label", etiqueta);
    visible.className = original.className;
    original.required = false;
    original.type = "hidden";
    original.after(visible);
  }

  function validar(visible, leer, aviso) {
    var v = leer(visible.value);
    visible.setCustomValidity(v === undefined ? aviso : "");
    return v;
  }

  function campoFecha(original) {
    var visible = document.createElement("input");
    visible.type = "text";
    visible.inputMode = "numeric";
    visible.autocomplete = "off";
    visible.placeholder = "dd/mm/aaaa";
    visible.value = aTexto(deIso(original.value));
    copiar(original, visible);
    visible.classList.add("campo-fecha");
    var envoltura = document.createElement("span");
    envoltura.className = "fecha-con-calendario";
    visible.before(envoltura);
    envoltura.appendChild(visible);
    var boton = document.createElement("button");
    boton.type = "button";
    boton.className = "cal-boton";
    boton.setAttribute("aria-label", "Abrir calendario");
    boton.tabIndex = -1;
    boton.innerHTML = '<svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true"><rect x="3.5" y="5" width="17" height="15" rx="2" fill="none" stroke="currentColor" stroke-width="1.8"/><path d="M3.5 10h17M8 3v4M16 3v4" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"/></svg>';
    boton.disabled = visible.disabled;
    envoltura.appendChild(boton);
    boton.addEventListener("click", function () { cal && calCampo === visible ? cerrarCalendario() : (visible.focus(), abrirCalendario(visible)); });
    var barrasPropias = false;
    visible.addEventListener("input", function (e) {
      // Pone las barras solas mientras se escribe solo números: 04122026 → 04/12/2026.
      // Si la persona escribe sus propias barras (4/12/2026), se respeta lo que escribe.
      var t = visible.value;
      if (!t) barrasPropias = false;
      if (e.data && /[\/\-.]/.test(e.data)) barrasPropias = true;
      if (!barrasPropias && e.inputType === "insertText" && /^[\d\/]+$/.test(t)) {
        var n = t.replace(/\D/g, "").slice(0, 8);
        visible.value = n.slice(0, 2) + (n.length > 2 ? "/" + n.slice(2, 4) : "") + (n.length > 4 ? "/" + n.slice(4) : "");
      }
      var d = validar(visible, leerFecha, "Fecha no válida. Escríbela como dd/mm/aaaa, por ejemplo 04/12/2026.");
      original.value = d ? iso(d) : "";
    });
    visible.addEventListener("change", function () {
      var d = validar(visible, leerFecha, "Fecha no válida. Escríbela como dd/mm/aaaa, por ejemplo 04/12/2026.");
      if (d) visible.value = aTexto(d);
      original.value = d ? iso(d) : "";
      original.dispatchEvent(new Event("change", { bubbles: true }));
    });
    visible.addEventListener("keydown", function (e) {
      if (e.key === "ArrowDown" && e.altKey) { e.preventDefault(); abrirCalendario(visible); }
    });
  }

  var horasSugeridas = null;
  function listaHoras() {
    if (horasSugeridas) return horasSugeridas.id;
    horasSugeridas = document.createElement("datalist");
    horasSugeridas.id = "horas-sugeridas";
    for (var m = 7 * 60; m <= 21 * 60; m += 15) {
      var o = document.createElement("option"); o.value = aDoce(dos(Math.floor(m / 60)) + ":" + dos(m % 60));
      horasSugeridas.appendChild(o);
    }
    document.body.appendChild(horasSugeridas);
    return horasSugeridas.id;
  }

  function campoHora(original) {
    var visible = document.createElement("input");
    visible.type = "text";
    visible.autocomplete = "off";
    visible.placeholder = "9:30 a. m.";
    visible.value = aDoce(original.value);
    visible.setAttribute("list", listaHoras());
    copiar(original, visible);
    visible.classList.add("campo-hora");
    function sincronizar(final) {
      var h = validar(visible, leerHora, "Hora no válida. Escríbela así: 9:30 a. m. o 3:00 p. m.");
      if (final && h) visible.value = aDoce(h);
      original.value = h || "";
    }
    visible.addEventListener("input", function () { sincronizar(false); });
    visible.addEventListener("change", function () { sincronizar(true); original.dispatchEvent(new Event("change", { bubbles: true })); });
  }

  // datetime-local: un campo de fecha y uno de hora que juntos llenan el original.
  function campoFechaHora(original) {
    var partes = (original.value || "").split("T");
    var f = document.createElement("input"); f.type = "date"; f.value = partes[0] || "";
    var h = document.createElement("input"); h.type = "time"; h.value = (partes[1] || "").slice(0, 5);
    f.required = h.required = original.required;
    var grupo = document.createElement("span"); grupo.className = "fecha-y-hora";
    if (original.id) f.id = original.id;
    original.id = (original.id || "fh") + "-valor";
    original.required = false;
    original.type = "hidden";
    original.after(grupo); grupo.appendChild(f); grupo.appendChild(h);
    campoFecha(f); campoHora(h);
    function juntar() { original.value = f.value && h.value ? f.value + "T" + h.value : ""; }
    f.addEventListener("change", juntar); h.addEventListener("change", juntar);
    grupo.addEventListener("input", function () { setTimeout(juntar); });
    f.removeAttribute("name"); h.removeAttribute("name");
  }

  function preparar(raiz) {
    raiz.querySelectorAll('input[type="datetime-local"]').forEach(campoFechaHora);
    raiz.querySelectorAll('input[type="date"]').forEach(campoFecha);
    raiz.querySelectorAll('input[type="time"]').forEach(campoHora);
  }

  // ---- Avisos de validación en español ----
  document.addEventListener("invalid", function (e) {
    var c = e.target, v = c.validity;
    if (v.customError) return;
    var msg = "Revisa este dato.";
    if (v.valueMissing) msg = c.type === "checkbox" ? "Marca esta casilla para seguir." :
      c.tagName === "SELECT" ? "Elige una opción de la lista." : "Completa este campo.";
    else if (v.typeMismatch && c.type === "email") msg = "Escribe un correo válido, por ejemplo nombre@gmail.com.";
    else if (v.typeMismatch) msg = "El formato no es válido.";
    else if (v.rangeUnderflow) msg = "El valor mínimo es " + c.min + ".";
    else if (v.rangeOverflow) msg = "El valor máximo es " + c.max + ".";
    else if (v.stepMismatch) {
      var dec = (c.step.split(".")[1] || "").length;
      msg = dec ? "Usa como máximo " + dec + " decimal" + (dec > 1 ? "es" : "") + "." : "Escribe un número entero.";
    }
    else if (v.tooLong) msg = "Es demasiado largo (máximo " + c.maxLength + " caracteres).";
    else if (v.tooShort) msg = "Es demasiado corto (mínimo " + c.minLength + " caracteres).";
    else if (v.patternMismatch) msg = c.title || "El formato no es válido.";
    else if (v.badInput) msg = "Escribe un número válido.";
    c.setCustomValidity(msg);
    if (c.classList.contains("campo-fecha") || c.classList.contains("campo-hora")) return;  // se validan solos al escribir
    c.addEventListener("input", function limpiar() { c.setCustomValidity(""); c.removeEventListener("input", limpiar); });
    c.addEventListener("change", function limpiar() { c.setCustomValidity(""); c.removeEventListener("change", limpiar); });
  }, true);

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", function () { preparar(document); });
  else preparar(document);
})();
