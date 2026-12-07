/* Periodontograma: dibuja la tabla y el gráfico, y en modo edición escribe el JSON en #perio-datos.
 *
 * Datos por diente: estado, movilidad, furca{...} y por cara (v = vestibular, l = palatino/lingual)
 * ps[3], mg[3], sangrado[3], placa[3], supuracion[3], siempre en orden distal, central, mesial.
 * En pantalla los cuadrantes 1 y 4 (lado derecho del paciente, a la izquierda) se ven distal → mesial
 * y los cuadrantes 2 y 3 mesial → distal, como mirando al paciente de frente.
 * MG positivo = recesión. NIC = PS + MG.
 */
(function () {
  "use strict";
  var raiz = document.getElementById("periodontograma");
  if (!raiz) return;
  var editable = raiz.dataset.editable === "1";
  var salida = document.getElementById("perio-datos");
  var datos = JSON.parse(document.getElementById("perio-inicial").textContent || "{}") || {};
  datos.dientes = datos.dientes || {};

  var SUP = [18, 17, 16, 15, 14, 13, 12, 11, 21, 22, 23, 24, 25, 26, 27, 28];
  var INF = [48, 47, 46, 45, 44, 43, 42, 41, 31, 32, 33, 34, 35, 36, 37, 38];
  var ANCHO = 58, SITIO = ANCHO / 3, K = 5.5; // px por mm
  var NOMBRE_CARA = { v: "Vestibular", l: "Palatino" };
  var MARCAS = [["sangrado", "Sangrado", "s"], ["placa", "Placa", "p"], ["supuracion", "Supuración", "u"]];
  var ETIQ_FURCA = { v: "V", m: "M", d: "D", l: "L" };

  function furcas(n) {
    var c = Math.floor(n / 10), p = n % 10;
    if (p >= 6) return (c === 1 || c === 2) ? ["v", "m", "d"] : ["v", "l"];
    if (p === 4 && (c === 1 || c === 2)) return ["m", "d"];
    return [];
  }
  function diente(n) {
    var d = datos.dientes[n];
    if (!d) d = datos.dientes[n] = {};
    d.estado = d.estado || "presente";
    d.furca = d.furca || {};
    ["v", "l"].forEach(function (c) {
      d[c] = d[c] || {};
      ["ps", "mg"].forEach(function (m) { d[c][m] = d[c][m] || [null, null, null]; });
      MARCAS.forEach(function (m) { d[c][m[0]] = d[c][m[0]] || [false, false, false]; });
    });
    return d;
  }
  // Índices de los sitios en el orden en que se ven en pantalla.
  function orden(n) {
    var c = Math.floor(n / 10);
    return (c === 1 || c === 4) ? [0, 1, 2] : [2, 1, 0];
  }
  function num(v) { return (v === null || v === undefined || v === "") ? null : Number(v); }
  function nic(d, cara, i) {
    var ps = num(d[cara].ps[i]), mg = num(d[cara].mg[i]);
    return ps === null ? null : ps + (mg || 0);
  }
  // Color del NIC: hasta 3 mm sin color; 4-5 mm naranja; 6 mm o más rojo.
  function claseNic(v) {
    return "perio-valor nic" + (v === null ? "" : v >= 6 ? " alto" : v >= 4 ? " medio" : "");
  }
  function guardar() { if (salida) salida.value = JSON.stringify(datos); }

  function el(tag, clase, texto) {
    var e = document.createElement(tag);
    if (clase) e.className = clase;
    if (texto !== undefined && texto !== null) e.textContent = texto;
    return e;
  }

  // ------------------------------------------------------------ filas
  function fila(etiqueta, dientes, celda, clase) {
    var f = el("div", "perio-fila " + (clase || ""));
    f.appendChild(el("div", "perio-etiqueta", etiqueta));
    dientes.forEach(function (n, idx) {
      var d = diente(n);
      var c = el("div", "perio-celda" + (idx === 8 ? " medio" : "") + " estado-" + d.estado);
      if (d.estado !== "ausente") celda(c, n, d);
      f.appendChild(c);
    });
    return f;
  }

  function entrada(valor, min, max, guardarValor, titulo) {
    if (!editable) {
      var s = el("span", "perio-valor", valor === null || valor === undefined ? "" : String(valor));
      return s;
    }
    var i = el("input", "perio-num");
    i.type = "text"; i.inputMode = "numeric"; i.autocomplete = "off";
    i.value = (valor === null || valor === undefined) ? "" : String(valor);
    i.title = titulo;
    i.setAttribute("aria-label", titulo);
    i.addEventListener("input", function () {
      var t = i.value.trim();
      if (t !== "" && t !== "-" && (!/^-?\d+$/.test(t) || Number(t) < min || Number(t) > max)) {
        i.classList.add("malo");
        return;
      }
      i.classList.remove("malo");
      guardarValor(t === "" || t === "-" ? null : Number(t));
      guardar();
      redibujar();
      var avanzar = document.getElementById("perio-avanzar");
      if (avanzar && avanzar.checked && /^\d$/.test(t)) siguiente(i);
    });
    i.addEventListener("focus", function () { i.select(); });
    return i;
  }

  function siguiente(input) {
    var todos = Array.prototype.slice.call(raiz.querySelectorAll("input.perio-num"));
    var k = todos.indexOf(input);
    if (k >= 0 && k + 1 < todos.length) todos[k + 1].focus();
  }

  function filaNumeros(nombre, cara, medida, min, max, dientes) {
    return fila(nombre, dientes, function (c, n, d) {
      c.classList.add("tres");
      orden(n).forEach(function (i) {
        c.appendChild(entrada(d[cara][medida][i], min, max, function (v) { d[cara][medida][i] = v; },
          medida.toUpperCase() + " " + n + " " + NOMBRE_CARA[cara] + " " + ["distal", "central", "mesial"][i]));
      });
    }, "medida-" + medida);
  }

  function filaNic(cara, dientes) {
    return fila("NIC", dientes, function (c, n, d) {
      c.classList.add("tres");
      orden(n).forEach(function (i) {
        var v = nic(d, cara, i);
        var s = el("span", claseNic(v), v === null ? "" : String(v));
        s.dataset.nic = n + cara + i;
        c.appendChild(s);
      });
    }, "nic");
  }

  function filaMarcas(cara, marca, dientes) {
    return fila(marca[1], dientes, function (c, n, d) {
      c.classList.add("tres");
      orden(n).forEach(function (i) {
        var b = el(editable ? "button" : "span", "perio-marca " + marca[2] + (d[cara][marca[0]][i] ? " on" : ""));
        b.title = marca[1] + " " + n + " " + ["distal", "central", "mesial"][i];
        if (editable) {
          b.type = "button";
          b.setAttribute("aria-pressed", d[cara][marca[0]][i] ? "true" : "false");
          b.addEventListener("click", function () {
            d[cara][marca[0]][i] = !d[cara][marca[0]][i];
            b.classList.toggle("on");
            b.setAttribute("aria-pressed", d[cara][marca[0]][i] ? "true" : "false");
            guardar();
          });
        }
        c.appendChild(b);
      });
    }, "marca-" + marca[0]);
  }

  function filaFurca(cara, dientes) {
    var hay = dientes.some(function (n) {
      return furcas(n).some(function (k) { return cara === "v" ? k === "v" : k !== "v"; });
    });
    if (!hay) return null;
    return fila("Furca", dientes, function (c, n, d) {
      var ks = furcas(n).filter(function (k) { return cara === "v" ? k === "v" : k !== "v"; });
      if (d.estado === "implante") return;
      // En pantalla mesial y distal siguen el mismo orden que los sitios.
      if (ks.length === 2 && ks[0] === "m" && orden(n)[0] === 0) ks = ["d", "m"];
      ks.forEach(function (k) {
        var w = el("label", "perio-furca");
        if (ks.length > 1) w.appendChild(el("small", "", ETIQ_FURCA[k]));
        w.appendChild(entrada(d.furca[k], 0, 3, function (v) { d.furca[k] = v; }, "Furca " + n + " " + ETIQ_FURCA[k] + " (0-3)"));
        c.appendChild(w);
      });
    }, "furca");
  }

  function filaDientes(dientes) {
    return fila("Diente", dientes, function () {}, "dientes");
  }

  function rellenarDientes(f, dientes) {
    var celdas = f.querySelectorAll(".perio-celda");
    dientes.forEach(function (n, idx) {
      var d = diente(n);
      var c = celdas[idx];
      c.innerHTML = "";
      var b = el(editable ? "button" : "span", "perio-diente", String(n));
      var info = d.estado === "ausente" ? "ausente" : d.estado === "implante" ? "implante" : "";
      if (info) b.appendChild(el("small", "", info === "implante" ? "Imp" : "aus."));
      if (editable) {
        b.type = "button";
        b.title = "Clic: presente → ausente → implante";
        b.addEventListener("click", function () {
          d.estado = d.estado === "presente" ? "ausente" : d.estado === "ausente" ? "implante" : "presente";
          guardar();
          pintar();
        });
      }
      c.appendChild(b);
    });
  }

  var PRONOSTICOS = [["", "—"], ["F", "Favorable"], ["C", "Cuestionable"], ["D", "Desfavorable"], ["S", "Sin esperanza"]];
  function filaPronostico(dientes) {
    return fila("Pronóstico", dientes, function (c, n, d) {
      if (!editable) { c.appendChild(el("span", "perio-valor pron-" + (d.pronostico || ""), d.pronostico || "")); return; }
      var s = el("select", "perio-pron");
      s.title = "Pronóstico individual " + n + " (Kwok y Caton)";
      PRONOSTICOS.forEach(function (o) {
        var op = el("option", "", o[0] || "—");
        op.title = o[1];
        op.value = o[0];
        if ((d.pronostico || "") === o[0]) op.selected = true;
        s.appendChild(op);
      });
      s.addEventListener("change", function () { d.pronostico = s.value || null; guardar(); });
      c.appendChild(s);
    }, "pronostico");
  }

  function filaMovilidad(dientes) {
    return fila("Movilidad", dientes, function (c, n, d) {
      if (d.estado === "implante") return;
      c.appendChild(entrada(d.movilidad, 0, 3, function (v) { d.movilidad = v; }, "Movilidad " + n + " (0-3)"));
    }, "movilidad");
  }


  // ----------------------------------------------------- dibujo del diente
  // Silueta esquemática (propia, no calcada) de cada diente: corona hacia oclusal desde la línea
  // amelocementaria (y = 0 mm) y raíz hacia apical, con medidas promedio en mm.
  var FORMA = {
    // pieza: [tipo, alto de corona, largo de raíz, ancho en LAC (fracción de columna), ancho máximo]
    sup: { 1: ["incisivo", 10.5, 13, .46, .66], 2: ["incisivo", 9, 13, .38, .56], 3: ["canino", 10, 17, .48, .68],
           4: ["premolar", 8.5, 14, .5, .7], 5: ["premolar", 8.5, 14, .48, .68], 6: ["molar", 7.5, 13, .66, .9],
           7: ["molar", 7, 12.5, .62, .86], 8: ["molar", 6.5, 11, .58, .8] },
    inf: { 1: ["incisivo", 9, 12.5, .3, .44], 2: ["incisivo", 9.5, 14, .32, .46], 3: ["canino", 11, 16, .44, .62],
           4: ["premolar", 8.5, 14, .46, .64], 5: ["premolar", 8, 14.5, .46, .64], 6: ["molar", 7.5, 14, .68, .92],
           7: ["molar", 7, 13, .64, .88], 8: ["molar", 6.5, 11, .58, .82] }
  };

  function dibujoDiente(n, cara, implante, cx, y) {
    var c = Math.floor(n / 10), superior = c === 1 || c === 2;
    var f = FORMA[superior ? "sup" : "inf"][n % 10];
    var tipo = f[0], h = f[1], L = f[2], a = f[3] * ANCHO / 2, b = f[4] * ANCHO / 2;
    // Hacia distal en pantalla: cuadrantes 1 y 4 a la izquierda, 2 y 3 a la derecha.
    var dist = (c === 1 || c === 4) ? -1 : 1;
    function P(x, mm) { return (cx + x).toFixed(1) + "," + y(mm).toFixed(1); }
    function C(x1, m1, x2, m2, x3, m3) { return " C" + P(x1, m1) + " " + P(x2, m2) + " " + P(x3, m3); }

    // Corona
    var d = "M" + P(-a, 0) + C(-a, -h * .25, -b, -h * .4, -b, -h * .65);
    var lingual = cara === "l";
    if (tipo === "incisivo") {
      d += C(-b, -h * .9, -b * .85, -h, -b * .55, -h) + " L" + P(b * .55, -h) + C(b * .85, -h, b, -h * .9, b, -h * .65);
    } else if (tipo === "canino") {
      d += C(-b, -h * .82, -b * .45, -h * .88, 0, -h) + C(b * .45, -h * .88, b, -h * .82, b, -h * .65);
    } else if (tipo === "premolar") {
      var p = lingual ? .9 : 1;
      d += C(-b, -h * .85, -b * .5, -h * p, 0, -h * p) + C(b * .5, -h * p, b, -h * .85, b, -h * .65);
    } else {
      d += C(-b, -h * .95, -b * .7, -h, -b * .45, -h) + C(-b * .2, -h, -b * .12, -h * .86, 0, -h * .86) +
           C(b * .12, -h * .86, b * .2, -h, b * .45, -h) + C(b * .7, -h, b, -h * .95, b, -h * .65);
    }
    d += C(b, -h * .4, a, -h * .25, a, 0) + " Z";
    var piezas = [{ d: d, "class": "corona" }];

    if (implante) {
      var w = a * .75, Li = 11, r = "M" + P(-w, 0) + " L" + P(-w * .8, Li - 1.2) + C(-w * .7, Li, w * .7, Li, w * .8, Li - 1.2) + " L" + P(w, 0) + " Z";
      for (var k = 1.5; k < Li - 1; k += 1.5) r += " M" + P(-w * (1 - k / Li * .2), k) + " L" + P(w * (1 - k / Li * .2), k + .5);
      piezas.push({ d: r, "class": "implante" });
      return piezas;
    }

    // Raíces: inclinadas un poco hacia distal.
    var t = dist * a * .25;
    var raices;
    if (tipo === "molar" && !(superior && lingual)) {
      var fur = superior ? 4 : 3.5;
      raices = "M" + P(-a, 0) + C(-a * 1.05, L * .35, -a * .95 + t, L * .8, -a * .6 + t, L) +
               C(-a * .3 + t, L * .95, -a * .2 + t, L * .55, 0, fur) +
               C(a * .2 + t, L * .55, a * .3 + t, L * .95, a * .6 + t, L * .97) +
               C(a * .95 + t, L * .8, a * 1.05, L * .35, a, 0);
    } else {
      var ap = tipo === "molar" ? .45 : .28;
      raices = "M" + P(-a, 0) + C(-a, L * .4, -a * ap * 1.6 + t, L * .85, t, L) +
               C(a * ap * 1.6 + t, L * .85, a, L * .4, a, 0);
    }
    piezas.unshift({ d: raices, "class": "raiz" });
    return piezas;
  }

  // ----------------------------------------------------------- gráfico
  function grafico(dientes, cara, superior) {
    var NS = "http://www.w3.org/2000/svg";
    var mmArriba = 19, mmAbajo = 12;
    var alto = (mmArriba + mmAbajo) * K + 8;
    var ancho = ANCHO * dientes.length;
    var y0 = superior ? 4 + mmArriba * K : 4 + mmAbajo * K;
    function y(mm) { return superior ? y0 - mm * K : y0 + mm * K; }
    var svg = document.createElementNS(NS, "svg");
    svg.setAttribute("viewBox", "0 0 " + ancho + " " + alto);
    svg.setAttribute("class", "perio-grafico");
    svg.setAttribute("aria-label", "Gráfico " + NOMBRE_CARA[cara]);
    function nodo(tag, attrs) {
      var e = document.createElementNS(NS, tag);
      Object.keys(attrs).forEach(function (k) { e.setAttribute(k, attrs[k]); });
      svg.appendChild(e);
      return e;
    }
    dientes.forEach(function (n, t) {
      var d = diente(n);
      if (d.estado !== "presente") {
        nodo("rect", { x: t * ANCHO, y: 0, width: ANCHO, height: alto, "class": "fondo-" + d.estado });
      }
    });
    dientes.forEach(function (n, t) {
      var d = diente(n);
      if (d.estado === "ausente") return;
      dibujoDiente(n, cara, d.estado === "implante", t * ANCHO + ANCHO / 2, y).forEach(function (a) { nodo("path", a); });
    });
    for (var mm = -mmAbajo; mm <= mmArriba; mm++) {
      nodo("line", { x1: 0, x2: ancho, y1: y(mm), y2: y(mm), "class": mm === 0 ? "lac" : (mm % 3 === 0 ? "guia3" : "guia") });
    }
    dientes.forEach(function (n, t) {
      nodo("line", { x1: t * ANCHO, x2: t * ANCHO, y1: 0, y2: alto, "class": t === 8 ? "medio" : "separa" });
    });
    // Polilíneas por tramos continuos.
    var tramos = [], actual = [];
    dientes.forEach(function (n, t) {
      var d = diente(n);
      orden(n).forEach(function (i, j) {
        var ps = d.estado === "ausente" ? null : num(d[cara].ps[i]);
        var mg = d.estado === "ausente" ? null : num(d[cara].mg[i]);
        if (ps === null && mg === null) { if (actual.length) tramos.push(actual); actual = []; return; }
        actual.push({ x: t * ANCHO + (j + 0.5) * SITIO, mg: mg || 0, fondo: (mg || 0) + (ps || 0), ps: ps });
      });
    });
    if (actual.length) tramos.push(actual);
    tramos.forEach(function (pts) {
      var arriba = pts.map(function (p) { return p.x + "," + y(p.mg); });
      var abajo = pts.slice().reverse().map(function (p) { return p.x + "," + y(p.fondo); });
      nodo("polygon", { points: arriba.concat(abajo).join(" "), "class": "bolsa" });
      nodo("polyline", { points: arriba.join(" "), "class": "margen" });
      nodo("polyline", { points: pts.map(function (p) { return p.x + "," + y(p.fondo); }).join(" "), "class": "fondo" });
    });
    return svg;
  }

  function filaGrafico(dientes, cara, superior) {
    var f = el("div", "perio-fila grafico");
    var e = el("div", "perio-etiqueta");
    e.appendChild(el("strong", "", superior || cara !== "l" ? NOMBRE_CARA[cara] : "Lingual"));
    e.appendChild(el("small", "", "— margen  — fondo"));
    f.appendChild(e);
    var g = el("div", "perio-svg");
    g.appendChild(grafico(dientes, cara, superior));
    f.appendChild(g);
    return f;
  }

  // ------------------------------------------------------------ armado
  function bloqueCara(dientes, cara, superior, arriba) {
    // `arriba`: filas de la cara que van antes del gráfico (vestibular superior y lingual inferior).
    var filas = [
      filaFurca(cara, dientes),
      filaMarcas(cara, MARCAS[0], dientes),
      filaMarcas(cara, MARCAS[1], dientes),
      filaMarcas(cara, MARCAS[2], dientes),
      filaNumeros("MG", cara, "mg", -10, 15, dientes),
      filaNumeros("PS", cara, "ps", 0, 15, dientes),
      filaNic(cara, dientes),
    ].filter(Boolean);
    var g = filaGrafico(dientes, cara, superior);
    if (arriba) { filas.push(g); return filas; }
    // Debajo del gráfico va en orden inverso para que PS quede pegado al gráfico.
    var abajo = [g];
    for (var i = filas.length - 1; i >= 0; i--) abajo.push(filas[i]);
    // MG antes que PS al escribir: intercambia para conservar el orden de carga.
    return abajo;
  }

  function arcada(titulo, dientes, superior) {
    var caja = el("div", "perio-arcada");
    caja.appendChild(el("h4", "", titulo));
    var tabla = el("div", "perio-tabla");
    tabla.style.setProperty("--n", dientes.length);
    var nombreL = superior ? "Palatino" : "Lingual";
    var nums = filaDientes(dientes);
    var partes;
    if (superior) {
      partes = [nums, filaMovilidad(dientes), filaPronostico(dientes)]
        .concat(bloqueCara(dientes, "v", true, true))
        .concat(bloqueCara(dientes, "l", true, false));
    } else {
      partes = bloqueCara(dientes, "l", false, true)
        .concat(bloqueCara(dientes, "v", false, false))
        .concat([filaPronostico(dientes), filaMovilidad(dientes), nums]);
    }
    partes.forEach(function (p) { tabla.appendChild(p); });
    rellenarDientes(nums, dientes);
    tabla.querySelectorAll(".perio-fila.grafico strong").forEach(function (s) {
      if (s.textContent === "Palatino" && !superior) s.textContent = nombreL;
    });
    var envoltura = el("div", "perio-envoltura");
    envoltura.appendChild(tabla);
    caja.appendChild(envoltura);
    return caja;
  }

  function pintar() {
    var foco = document.activeElement && document.activeElement.title;
    // Al rehacerlo (marcar un diente ausente) se conserva hasta dónde se había deslizado cada arcada.
    var desplazado = Array.prototype.map.call(raiz.querySelectorAll(".perio-envoltura"), function (e) { return e.scrollLeft; });
    raiz.innerHTML = "";
    raiz.appendChild(arcada("Arcada superior", SUP, true));
    raiz.appendChild(arcada("Arcada inferior", INF, false));
    var ley = el("p", "leyenda");
    ley.innerHTML = '<span><i class="punto s"></i> Sangrado</span><span><i class="punto p"></i> Placa</span>' +
      '<span><i class="punto u"></i> Supuración</span><span><i class="linea margen"></i> Margen gingival</span>' +
      '<span><i class="linea fondo"></i> Fondo de la bolsa</span><span>NIC: <b class="nic medio">4-5</b> <b class="nic alto">≥ 6</b> mm</span>';
    raiz.appendChild(ley);
    raiz.querySelectorAll(".perio-envoltura").forEach(function (e, i) {
      if (window.activarDesliza) window.activarDesliza(e);
      if (desplazado[i]) { e.style.scrollBehavior = "auto"; e.scrollLeft = desplazado[i]; e.style.scrollBehavior = ""; }
    });
    if (foco) {
      var f = raiz.querySelector('input[title="' + foco + '"]');
      if (f) f.focus();
    }
    guardar();
  }

  // Al escribir solo cambian el NIC y los gráficos: se actualizan sin rehacer los inputs.
  function redibujar() {
    raiz.querySelectorAll("[data-nic]").forEach(function (s) {
      var k = s.dataset.nic, n = Number(k.slice(0, 2)), cara = k[2], i = Number(k[3]);
      var v = nic(diente(n), cara, i);
      s.textContent = v === null ? "" : String(v);
      s.className = claseNic(v);
    });
    raiz.querySelectorAll(".perio-arcada").forEach(function (a, idx) {
      var dientes = idx === 0 ? SUP : INF;
      a.querySelectorAll(".perio-fila.grafico").forEach(function (f) {
        var cara = f.querySelector("svg").getAttribute("aria-label").indexOf("Vestibular") >= 0 ? "v" : "l";
        var cont = f.querySelector(".perio-svg");
        cont.innerHTML = "";
        cont.appendChild(grafico(dientes, cara, idx === 0));
      });
    });
  }

  pintar();
})();
