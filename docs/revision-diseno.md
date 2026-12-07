# Revisión de diseño con Impeccable (diciembre de 2026)

Se revisaron todas las pantallas con Impeccable (`/impeccable critique`: revisión de diseño más el detector
automático) antes de usar el programa con pacientes reales. El contexto del producto para Impeccable está en
`PRODUCT.md`. Capturas de antes y después en `docs/capturas/revision-diseno/`.

## Qué cambió

- **Caja del día:** sumaba solo el último pago de cada medio y de cada odontólogo (error de cálculo). Ahora el
  total, el desglose y el «esperado» del cierre coinciden con la lista de pagos.
- **Agenda de la semana:** cuadrícula por horas (8:00 a. m. a 6:00 p. m., se estira si hay citas fuera). Cada
  cita ocupa su duración; las que se cruzan van lado a lado. Color por odontólogo (leyenda arriba, clic para ver
  solo a uno). Al tocar una cita se abren sus botones de siempre. Clic en un hueco: nueva cita a esa hora. Las
  canceladas no ocupan lugar y se cuentan en el día. Código en `apps/agenda/grilla.py`.
- **Cobrar:** el monto propuesto ya descuenta el saldo a favor; resumen tipo recibo con «A cobrar» y, si es en
  bolívares, el monto en Bs con la tasa.
- **Montos con coma** en todas las casillas (110,50), aunque Chrome esté en inglés (`static/js/decimales.js`).
  Se acepta escribir con punto o con coma.
- **Casillas y listas** con un solo estilo; «---------» se lee «Elegir…»; el botón de archivo dice «Elegir
  archivo…» (`static/js/campos.js`).
- **Saldos** como «Debe 75,00 USD», «A favor 35,00 USD» o «Al día», en vez de números con signo.
- **Cabecera del paciente:** Agendar, WhatsApp, Correo y Llamar como botones con nombre; un botón principal según
  quién la usa (Nueva evolución para el odontólogo, Cobrar para recepción); alerta médica junto al nombre (también
  en el estado de cuenta); «Sin cita · Agendar». Pestañas en una sola fila con nombres más cortos (el nombre
  completo sale al pasar el ratón).
- **Plan de tratamiento:** la tabla a todo lo ancho; un botón principal (Registrar sesión); los tres PDF en un menú;
  la firma aparece una sola vez; agregar tratamiento debajo, en columnas.
- **Pulido:** ayudas largas plegadas en «¿Cómo funciona?»; listas vacías con una frase centrada; «Anular» en gris
  hasta abrirlo; avisos sin barra de color a un lado; contadores en cero ocultos; textos corregidos («1 paciente
  debe», «al año», sin punto doble después de «p. m.»); contraste suficiente en textos grises y de ejemplo.

## Pendiente para otra vez

- Buscar paciente escribiendo (nombre, cédula o teléfono) al crear una cita, en vez de la lista desplegable.
- Guardar una «tasa del día» aparte: hoy se repite la del último pago en bolívares del día.
- Atajos de teclado (buscar paciente, nueva cita).
