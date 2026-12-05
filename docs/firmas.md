# Firmas de los pacientes y consentimientos informados

El paciente firma con el dedo (o un lápiz) sobre la pantalla. Se puede firmar:

- **En la pantalla de la PC**, si es táctil (o con el ratón).
- **Con el teléfono del odontólogo**: la PC muestra un código QR, el odontólogo lo abre con la cámara del
  teléfono, el paciente lee el documento y firma con el dedo. La pantalla de la PC se actualiza sola.

Se firma en tres lugares:

| Documento | Dónde | Quién puede pedir la firma |
| --- | --- | --- |
| Consentimiento informado | Ficha → pestaña **Consentimientos** | Odontólogos |
| Plan de tratamiento (presupuesto aceptado) | Plan → **Firma del paciente** (también en el detalle del paciente) | Odontólogos y recepción |
| Tratamiento realizado | Ficha → **Evoluciones** → **Firma del paciente** en cada sesión | Odontólogos |

Firmar el presupuesto lo marca como **aceptado**. La firma sale en el PDF del presupuesto, del consentimiento y
de la constancia de tratamiento realizado.

## Qué se guarda y por qué sirve como respaldo

Cada firma guarda la imagen, la fecha y hora, quién la recogió, si fue en la PC o en el teléfono, la IP y el
navegador del equipo, el nombre y la cédula de quien firmó (paciente o representante legal) y **una copia exacta
del texto firmado con su huella SHA-256**. Si el documento cambia después (por ejemplo, se agregan tratamientos al
plan), el programa lo avisa: «El documento cambió después de la firma» y deja pedir una firma nueva. El PDF del
presupuesto solo muestra la firma si el plan sigue igual a lo que se firmó.

Una firma **no se edita ni se borra**, ni desde la administración. Si se firmó por error, se anula con motivo
(queda en el historial) y se pide otra.

**No es una firma electrónica certificada** (de un proveedor acreditado ante SUSCERTE). Es la constancia de que el
paciente firmó ese texto, igual que una firma en papel escaneada, pero con fecha, hora y huella del documento.

Si el paciente es menor de edad, la pantalla lo avisa y pide el nombre y la cédula del representante.

## Consentimientos informados

Se generan desde plantillas por tratamiento (**Precios → Plantillas de consentimiento**). Cualquier odontólogo
puede crear o editar plantillas. En el texto se pueden usar `{paciente}`, `{cedula}`, `{odontologo}`, `{fecha}` y
`{detalle}` (el diente o la zona que se escribe al generar). Cambiar una plantilla no cambia los consentimientos ya
generados: cada uno guarda su propio texto.

Viene cargada una plantilla genérica, «Tratamiento odontológico general», para unirla con el consentimiento que
ya usa el consultorio. El texto también está en `apps/firmas/datos/consentimiento_general.txt`.

## El código QR y la red

El enlace del QR sirve **una sola vez** y **vence a los 10 minutos**. Pedir un código nuevo cancela el anterior, y
se puede cancelar a mano. El teléfono no necesita usuario ni contraseña: el enlace (32 caracteres al azar) solo
permite firmar ese documento.

Para que el teléfono abra el enlace, tiene que poder llegar al programa:

- **En la nube (Render)**: funciona desde cualquier lugar, sin configurar nada.
- **Hoy, en una sola PC (`127.0.0.1`)**: el teléfono no puede llegar. La pantalla del QR lo avisa.
- **En la red del consultorio**, con el teléfono en la misma Wi-Fi que la PC donde corre el programa, basta con
  abrirlo así:

  ```bash
  python manage.py runserver 0.0.0.0:8000
  ```

  El programa detecta la IP de la PC en la Wi-Fi y el QR sale con esa dirección, sin configurar nada más. Puede que
  el firewall de Windows pregunte la primera vez: permite el acceso en redes privadas. Si la detección falla, se
  puede fijar la dirección a mano con `CONSULTORIO_URL_FIRMAS=http://192.168.1.20:8000` (y esa IP en
  `DJANGO_ALLOWED_HOSTS`).

`CONSULTORIO_URL_FIRMAS` es opcional en la nube: si no se define, el QR usa la misma dirección con que se abrió el
programa.

## Capturas

| PC: código QR | Teléfono: firmando | Teléfono: listo |
| --- | --- | --- |
| ![](capturas/firmas/04-pc-codigo-qr.png) | ![](capturas/firmas/06-telefono-firmando.png) | ![](capturas/firmas/07-telefono-listo.png) |

![Consentimiento firmado](capturas/firmas/08-pc-consentimiento-firmado.png)
